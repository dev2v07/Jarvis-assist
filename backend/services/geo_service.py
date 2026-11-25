"""Place resolution for map routes: colloquial names -> real places -> coordinates.

1. Colloquial aliases per city (geo_aliases.py): «техноложка» -> «станция метро
   Технологический институт»; unknown slang goes to the language model.
2. Geocoding through OpenStreetMap Nominatim, biased to the user's area so
   «Пулково» is the Petersburg airport, not a village 300 km away.
3. Origin = «от …» from the phrase, else the home address / city from settings.
Only the place names go to the geocoder; nothing about the user is sent.
"""

from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass

import requests

from services.geo_aliases import CITY_ALIASES, CITY_CENTERS, CITY_WORDS

NOMINATIM = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "JarvisAssistant/1.0 (desktop voice assistant; route lookup)"}

@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float


def _norm(text: str) -> str:
    return " ".join(str(text or "").lower().replace("ё", "е").split()).strip(" ,.")


def city_for(place: "Place | None", radius_km: float = 80.0) -> str | None:
    """Which supported city the user lives in (nearest centre within ~80 km)."""
    if place is None:
        return None
    best = min(CITY_CENTERS.items(), key=lambda item: _distance_km(place, Place("", *item[1])))
    return best[0] if _distance_km(place, Place("", *best[1])) <= radius_km else None


_ENDING = re.compile(r"(?:ый|ий|ой|ая|яя|ое|ее|ые|ие|ь|ы|а|я|о|е|и)$")


def _stem(word: str) -> str:
    """«московский» -> «московск», «площадь» -> «площад»: so «до московского вокзала» matches."""
    return _ENDING.sub("", word) if len(word) >= 5 else word


def _alias_in(tokens: list[str], aliases: dict[str, str]) -> str | None:
    for stem, target in sorted(aliases.items(), key=lambda item: -len(item[0])):
        parts = [_stem(part) for part in stem.replace("ё", "е").split()]
        if all(any(token.startswith(part) for token in tokens) for part in parts):
            # Only when the phrase is basically just that place name.
            if len(tokens) <= len(parts) + 1:
                return target
    return None


def expand_alias(text: str, city: str | None = None) -> str:
    """«техноложки» -> 'станция метро Технологический институт, Санкт-Петербург'.

    `city` is the user's city; a city named in the phrase («мега в астане») wins.
    Without a city, slang that means different places in different cities
    («мега», «аэропорт») is left as is.
    """
    tokens = _norm(text).split()
    named = None
    for index, token in enumerate(tokens):
        for stem, canonical in CITY_WORDS.items():
            if token.startswith(stem):
                named = canonical
                tokens = [t for i, t in enumerate(tokens) if i != index and not (i == index - 1 and t in {"в", "во"})]
                break
        if named:
            break
    city = named or city
    if city in CITY_ALIASES:
        target = _alias_in(tokens, CITY_ALIASES[city])
        if target:
            return target if "," in target else f"{target}, {city}"
        return f"{' '.join(tokens)}, {city}" if named else text
    hits = {target if "," in target else f"{target}, {name}"
            for name, aliases in CITY_ALIASES.items() if (target := _alias_in(tokens, aliases))}
    return hits.pop() if len(hits) == 1 else text


class GeoService:
    def __init__(self, http=None) -> None:
        self.http = http or requests.Session()
        self._cache: dict[tuple, list[Place]] = {}
        self._lock = threading.Lock()
        self._last_call = 0.0

    def _query(self, query: str, near: Place | None, limit: int = 3, bounded: bool = False) -> list[Place]:
        key = (query, round(near.lat, 2) if near else None, round(near.lon, 2) if near else None, bounded)
        if key in self._cache:
            return self._cache[key]
        params = {"q": query, "format": "json", "limit": limit, "accept-language": "ru"}
        if near:
            params["viewbox"] = f"{near.lon - 1.5},{near.lat + 1},{near.lon + 1.5},{near.lat - 1}"
            if bounded:
                params["bounded"] = 1
        with self._lock:  # Nominatim policy: at most one request per second
            wait = 1.0 - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
        try:
            response = self.http.get(NOMINATIM, params=params, headers=HEADERS, timeout=8)
            rows = response.json() if response.ok else []
        except (requests.RequestException, ValueError):
            rows = []
        places = []
        for row in rows:
            try:
                places.append(Place(str(row.get("display_name", ""))[:120], float(row["lat"]), float(row["lon"])))
            except (KeyError, TypeError, ValueError):
                continue
        self._cache[key] = places
        return places

    def home(self) -> Place | None:
        """Home address from settings (app field, else JARVIS_HOME_ADDRESS), else the weather city."""
        from services.user_location import get_home_address

        address = get_home_address() or os.environ.get("JARVIS_HOME_ADDRESS") or os.environ.get("WEATHER_CITY") or ""
        if not address:
            try:
                from computer_control import _runtime_env_value

                address = _runtime_env_value("JARVIS_HOME_ADDRESS") or _runtime_env_value("WEATHER_CITY")
            except Exception:
                address = ""
        return self.locate(address) if address else None

    def locate(self, address: str) -> Place | None:
        """Geocode an address as typed («Город, улица 12/1» or with a backslash), with a few spelling variants."""
        address = " ".join(str(address or "").split())
        if not address:
            return None
        variants = [address, address.replace("\\", "/")]
        if "," in address:
            town, _, street = address.partition(",")
            street = street.strip()
            bare = re.sub(r"\s*[\\/]\s*\d+\s*$", "", street)  # «27\7» -> «27» (корпус)
            variants += [f"{street}, {town.strip()}", f"{bare}, {town.strip()}", f"улица {bare}, {town.strip()}"]
        # With a house number, only a result that contains that number is a real hit
        # («Невский 28/1» must not become «Невский завод»).
        number = re.search(r"\d+", address.partition(",")[2] or address)
        fallback = None
        for variant in dict.fromkeys(variants):
            found = self._query(variant, None, limit=1)
            if not found:
                continue
            if number is None or re.search(rf"(?<!\d){number.group(0)}(?!\d)", found[0].name):
                return found[0]
            fallback = fallback or found[0]
        if number is not None and "," in address:
            town_only = self._query(address.partition(",")[0].strip(), None, limit=1)
            return town_only[0] if town_only else fallback
        return fallback

    def resolve(self, spoken: str, near: Place | None) -> list[Place]:
        """Candidates for a spoken destination, best first (near the user)."""
        query = expand_alias(spoken, city_for(near))
        places = []
        for text in dict.fromkeys((query, spoken)):
            # First within ~100 km of the user, then anywhere.
            if near is not None:
                places = self._query(text, near, bounded=True)
            if not places:
                places = self._query(text, near)
            if places:
                break
        return places


GEO = GeoService()


# ---------------------------------------------------------------------------
# Colloquial names the geocoder does not know: ask the language model once
# to turn slang into an official place name for the user's area.
# ---------------------------------------------------------------------------

def _llm_official_name(spoken: str, area: str, timeout: float = 12.0) -> str | None:
    import asyncio

    examples = [
        "техноложка → станция метро Технологический институт, Санкт-Петербург",
        "гостинка → Гостиный двор, Санкт-Петербург",
        "мариинка → Мариинский театр, Санкт-Петербург",
        "финбан → Финляндский вокзал, Санкт-Петербург",
        "лэтуаль на невском → Л'Этуаль, Невский проспект, Санкт-Петербург",
        "красная площадь → Красная площадь, Москва",
    ]
    prompt = chr(10).join([
        "Переведи разговорное или сокращённое название места в официальное, как его искать на карте. "
        "Ответ строго в формате: официальное название, город. Без пояснений.",
        *examples,
        f"(пользователь находится: {area or 'неизвестно'})",
        f"{spoken} →",
    ])
    box: dict = {}

    def worker():
        try:
            from services.llm_service import LocalLLMService

            service = LocalLLMService(overrides={"HEL_LLM_MAX_RETRIES": "0"})
            box["text"] = asyncio.run(service.chat([{"role": "user", "content": prompt}],
                                                   "Ты помощник по картам. Отвечай одной строкой."))
        except Exception as error:
            box["error"] = error

    thread = threading.Thread(target=worker, name="jarvis-geo-llm", daemon=True)
    thread.start()
    thread.join(timeout)
    lines = [line.strip() for line in str(box.get("text") or "").splitlines() if line.strip()]
    if not lines:
        return None
    answer = lines[0].split("→")[-1]
    answer = re.sub(r"^(?:маршрут\s+.*?\s+до\s+)", "", answer, flags=re.IGNORECASE).strip().strip("«»\"'. ")
    if not answer or answer.upper().startswith("НЕТ") or len(answer) > 120:
        return None
    return answer


@dataclass
class RoutePlan:
    status: str  # ok | choose | not_found
    origin: Place | None = None
    destination: Place | None = None
    options: tuple[Place, ...] = ()


def _distance_km(a: Place, b: Place) -> float:
    import math

    dlat = math.radians(b.lat - a.lat)
    dlon = math.radians(b.lon - a.lon) * math.cos(math.radians((a.lat + b.lat) / 2))
    return 6371 * math.hypot(dlat, dlon)


def plan_route(destination: str, origin: str = "", geo: GeoService | None = None, use_llm: bool = True) -> RoutePlan:
    geo = geo or GEO
    start = None
    if origin and origin not in {"дома", "дом", "меня", "сюда"}:
        found = geo.resolve(origin, geo.home())
        start = found[0] if found else None
    if start is None:
        start = geo.home()
    candidates = geo.resolve(destination, start)
    if not candidates and use_llm:
        official = _llm_official_name(destination, start.name if start else "")
        if official:
            candidates = geo.resolve(official, start)
    if not candidates:
        return RoutePlan("not_found", start)
    if start is not None:
        nearby = [p for p in candidates if _distance_km(start, p) < 150] or candidates
        candidates = sorted(nearby, key=lambda p: _distance_km(start, p))
    distinct = []
    for place in candidates:
        short = place.name.split(",")[0]
        if all(short != other.name.split(",")[0] for other in distinct):
            distinct.append(place)
    if len(distinct) > 1 and start is not None and _distance_km(distinct[0], distinct[1]) > 3:
        return RoutePlan("choose", start, None, tuple(distinct[:3]))
    return RoutePlan("ok", start, distinct[0])


def route_url(service: str, origin: Place | None, destination: Place) -> str:
    to = f"{destination.lat:.6f},{destination.lon:.6f}"
    if service == "google":
        url = f"https://www.google.com/maps/dir/?api=1&destination={to}"
        return url + (f"&origin={origin.lat:.6f},{origin.lon:.6f}" if origin else "")
    if service == "2gis":
        start = f"{origin.lon:.6f},{origin.lat:.6f}" if origin else ""
        return f"https://2gis.ru/directions/points/{start}%7C{destination.lon:.6f},{destination.lat:.6f}"
    start = f"{origin.lat:.6f},{origin.lon:.6f}" if origin else ""
    centre = f"&ll={destination.lon:.6f}%2C{destination.lat:.6f}"
    return f"https://yandex.ru/maps/?mode=routes&rtext={start}~{to}&rtt=auto{centre}"
