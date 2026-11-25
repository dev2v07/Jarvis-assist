"""maps.route in the dispatcher contract (wraps AppCommandService routes).

«построй маршрут» without a destination -> needs_slot "destination".
"""

from __future__ import annotations

import re

from services.app_command_service import APP_COMMANDS, AppCommand, AppCommandService
from services.command_contract import CommandMatch, ask_slot, result

TRIGGER_PHRASES = ("построй маршрут ...", "проложи маршрут ...", "как доехать до ...", "покажи дорогу до ...")

_BARE = re.compile(r"(?:построй|проложи|покажи|открой)\s+(?:мне\s+)?(?:маршрут|дорогу|путь)"
                   r"(?:\s+(?:на|в|через)\s+(?P<service>.+))?")


def _norm(text: str) -> str:
    value = " ".join(str(text or "").lower().replace("ё", "е").split())
    return re.sub(r"^(?:джарвис|jarvis)[,.!?\s]+", "", value).strip(" .!?")


class MapsService:
    def parse(self, text: str, *, channel: str = "voice") -> CommandMatch | None:
        g = _norm(text)
        command = AppCommandService._parse_route(g)
        if command is not None and any(
            word in command.text.partition("|")[0] for words in AppCommandService.MAP_SERVICES.values() for word in words
        ):
            command = None  # "маршрут в гугл картах": the service, not a destination
        if command is not None:
            destination, _, origin = command.text.partition("|")
            return CommandMatch("maps.route", {"service": command.target, "destination": destination, "origin": origin})
        bare = _BARE.fullmatch(g)
        if bare:
            service = "yandex"
            spoken = bare.group("service") or ""
            for key, words in AppCommandService.MAP_SERVICES.items():
                if spoken and any(word in spoken for word in words):
                    service = key
            return CommandMatch("maps.route", {"service": service, "destination": "", "origin": ""})
        return None

    ORDINALS = {"перв": 0, "один": 0, "1": 0, "втор": 1, "два": 1, "2": 1, "трет": 2, "три": 2, "3": 2}

    def handle(self, match: CommandMatch, *, chat_id: str = "", channel: str = "voice") -> dict:
        import webbrowser

        from services.geo_service import plan_route, route_url

        destination = str(match.params.get("destination") or "").strip(" ,.")
        if not destination:
            return ask_slot("destination", "maps.ask_destination", "Куда строим маршрут, сэр?")
        plan = plan_route(destination, str(match.params.get("origin") or ""))
        if plan.status == "not_found":
            return result("error", f"Не нашёл на карте «{destination}», сэр. Скажите точнее: улицу, станцию метро или название места.")
        target = plan.destination
        if plan.status == "choose":
            choice = _norm(str(match.params.get("choice") or ""))
            if not choice:
                names = [p.name.split(",")[0] + (", " + p.name.split(",")[1].strip() if "," in p.name else "") for p in plan.options]
                return result("needs_slot", "Нашёл несколько мест: " + "; ".join(f"{i}) {n}" for i, n in enumerate(names, 1)) + ". Какое?",
                              slot="choice", prompt_node_id="maps.ask_which", options=names)
            target = None
            for stem, index in self.ORDINALS.items():
                if choice.startswith(stem) and index < len(plan.options):
                    target = plan.options[index]
                    break
            if target is None:
                target = next((p for p in plan.options if choice[:5] in p.name.lower()), plan.options[0])
        url = route_url(match.params.get("service", "yandex"), plan.origin, target)
        if not webbrowser.open(url, new=2):
            return result("error", "Не удалось открыть карту.")
        service = {"google": "Google Картах", "2gis": "2ГИС"}.get(match.params.get("service"), "Яндекс Картах")
        return result("done", f"Строю маршрут до «{target.name.split(',')[0]}» в {service}.", url=url)


MAPS = MapsService()
