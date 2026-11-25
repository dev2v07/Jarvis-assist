"""Offline voice games for the dialogue library (``command:game.*`` targets).

* «Угадай число» - Jarvis thinks of 1..100 and answers больше/меньше.
* «Города» - each city starts with the last letter of the previous one
  (ь, ъ, ы, й are skipped); no repeats.  Jarvis knows a built-in list; the
  user's city is accepted when the letter rule and no-repeat rule hold.

Phrases come from the library groups ``game.number.*`` / ``game.cities.*``
when present (with ``{tries}`` substitution), otherwise from the built-in text.
"""

from __future__ import annotations

import random
import re

from services.reminder_service import words_to_digits

CITIES = (
    "Абакан Адлер Азов Альметьевск Анапа Ангарск Апатиты Арзамас Армавир Архангельск Астрахань Ачинск Балашиха "
    "Барнаул Белгород Бердск Березники Бийск Благовещенск Братск Брянск Валдай Великий Новгород Владивосток "
    "Владикавказ Владимир Волгоград Вологда Воронеж Выборг Геленджик Глазов Грозный Гусь-Хрустальный Дербент "
    "Дзержинск Дмитров Евпатория Ейск Екатеринбург Елабуга Елец Ессентуки Железногорск Жуковский Златоуст Иваново "
    "Ижевск Иркутск Йошкар-Ола Казань Калининград Калуга Каменск-Уральский Кемерово Керчь Киров Кисловодск Ковров "
    "Коломна Комсомольск-на-Амуре Кострома Краснодар Красноярск Курган Курск Кызыл Липецк Луга Магадан Магнитогорск "
    "Майкоп Махачкала Миасс Мурманск Муром Набережные Челны Нальчик Находка Нижневартовск Нижний Новгород "
    "Нижний Тагил Новокузнецк Новороссийск Новосибирск Норильск Ноябрьск Обнинск Одинцово Омск Орёл Оренбург Орск "
    "Пенза Пермь Петрозаводск Петропавловск-Камчатский Псков Пушкин Пятигорск Ростов-на-Дону Рыбинск Рязань Самара "
    "Санкт-Петербург Саранск Саратов Севастополь Северодвинск Симферополь Смоленск Сочи Ставрополь Старый Оскол "
    "Стерлитамак Сургут Сызрань Сыктывкар Таганрог Тамбов Тверь Тобольск Тольятти Томск Тула Тюмень Улан-Удэ "
    "Ульяновск Уссурийск Уфа Ухта Феодосия Хабаровск Ханты-Мансийск Чебоксары Челябинск Череповец Черкесск Чита "
    "Шахты Элиста Энгельс Южно-Сахалинск Якутск Ялта Ярославль Амстердам Афины Барселона Берлин Брюссель Варшава "
    "Вена Женева Иерусалим Каир Лондон Мадрид Милан Минск Нью-Йорк Осло Париж Прага Рим Рига Сеул Токио Хельсинки"
)
_MULTI = ("Великий Новгород", "Набережные Челны", "Нижний Новгород", "Нижний Тагил", "Старый Оскол")


def _city_list() -> list[str]:
    text = CITIES
    for name in _MULTI:
        text = text.replace(name, name.replace(" ", "_"))
    return [item.replace("_", " ") for item in text.split()]


def _key(city: str) -> str:
    return " ".join(str(city).lower().replace("ё", "е").split())


def last_letter(city: str) -> str:
    """Last letter for the next city; ь, ъ, ы, й are skipped (game rule)."""
    for char in reversed(_key(city)):
        if char.isalpha() and char not in "ьъый":
            return char
    return _key(city)[-1:]


class GuessNumber:
    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()
        self.target = 0
        self.tries = 0
        self.active = False

    def start(self) -> str:
        self.target = self.rng.randint(1, 100)
        self.tries = 0
        self.active = True
        return "Я загадал число от одного до ста, сэр. Попробуйте угадать."

    def turn(self, text: str) -> str | None:
        if not self.active:
            return None
        match = re.search(r"\d+", words_to_digits(" ".join(str(text).lower().split())))
        if not match:
            return None
        guess = int(match.group())
        self.tries += 1
        if guess < self.target:
            return "Больше, сэр."
        if guess > self.target:
            return "Меньше, сэр."
        self.active = False
        return f"Угадали, сэр! Это {self.target}. Попыток: {self.tries}. Сыграем ещё?"


class Cities:
    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()
        self.known = {_key(city): city for city in _city_list()}
        self.used: set[str] = set()
        self.need = ""
        self.active = False

    def start(self) -> str:
        self.used.clear()
        self.active = True
        city = self.rng.choice(list(self.known.values()))
        self.used.add(_key(city))
        self.need = last_letter(city)
        return f"Начинаю: {city}. Вам на букву «{self.need.upper()}»."

    def turn(self, text: str) -> str | None:
        if not self.active:
            return None
        said = _key(re.sub(r"^(?:город|ну|пусть будет|давай)\s+", "", _key(text)))
        if not said or len(said) > 40:
            return None
        if said[0] != self.need:
            return f"Нужен город на букву «{self.need.upper()}», сэр."
        if said in self.used:
            return "Этот город уже был, сэр. Назовите другой."
        self.used.add(said)
        letter = last_letter(said)
        options = [city for key, city in self.known.items() if key[0] == letter and key not in self.used]
        if not options:
            self.active = False
            return f"Сдаюсь, сэр, не знаю больше городов на «{letter.upper()}». Вы победили!"
        city = self.rng.choice(options)
        self.used.add(_key(city))
        self.need = last_letter(city)
        return f"{city}. Вам на «{self.need.upper()}»."


STOP = re.compile(r"^(?:стоп|хватит|сдаюсь|закончим|конец игры|не хочу играть|выход)\W*$")


class VoiceGames:
    def __init__(self) -> None:
        self.current = None

    def start(self, game_id: str) -> str | None:
        game = {"game.guess_number": GuessNumber, "game.cities": Cities}.get(game_id)
        if game is None:
            return None
        self.current = game()
        return self.current.start()

    @property
    def active(self) -> bool:
        return bool(self.current is not None and self.current.active)

    def turn(self, text: str) -> str | None:
        if not self.active:
            return None
        if STOP.match(" ".join(str(text).lower().split())):
            self.current = None
            return "Хорошо, сэр, заканчиваем игру. Было весело."
        return self.current.turn(text)


GAMES = VoiceGames()
