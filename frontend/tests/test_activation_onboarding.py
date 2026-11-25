"""First-run activation dialog, Lite locks and the guided tour."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

FRONTEND = Path(__file__).resolve().parents[1]
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["JARVIS_ONBOARDING_VOICE"] = "0"  # never play audio from tests

from PySide6.QtCore import QObject, QPoint, Qt, Signal  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QListWidget, QPushButton, QWidget  # noqa: E402

from features import activation, edition  # noqa: E402

LITE_STATE = {
    "edition": "lite", "edition_label": "Lite", "activated": True, "source": "license", "version": "0.3.0",
    "features": {"knowledge_library": False, "telegram": False, "browser": False, "dictation": False,
                 "llm_providers": False},
    "pro_features": {"dictation": "Диктовка в любое окно"},
}


class _Settings:
    def __init__(self):
        self.data = {}

    def value(self, key, default=None, type=None):
        return self.data.get(key, default)

    def setValue(self, key, value):
        self.data[key] = value


class _Composer(QObject):
    voice_requested = Signal()


class _Window(QWidget):
    def __init__(self):
        super().__init__()
        self.resize(900, 600)
        self.jarvis_button = QPushButton("START", self)
        self.jarvis_button.setGeometry(380, 220, 150, 150)
        self.menu = QListWidget(self)
        self.menu.addItems(["АССИСТЕНТ", "НОВЫЙ ЧАТ", "ВОЗМОЖНОСТИ", "НАСТРОЙКИ"])
        self.menu.setGeometry(10, 10, 180, 180)
        self.composer = _Composer()
        self.dictation_calls = 0
        self.notices = []
        self.composer.voice_requested.connect(self.toggle_voice_from_composer)

    def toggle_voice_from_composer(self):
        self.dictation_calls += 1

    def show_status_message(self, message):
        self.notices.append(message)


class _HudWindow(_Window):
    def __init__(self):
        super().__init__()
        self.actions = []

    def handle_hud_panel_action(self, action, source_key=None):
        self.actions.append((action, source_key))


class _InstantCall(QObject):
    """Replaces the HTTP worker: answers synchronously from a table."""

    done = Signal(object, object)
    answers = {}
    requests = []

    def start(self, method, path, payload=None, timeout=20.0):
        _InstantCall.requests.append((method, path, payload))
        data, error = _InstantCall.answers[(method, path)]
        self.done.emit(data, error)


class ActivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        _InstantCall.requests = []
        edition.set_state({})

    def tearDown(self):
        edition.set_state({})

    def test_signed_out_user_logs_in_then_activates_key(self):
        _InstantCall.answers = {
            ("POST", "/api/account/login"): ({"status": "waiting", "message": "Завершите вход"}, None),
            ("GET", "/api/account/login"): ({"status": "signed_in", "message": "Вы вошли как Иван."}, None),
            ("POST", "/api/edition/activate"): (dict(LITE_STATE), None),
        }
        with patch.object(activation, "_Call", _InstantCall):
            dialog = activation.ActivationDialog({"activated": False, "login": {"status": "idle"}})
            self.assertEqual(dialog.pages.currentIndex(), 0)
            dialog.telegram_button.click()
            self.assertEqual(_InstantCall.requests[-1], ("POST", "/api/account/login", {"provider": "telegram"}))
            dialog._poll_login()
            self.assertEqual(dialog.pages.currentIndex(), 1)
            dialog.key_edit.setText("JRV-AAAA-BBBB")
            dialog.activate_button.click()
            self.assertEqual(dialog.pages.currentIndex(), 2)
            self.assertIn("Lite", dialog.done_label.text())
            self.assertEqual(edition.edition_label(), "Lite")

    def test_email_password_sign_in_moves_to_key_page_and_forgets_password(self):
        _InstantCall.answers = {
            ("POST", "/api/account/login/password"): ({"status": "signed_in", "message": "Вы вошли как Иван."}, None),
        }
        with patch.object(activation, "_Call", _InstantCall):
            dialog = activation.ActivationDialog({"activated": False, "login": {"status": "idle"}})
            dialog.password_button.click()
            self.assertEqual(dialog.pages.currentIndex(), 0)  # empty fields: no request
            self.assertEqual(_InstantCall.requests, [])
            dialog.email_edit.setText("ivan@mail.ru")
            dialog.password_edit.setText("secret-1")
            dialog.password_button.click()
        self.assertEqual(_InstantCall.requests[-1][2], {"email": "ivan@mail.ru", "password": "secret-1"})
        self.assertEqual(dialog.pages.currentIndex(), 1)
        self.assertEqual(dialog.password_edit.text(), "")

    def test_wrong_password_stays_on_login_page(self):
        _InstantCall.answers = {("POST", "/api/account/login/password"): (None, "Неверная почта или пароль")}
        with patch.object(activation, "_Call", _InstantCall):
            dialog = activation.ActivationDialog({"activated": False, "login": {"status": "idle"}})
            dialog.email_edit.setText("ivan@mail.ru")
            dialog.password_edit.setText("bad")
            dialog.password_button.click()
        self.assertEqual(dialog.pages.currentIndex(), 0)
        self.assertEqual(dialog.status.text(), "Неверная почта или пароль")
        self.assertTrue(dialog.password_button.isEnabled())

    def test_account_window_shows_the_activation_session(self):
        state = dict(LITE_STATE, licensee="Иван", login={
            "status": "signed_in", "provider": "telegram",
            "account": {"name": "Данил", "email": "d***@gmail.com", "provider": "telegram"}})
        summary = activation.account_summary(state)
        self.assertTrue(summary["signed_in"])
        self.assertEqual(summary["account"], "Аккаунт: Данил, d***@gmail.com (вход: Telegram)")
        self.assertEqual(summary["license"], "Лицензия: Jarvis Lite, активирована на этом компьютере")
        with patch.object(edition, "fetch_state", return_value=state):
            dialog = activation.CabinetAccountDialog()
        self.assertIn("Данил", dialog.info.text())
        self.assertFalse(dialog.login_button.isVisibleTo(dialog))
        self.assertTrue(dialog.logout_button.isVisibleTo(dialog))

    def test_profile_is_filled_from_the_signed_in_account(self):
        settings = _Settings()
        state = {"login": {"status": "signed_in", "account": {"name": "Иван", "email": "ivan@mail.ru"}}}
        self.assertTrue(activation.sync_profile_from_account(settings, state))
        self.assertEqual(settings.data["profile_email"], "ivan@mail.ru")
        self.assertEqual(settings.data["profile_display_name"], "Иван")
        # user edits win; masked e-mails are never written
        settings.data["profile_display_name"] = "Ваня"
        settings.data.pop("profile_email")
        masked = {"login": {"status": "signed_in", "account": {"name": "Иван", "email": "i***@mail.ru"}}}
        activation.sync_profile_from_account(settings, masked)
        self.assertNotIn("profile_email", settings.data)
        self.assertEqual(settings.data["profile_display_name"], "Ваня")
        self.assertFalse(activation.sync_profile_from_account(settings, {"login": {"status": "idle"}}))

    def test_account_window_signed_out_offers_login(self):
        state = dict(LITE_STATE, login={"status": "idle"})
        with patch.object(edition, "fetch_state", return_value=state):
            dialog = activation.CabinetAccountDialog()
        self.assertIn("вход не выполнен", dialog.info.text())
        self.assertTrue(dialog.login_button.isVisibleTo(dialog))
        _InstantCall.answers = {
            ("POST", "/api/account/login/password"): ({"status": "signed_in"}, None)}
        with patch.object(activation, "_Call", _InstantCall):
            login = activation.CabinetLoginDialog(state)
            login.email_edit.setText("a@b.ru")
            login.password_edit.setText("x")
            login.password_button.click()
        self.assertEqual(login.result(), QDialog.DialogCode.Accepted)  # no key step here

    def test_refused_key_keeps_dialog_on_key_page_with_site_message(self):
        message = "Этот ключ уже активирован другим аккаунтом."
        _InstantCall.answers = {("POST", "/api/edition/activate"): (None, message)}
        with patch.object(activation, "_Call", _InstantCall):
            dialog = activation.ActivationDialog({"activated": False, "login": {"status": "signed_in"}})
            self.assertEqual(dialog.pages.currentIndex(), 1)
            dialog.key_edit.setText("JRV-USED")
            dialog.activate_button.click()
        self.assertEqual(dialog.pages.currentIndex(), 1)
        self.assertEqual(dialog.status.text(), message)
        self.assertTrue(dialog.activate_button.isEnabled())

    def test_closing_activation_quits_jarvis(self):
        window = _Window()

        class ClosedDialog:
            def __init__(self, state, parent=None):
                self.result_state = {}

            def exec(self):
                return QDialog.DialogCode.Rejected

        with patch.object(edition, "fetch_state", return_value={"activated": False, "login": {}}), \
                patch.object(activation, "ActivationDialog", ClosedDialog), \
                patch.object(activation, "install_locks") as locks:
            self.assertFalse(activation.run_first_start(window, _Settings()))
        locks.assert_not_called()

    def test_first_start_silences_startup_phrase_until_tour_ends(self):
        window = _Window()
        state = dict(LITE_STATE)
        with patch.object(edition, "fetch_state", side_effect=lambda: (edition.set_state(state), state)[1]), \
                patch.object(activation, "start_tour") as tour:
            self.assertTrue(activation.run_first_start(window, _Settings()))
            self.assertTrue(window._onboarding_active)  # tour pending -> startup phrase muted
            QTest.qWait(1300)
            tour.assert_called_once()
        # jarvis_ui.play_startup_diagnostic honours the flag (source contract:
        # importing the whole main window here would start its services)
        source = (FRONTEND / "jarvis_ui.py").read_text(encoding="utf-8")
        body = source[source.index("def play_startup_diagnostic"):]
        body = body[:body.index("\n    def ", 10)]
        self.assertIn('getattr(self, "_onboarding_active", False)', body)
        self.assertLess(body.index("_onboarding_active"), body.index("PlaySound"))

    def test_developer_run_skips_activation_and_tour(self):
        window = _Window()
        state = dict(LITE_STATE, edition="pro", source="developer",
                     features={k: True for k in LITE_STATE["features"]})
        with patch.object(edition, "fetch_state", side_effect=lambda: (edition.set_state(state), state)[1]), \
                patch.object(activation, "start_tour") as tour, patch.object(activation, "ActivationDialog") as gate:
            self.assertTrue(activation.run_first_start(window, _Settings()))
            QTest.qWait(1300)
        gate.assert_not_called()
        tour.assert_not_called()

    def test_lite_locks_dictation_with_pro_message(self):
        edition.set_state(LITE_STATE)
        window = _Window()
        activation.install_locks(window)
        window.composer.voice_requested.emit()
        self.assertEqual(window.dictation_calls, 0)
        self.assertTrue(window.notices and "PRO" in window.notices[0])

    def test_pro_keeps_dictation(self):
        edition.set_state(dict(LITE_STATE, edition="pro", features={"dictation": True}))
        window = _Window()
        activation.install_locks(window)
        window.composer.voice_requested.emit()
        self.assertEqual(window.dictation_calls, 1)

    def test_lite_provider_lock(self):
        edition.set_state(LITE_STATE)
        self.assertTrue(edition.allows_provider("ollama"))
        # Owner decision 2026-11-25: own cloud key and FreeLLMAPI in Lite.
        self.assertTrue(edition.allows_provider("deepseek"))
        self.assertTrue(edition.allows_provider("freellmapi"))
        self.assertFalse(edition.allows_provider("codex"))
        edition.set_state({})
        self.assertTrue(edition.allows_provider("deepseek"))


class OnboardingVoiceTests(unittest.TestCase):
    def test_every_hint_has_a_matching_jarvis_wav(self):
        manifest = activation.voice_manifest()
        wanted = dict(activation.ACTIVATION_PHRASES)
        for index, step in enumerate(activation.TOUR_STEPS):
            wanted[activation.tour_phrase_id(index)] = step[2]
        with patch.dict(os.environ, {"JARVIS_ONBOARDING_VOICE": "1"}):
            for phrase_id, text in wanted.items():
                self.assertEqual((manifest.get(phrase_id) or {}).get("text"), text, phrase_id)
                self.assertIsNotNone(activation.voice_path(phrase_id, text), phrase_id)
                # Windows PlaySound needs a real RIFF header (Fish streams
                # placeholder sizes that PlaySound silently rejects).
                import wave

                with wave.open(str(activation.voice_path(phrase_id, text))) as wav:
                    self.assertGreater(wav.getnframes() / wav.getframerate(), 1.0, phrase_id)
                raw = activation.voice_path(phrase_id, text).read_bytes()[:8]
                self.assertNotEqual(raw[4:8], b"\xff\xff\xff\xff"[:4], phrase_id)
                self.assertLess(int.from_bytes(raw[4:8], "little"), 0xFF000000, phrase_id)
            # an edited hint must not play the old recording
            self.assertIsNone(activation.voice_path("tour_01", "другой текст"))

    def test_voice_can_be_muted(self):
        text = activation.TOUR_STEPS[0][2]
        self.assertIsNone(activation.voice_path("tour_01", text))


class TourTests(unittest.TestCase):
    # Qt deletes overlays later (deleteLater); keep their windows alive for
    # the whole class so a garbage-collected window never takes a pending
    # overlay down with it mid-test.
    keep_alive = []

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        QTest.qWait(50)

    def test_tour_waits_for_click_on_highlighted_button_and_skips_missing_controls(self):
        window = _Window()
        self.keep_alive.append(window)
        window.show()
        settings = _Settings()
        edition.set_state(LITE_STATE)
        overlay = activation.start_tour(window, settings, force=True)
        self.assertIsNotNone(overlay)
        self.assertEqual(overlay.index, 0)  # START button
        self.assertFalse(overlay.next_button.isVisible())
        self.assertTrue(overlay.hole.contains(window.jarvis_button.geometry().center()))
        QTest.mouseClick(window.jarvis_button, Qt.MouseButton.LeftButton)
        QTest.qWait(700)
        # HUD, chat and toggles do not exist in this fake window -> skipped
        self.assertEqual(activation.TOUR_STEPS[overlay.index][1], "АССИСТЕНТ")
        item = window.menu.findItems("АССИСТЕНТ", Qt.MatchFlag.MatchExactly)[0]
        QTest.mouseClick(window.menu.viewport(), Qt.MouseButton.LeftButton, pos=window.menu.visualItemRect(item).center())
        QTest.qWait(700)
        self.assertIsNone(activation.TOUR_STEPS[overlay.index][0])  # final message
        # the hint text is never clipped
        label = overlay.text_label
        self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
        overlay.next_button.click()
        self.assertEqual(settings.data[activation.TOUR_SETTINGS_KEY], "0.3.0")
        self.assertIsNone(activation.start_tour(window, settings))  # once per version
        edition.set_state({})

    def test_hud_command_step_advances_when_the_action_runs(self):
        window = _HudWindow()
        self.keep_alive.append(window)
        chat = QPushButton("CHAT", window)
        chat.setGeometry(300, 40, 90, 44)
        window.hud_panel_button_map = {"CHAT": chat}
        window.show()
        steps = [("hud:CHAT", None, "Нажмите CHAT", True), (None, None, "Готово", False)]
        overlay = activation.TourOverlay(window, steps)
        overlay.start()
        self.assertEqual(overlay.index, 0)
        self.assertFalse(overlay.next_button.isVisible())
        window.handle_hud_panel_action("CHAT", "CHAT")  # what the HUD router calls
        QTest.qWait(700)
        self.assertEqual(overlay.index, 1)
        self.assertEqual(window.actions, [("CHAT", "CHAT")])  # the real action still ran
        self.assertNotIn("handle_hud_panel_action", window.__dict__)  # patch removed
        overlay.finish()

    def test_lower_hud_icon_ring_is_tight(self):
        window = _Window()
        icon = QPushButton(window)
        icon.setObjectName("hudPanelIcon")
        icon.setGeometry(400, 400, 84, 68)
        window.hud_panel_button_map = {"SET": icon}
        window.show()
        self.keep_alive.append(window)
        overlay = activation.TourOverlay(window, [("hud:SET", None, "SET", False)])
        rect = overlay._target_rect(overlay.steps[0])
        self.assertLess(rect.width(), 84)
        self.assertEqual(rect.center(), icon.geometry().center())
        overlay.finish()

    def test_skip_finishes_tour(self):
        window = _Window()
        self.keep_alive.append(window)
        window.show()
        settings = _Settings()
        overlay = activation.start_tour(window, settings, force=True)
        overlay.skip_button.click()
        self.assertIn(activation.TOUR_SETTINGS_KEY, settings.data)
        self.assertFalse(overlay.isVisible())


if __name__ == "__main__":
    unittest.main()
