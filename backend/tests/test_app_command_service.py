"""App/window/browser command parsing and execution with fake Windows layers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services.app_command_service import AppCommand, AppCommandService
from services.window_control_service import WindowActionResult, WindowInfo


def window(title="Telegram", process="telegram.exe", hwnd=101, pid=4242, minimized=False):
    return WindowInfo(
        hwnd=hwnd, title=title, pid=pid, process_name=process, visible=True,
        minimized=minimized, rect=(0, 0, 800, 600), active=False,
    )


class FakeWindows:
    def __init__(self, windows=()):
        self.windows = list(windows)
        self.activated = []
        self.closed = []
        self.active = None

    def find_windows(self, process_names=(), title_contains=(), *, visible_only=True):
        processes = {p.lower() for p in process_names}
        titles = [t.lower() for t in title_contains]
        result = self.windows
        if processes:
            result = [w for w in result if w.process_name in processes]
        if titles:
            result = [w for w in result if any(t in w.title.lower() for t in titles)]
        return list(result)

    def find_for_query(self, query, *, visible_only=True):
        return [w for w in self.windows if query.lower() in w.title.lower()]

    def active_window(self):
        return self.active

    def list_windows(self):
        # z-order: the active window first, then the rest
        return ([self.active] if self.active else []) + [w for w in self.windows if w is not self.active]

    def activate(self, win):
        self.activated.append(win)
        return WindowActionResult("SUCCESS", f"Окно «{win.title}» активно.", win)

    def close_window(self, win, timeout=4.0):
        self.closed.append(win)
        return WindowActionResult("SUCCESS", f"Окно «{win.title}» закрыто.", win)


class ParserTest(unittest.TestCase):
    def setUp(self):
        self.service = AppCommandService(windows=FakeWindows())

    def parse(self, text):
        return self.service.parse(text)

    def test_window_state_commands(self):
        self.assertEqual(self.parse("сверни телеграм"), AppCommand("minimize", "телеграм"))
        self.assertEqual(self.parse("Джарвис, сверни все окна"), AppCommand("minimize_all"))
        self.assertEqual(self.parse("разверни хром"), AppCommand("maximize", "хром"))
        self.assertEqual(self.parse("переведи браузер в полноэкранный режим"), AppCommand("fullscreen", "браузер"))
        self.assertEqual(self.parse("хром на весь экран"), AppCommand("fullscreen", "хром"))
        self.assertEqual(self.parse("верни браузер в оконный режим"), AppCommand("windowed", "браузер"))
        self.assertEqual(self.parse("оконный режим"), AppCommand("windowed", ""))

    def test_find_type_screenshot_browser(self):
        self.assertEqual(self.parse("найди окно телеграм"), AppCommand("focus", "телеграм"))
        self.assertEqual(self.parse("переключись на дискорд"), AppCommand("focus", "дискорд"))
        self.assertEqual(self.parse("напиши в блокнот: Привет мир"), AppCommand("type", "блокнот", "Привет мир"))
        self.assertEqual(self.parse("сделай скриншот"), AppCommand("screenshot"))
        self.assertEqual(self.parse("скрин"), AppCommand("screenshot"))
        self.assertEqual(self.parse("найди в интернете рецепт борща"), AppCommand("web_search", text="рецепт борща"))
        self.assertEqual(self.parse("открой сайт youtube.com"), AppCommand("open_site", "youtube.com"))
        self.assertEqual(self.parse("новая вкладка"), AppCommand("new_tab"))
        self.assertEqual(self.parse("закрой вкладку"), AppCommand("close_tab"))

    def test_conversation_is_not_a_command(self):
        for text in (
            "расскажи шутку", "напиши Ивану привет", "найди файл отчет",
            "восстанови звук", "назад", "как свернуть блинчик", "открой телеграм",
            "что такое полноэкранный режим в играх и зачем он",
        ):
            with self.subTest(text=text):
                self.assertIsNone(self.parse(text))


class ExecutionTest(unittest.TestCase):
    def test_focus_uses_russian_alias_and_activates(self):
        fake = FakeWindows([window(), window("Discord", "discord.exe", hwnd=7)])
        service = AppCommandService(windows=fake)
        result = service.execute(AppCommand("focus", "телеграм"))
        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(fake.activated[-1].process_name, "telegram.exe")

    def test_missing_window_is_reported_not_faked(self):
        service = AppCommandService(windows=FakeWindows())
        result = service.execute(AppCommand("minimize", "фотошоп"))
        self.assertEqual(result.status, "FAILED")
        self.assertIn("не найдено", result.message)

    def test_active_window_never_targets_jarvis(self):
        fake = FakeWindows()
        fake.active = window("JARVIS", "python.exe")
        service = AppCommandService(windows=fake)
        self.assertEqual(service.resolve_windows("окно"), [])

    def test_window_means_the_users_window_behind_jarvis(self):
        # Owner report 2026-11-26: «сверни окно» said to Jarvis did nothing.
        fake = FakeWindows([window("Документ - Word", "winword.exe", hwnd=7)])
        fake.active = window("JARVIS", "python.exe", hwnd=1)
        service = AppCommandService(windows=fake)
        self.assertEqual([w.hwnd for w in service.resolve_windows("окно")], [7])

    def test_browser_tab_with_jarvis_in_title_is_still_the_browser(self):
        fake = FakeWindows([window("Админ-панель — JARVIS Assist - Google Chrome", "chrome.exe", hwnd=9)])
        service = AppCommandService(windows=fake)
        self.assertEqual([w.hwnd for w in service.resolve_windows("браузер")], [9])

    def test_my_computer_is_explorer_without_the_desktop(self):
        fake = FakeWindows([window("Program Manager", "explorer.exe", hwnd=2),
                            window("Этот компьютер", "explorer.exe", hwnd=3)])
        service = AppCommandService(windows=fake)
        self.assertEqual([w.hwnd for w in service.resolve_windows("мой компьютер")], [3])
        only_desktop = AppCommandService(windows=FakeWindows([window("Program Manager", "explorer.exe", hwnd=2)]))
        self.assertEqual(only_desktop.resolve_windows("проводник"), [])

    def test_open_windows_before_minimized_ones(self):
        fake = FakeWindows([window("Chrome A", "chrome.exe", hwnd=4, minimized=True),
                            window("Chrome B", "chrome.exe", hwnd=5)])
        service = AppCommandService(windows=fake)
        self.assertEqual(service.resolve_windows("браузер")[0].hwnd, 5)

    def test_minimize_synonyms(self):
        parse = AppCommandService(windows=FakeWindows()).parse
        for phrase, target in (("сверни браузер", "браузер"), ("сверни окно", "окно"), ("сверни мой компьютер", "мой компьютер"),
                               ("спрячь окно", "окно"), ("скрой браузер", "браузер"), ("убери окно", "окно"),
                               ("убери браузер", "браузер")):
            command = parse(phrase)
            self.assertEqual((command.action, command.target), ("minimize", target), phrase)
        self.assertIsNone(parse("убери напоминание"))

    def test_close_computer_closes_explorer_never_shuts_down(self):
        parse = AppCommandService(windows=FakeWindows()).parse
        for phrase in ("закрой компьютер", "закрой мой компьютер", "закрой этот компьютер", "закрой проводник"):
            command = parse(phrase)
            self.assertEqual((command.action, command.target), ("close", "мой компьютер"), phrase)
        self.assertIsNone(parse("выключи компьютер"))  # shutdown stays with SYSADMIN + confirmation
        fake = FakeWindows([window("Program Manager", "explorer.exe", hwnd=2), window("Этот компьютер", "explorer.exe", hwnd=3)])
        result = AppCommandService(windows=fake).execute(parse("закрой компьютер"))
        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual([w.hwnd for w in fake.closed], [3])

    def test_minimize_calls_win32(self):
        fake = FakeWindows([window()])
        service = AppCommandService(windows=fake)
        with mock.patch("services.app_command_service.win32gui") as gui, \
                mock.patch("services.app_command_service.win32con") as con:
            gui.IsIconic.return_value = True
            result = service.execute(AppCommand("minimize", "телеграм"))
        gui.ShowWindow.assert_called_once_with(101, con.SW_MINIMIZE)
        self.assertEqual(result.status, "SUCCESS")

    def test_browser_fullscreen_sends_f11(self):
        keys = []
        fake = FakeWindows([window("Google - Chrome", "chrome.exe")])
        service = AppCommandService(windows=fake, hotkey=lambda *k: keys.append(k))
        with mock.patch("services.app_command_service.win32gui"), mock.patch("services.app_command_service.win32con"):
            result = service.execute(AppCommand("fullscreen", "хром"))
        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(keys, [("f11",)])

    def test_type_activates_target_and_never_sends(self):
        typed = []

        class FakeInput:
            def insert(self, text):
                typed.append(text)
                from services.text_input_service import TextInsertResult
                return TextInsertResult("SUCCESS", "Текст вставлен в «Блокнот».")

        fake = FakeWindows([window("Безымянный — Блокнот", "notepad.exe")])
        service = AppCommandService(windows=fake, text_input=FakeInput())
        result = service.execute(AppCommand("type", "блокнот", "Привет"))
        self.assertEqual(typed, ["Привет"])
        self.assertEqual(fake.activated[-1].process_name, "notepad.exe")
        self.assertIn("Отправку не выполнял", result.message)

    def test_browser_tab_requires_running_browser(self):
        keys = []
        service = AppCommandService(windows=FakeWindows(), hotkey=lambda *k: keys.append(k))
        self.assertEqual(service.execute(AppCommand("new_tab")).status, "FAILED")
        self.assertEqual(keys, [])

    def test_screenshot_saves_file_reveals_folder_and_says_done(self):
        class FakeImage:
            def save(self, path):
                Path(path).write_bytes(b"png")

        with tempfile.TemporaryDirectory() as tmp:
            service = AppCommandService(windows=FakeWindows(), screenshot_dir=Path(tmp) / "shots")
            fake_pyautogui = mock.MagicMock()
            fake_pyautogui.screenshot.return_value = FakeImage()
            with mock.patch.dict("sys.modules", {"pyautogui": fake_pyautogui}), \
                    mock.patch.object(AppCommandService, "reveal_in_explorer") as reveal:
                result = service.execute(AppCommand("screenshot"))
            self.assertEqual(result.status, "SUCCESS")
            self.assertEqual(result.message, "Выполнено, сэр.")
            self.assertTrue(Path(result.path).is_file())
            reveal.assert_called_once_with(Path(result.path))


class PlannerRoutingTest(unittest.TestCase):
    def test_planner_routes_app_commands_to_sysadmin(self):
        from agents.planner_agent import Planner as PlannerAgent

        planner = PlannerAgent.__new__(PlannerAgent)
        steps = planner.create_plan("сверни телеграм", mode="")
        self.assertEqual(steps[0]["sysadmin_action"], "app_command")
        self.assertEqual(steps[0]["sysadmin_params"]["action"], "minimize")
        steps = planner.create_plan("сделай скриншот", mode="")
        self.assertEqual(steps[0]["sysadmin_params"]["action"], "screenshot")
        steps = planner.create_plan("расскажи анекдот", mode="")
        self.assertEqual(steps[0]["route"], "social")


if __name__ == "__main__":
    unittest.main()
