"""Third voicing wave: fixed system phrases, every clock time and upcoming dates.

Time answers are built with the same function the runtime uses
(``services.clock_answers.answer``), so the recorded text matches exactly.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from services.clock_answers import answer as clock_answer

FIXED = [
    # voice feedback
    "Диктовка включена. Говорите текст; отправка не выполняется.",
    "Диктовка остановлена.",
    "Текст вставлен. Не отправляю.",
    "Уточните имя контакта в Telegram.",
    "Нет активного текстового окна. Откройте Telegram или поле ввода и повторите.",
    # desktop / browser commands with fixed wording
    "Все окна свёрнуты.",
    "Открыл новую вкладку.",
    "Вкладка закрыта.",
    "Страница обновлена.",
    "Вернулся назад.",
    "Перешёл вперёд.",
    "Открытый браузер не найден.",
    "Не понял, какой текст написать.",
    "Эта команда пока не поддерживается.",
    "Скриншот не сохранился.",
    "Не удалось открыть браузер для поиска.",
    # plugins and Figma
    "Орёл, сэр.",
    "Решка, сэр.",
    *[f"Выпало {n}." for n in range(1, 7)],
    "Подходящий плагин не найден или выключен.",
    "Figma MCP недоступен. Откройте Figma Desktop и включите Preferences → Enable Dev Mode MCP Server.",
    "В Figma ничего не выделено.",
    "Figma не вернула изображение. Выделите фрейм в Figma и повторите.",
    # guided dialogue
    "Мы ещё не начали, сэр. Скажите «давай по шагам».",
    "Не понял вопрос о времени.",
]


def time_phrases() -> list[str]:
    base = datetime(2026, 1, 1)
    return [clock_answer("сколько время", base.replace(hour=h, minute=m)) for h in range(24) for m in range(60)]


def date_phrases(start: date | None = None, days: int = 400) -> list[str]:
    start = start or date.today()
    out = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        out.append(clock_answer("какое сегодня число", datetime(day.year, day.month, day.day, 12, 0)))
    return out


def phrases() -> list[str]:
    return FIXED + time_phrases() + date_phrases()
