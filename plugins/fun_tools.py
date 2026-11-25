"""Пример плагина Jarvis: монетка, кубик и случайное число.

Как сделать свой плагин: скопируйте этот файл и поменяйте PLUGIN.
Фразы в "patterns" — регулярные выражения, они сравниваются со всей фразой
пользователя (в нижнем регистре, «ё» заменена на «е»).
handler(text, match) возвращает текст ответа.
"""

import random


def flip(text, match):
    return random.choice(("Орёл, сэр.", "Решка, сэр."))


def dice(text, match):
    return f"Выпало {random.randint(1, 6)}."


def number(text, match):
    low, high = int(match.group(1)), int(match.group(2))
    if low > high:
        low, high = high, low
    return f"Случайное число: {random.randint(low, high)}."


PLUGIN = {
    "name": "Монетка и кубик",
    "description": "Подбросить монетку, бросить кубик, случайное число от A до B.",
    "commands": [
        {"patterns": [r"(?:подбрось|кинь|брось) монетку", r"орел или решка"], "handler": flip},
        {"patterns": [r"(?:брось|кинь) (?:кубик|кости)"], "handler": dice},
        {"patterns": [r"случайное число от (\d+) до (\d+)"], "handler": number},
    ],
}
