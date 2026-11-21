from __future__ import annotations

import asyncio
import time
import unittest
from unittest.mock import patch

from agents.performance_agent import PerformanceAgent
from agents.planner_agent import Planner
import computer_control as _computer_control
from computer_control import CONFIRMATION_TIMEOUT, has_pending_confirmation, run_command
from services.sysadmin_service import SysadminService


class _Bus:
    def __init__(self):
        self.sent = []

    def register_agent(self, name):
        pass

    async def send(self, target, message):
        self.sent.append((target, message))


class _Power:
    def __init__(self):
        self.calls = []

    def execute_power(self, intent, *, confirmed):
        self.calls.append((intent, confirmed))


class SysadminPlannerTests(unittest.TestCase):
    def setUp(self):
        self.planner = Planner(_Bus())

    def action_for(self, text):
        step = self.planner.create_plan(text)[0]
        return step.get("sysadmin_action"), step.get("sysadmin_params")

    def test_system_questions_route_to_sysadmin(self):
        self.assertEqual(self.action_for("Сколько сейчас занято оперативной памяти?")[0], "memory")
        self.assertEqual(self.action_for("Насколько загружен процессор?")[0], "cpu")
        self.assertEqual(self.action_for("Сколько свободного места на диске C?")[0], "disks")
        self.assertEqual(self.action_for("Покажи характеристики компьютера")[0], "hardware")
        self.assertEqual(self.action_for("Что сейчас сильнее всего нагружает систему?")[0], "top")

    def test_tools_and_state_actions_route_to_sysadmin(self):
        self.assertEqual(self.action_for("Открой диспетчер задач")[0], "open_task_manager")
        self.assertEqual(self.action_for("Открой диспетчер устройств")[0], "open_device_manager")
        self.assertEqual(self.action_for("Открой управление дисками")[0], "open_disk_management")
        self.assertEqual(self.action_for("Запусти настройки Windows")[0], "open_settings")
        self.assertEqual(self.action_for("Выключи звук")[0], "mute")
        self.assertEqual(self.action_for("Включи звук")[0], "unmute")
        self.assertEqual(self.action_for("Перезагрузи компьютер")[0], "reboot")
        self.assertEqual(self.action_for("Выключи компьютер")[0], "shutdown")

    def test_ordinary_conversation_stays_social(self):
        for text in ("Привет, как дела?", "Что нового?", "Расскажи шутку"):
            with self.subTest(text=text):
                step = self.planner.create_plan(text)[0]
                self.assertEqual(step["route"], "social")
                self.assertNotIn("sysadmin_action", step)

    def test_disk_letter_is_extracted(self):
        action, params = self.action_for("Сколько свободного места на диске D?")
        self.assertEqual(action, "disks")
        self.assertEqual(params["drive"].upper(), "D")

    def test_volume_and_memory_phrasing(self):
        action, params = self.action_for("Поставь громкость 40")
        self.assertEqual(action, "volume")
        self.assertEqual(params["percent"], 40)
        self.assertEqual(self.action_for("Покажи, что происходит с оперативкой")[0], "memory")

    def test_close_app_prefix_is_normalized(self):
        action, params = self.action_for("Закрой приложение notepad")
        self.assertEqual(action, "close_app")
        self.assertEqual(params["target"], "notepad")


class SysadminServiceTests(unittest.TestCase):
    def setUp(self):
        self.power = _Power()
        self.service = SysadminService(power_executor=self.power)

    def test_read_only_report_is_safe(self):
        result = self.service.execute("status")
        self.assertFalse(result.requires_confirmation)
        self.assertIn("Состояние компьютера", result.text)

    def test_open_tool_is_safe_and_reports_success(self):
        with patch("services.sysadmin_service.os.startfile") as start:
            result = self.service.execute("open_task_manager")
        self.assertFalse(result.requires_confirmation)
        self.assertIn("Диспетчер задач открыт", result.text)
        start.assert_called_once_with("taskmgr.exe")

    def test_local_drive_opens_root_directly(self):
        with patch("services.sysadmin_service.os.startfile") as start:
            text = self.service._open_folder("C:")
        self.assertIn("Открываю диск C", text)
        start.assert_called_once_with("C:\\")

    def test_unavailable_disk_enumeration_is_reported(self):
        with patch("services.sysadmin_service.psutil.disk_partitions", side_effect=OSError("no disks")):
            text = self.service.disks_report()
        self.assertIn("недоступна", text)

    def test_state_action_requires_confirmation_and_executes_after_yes(self):
        with patch.object(SysadminService, "_set_mute", return_value="Звук выключен.") as mute:
            proposal = self.service.execute("mute", chat_id="chat-1")
            self.assertTrue(proposal.requires_confirmation)
            self.assertFalse(mute.called)
            self.assertIn("выключить звук", proposal.text)

            reply = self.service.resolve("chat-1", "да")

        self.assertIn("Звук выключен", reply)
        mute.assert_called_once_with(True)

    def test_no_cancels_without_execution(self):
        with patch.object(SysadminService, "_set_mute") as mute:
            self.service.execute("mute", chat_id="chat-1")
            reply = self.service.resolve("chat-1", "нет")

        self.assertIn("отменена", reply)
        self.assertFalse(mute.called)

    def test_pending_is_bound_to_one_chat(self):
        with patch.object(SysadminService, "_set_mute", return_value="muted"):
            self.service.execute("mute", chat_id="chat-1")
            self.assertIsNone(self.service.resolve("chat-2", "да"))
            self.assertIsNotNone(self.service.resolve("chat-1", "да"))

    def test_pending_expires(self):
        with patch.object(SysadminService, "_set_mute") as mute:
            self.service.execute("mute", chat_id="chat-1")
            pending = self.service._pending["chat-1"]
            pending.created_at -= 121
            self.assertIsNone(self.service.pending_for("chat-1"))
            self.assertIsNone(self.service.resolve("chat-1", "да"))
            self.assertFalse(mute.called)

    def test_late_yes_after_cancel_gets_truthful_notice(self):
        self.service.execute("reboot", chat_id="chat-1")
        self.service.cancel("chat-1", remember=True)

        reply = self.service.consume_cancelled_confirmation("chat-1", "да")

        self.assertIn("Ничего не выполняется", reply)
        self.assertEqual(self.power.calls, [])

    def test_late_yes_after_expiry_gets_truthful_notice(self):
        self.service.execute("shutdown", chat_id="chat-1")
        self.service._pending["chat-1"].created_at -= 121
        self.assertIsNone(self.service.pending_for("chat-1"))

        reply = self.service.consume_cancelled_confirmation("chat-1", "да")

        self.assertIn("Ничего не выполняется", reply)
        self.assertEqual(self.power.calls, [])

    def test_other_message_clears_cancelled_marker(self):
        self.service.execute("reboot", chat_id="chat-1")
        self.service.cancel("chat-1", remember=True)

        self.assertIsNone(self.service.consume_cancelled_confirmation("chat-1", "что нового"))
        self.assertIsNone(self.service.consume_cancelled_confirmation("chat-1", "да"))

    def test_stored_parameters_cannot_be_substituted(self):
        calls = []

        def close(target, *, confirmed):
            calls.append((target, confirmed))
            return "closed"

        with patch.object(SysadminService, "_close_app", side_effect=close):
            self.service.execute("close_app", {"target": "notepad"}, chat_id="chat-1")
            self.service.resolve("chat-1", "да")

        self.assertEqual(calls, [("notepad", True)])

    def test_second_proposal_replaces_the_first(self):
        with patch.object(SysadminService, "_set_mute") as mute, patch.object(
            SysadminService, "_set_volume", return_value="volume"
        ) as volume:
            self.service.execute("mute", chat_id="chat-1")
            self.service.execute("volume", {"percent": 30}, chat_id="chat-1")
            self.service.resolve("chat-1", "да")

        self.assertFalse(mute.called)
        volume.assert_called_once_with(30)

    def test_chat_and_voice_pending_are_independent(self):
        with patch.object(SysadminService, "_set_mute") as mute:
            self.service.execute("mute", chat_id="chat-1")
            self.service.resolve("chat-1", "да")
            self.assertTrue(mute.called)

        # A chat confirmation must not consume a voice proposal.
        _computer_control.PENDING_CONFIRMATION = "reboot"
        _computer_control.PENDING_CONFIRMATION_AT = time.time()
        try:
            self.assertTrue(has_pending_confirmation())
        finally:
            _computer_control.PENDING_CONFIRMATION = None
            _computer_control.PENDING_CONFIRMATION_AT = 0.0

    def test_voice_confirmation_does_not_consume_chat_proposal(self):
        with patch.object(SysadminService, "_set_mute") as mute:
            self.service.execute("mute", chat_id="chat-1")
            _computer_control.PENDING_CONFIRMATION = None
            _computer_control.PENDING_CONFIRMATION_AT = 0.0
            run_command("да")
            self.assertFalse(mute.called)
            self.assertIsNotNone(self.service.pending_for("chat-1"))

    def test_critical_action_uses_power_boundary_only_after_confirmation(self):
        proposal = self.service.execute("reboot", chat_id="chat-1")
        self.assertTrue(proposal.requires_confirmation)
        self.assertEqual(self.power.calls, [])

        reply = self.service.resolve("chat-1", "да")

        self.assertIn("Перезагружаю", reply)
        self.assertEqual(self.power.calls, [("reboot", True)])

    def test_protected_process_is_never_closed(self):
        with patch.object(SysadminService, "_close_app", return_value="protected"):
            proposal = self.service.execute("close_app", {"target": "explorer.exe"}, chat_id="c")
            self.assertTrue(proposal.requires_confirmation)


class PerformanceAgentTests(unittest.TestCase):
    def test_agent_returns_sysadmin_result(self):
        bus = _Bus()
        agent = PerformanceAgent(bus)
        with patch("agents.performance_agent.SYSADMIN.execute") as execute:
            execute.return_value.text = "CPU: 10%"
            execute.return_value.requires_confirmation = False
            asyncio.run(agent.handle_message({
                "type": "tool_request",
                "payload": {
                    "original_msg_id": "m1",
                    "chat_id": "chat-1",
                    "step_meta": {"sysadmin_action": "cpu", "sysadmin_params": {}},
                },
            }))

        self.assertEqual(bus.sent[0][1]["payload"]["result"], "CPU: 10%")


class VoiceConfirmationTests(unittest.TestCase):
    def setUp(self):
        _computer_control.PENDING_CONFIRMATION = None
        _computer_control.PENDING_CONFIRMATION_AT = 0.0

    def tearDown(self):
        _computer_control.PENDING_CONFIRMATION = None
        _computer_control.PENDING_CONFIRMATION_AT = 0.0

    def test_expired_confirmation_does_not_execute(self):
        executed = []
        with patch.dict(_computer_control.ACTIONS, {"reboot": lambda: executed.append(1)}):
            _computer_control.PENDING_CONFIRMATION = "reboot"
            _computer_control.PENDING_CONFIRMATION_AT = time.time() - CONFIRMATION_TIMEOUT - 1
            self.assertFalse(has_pending_confirmation())
            run_command("да")

        self.assertEqual(executed, [])

    def test_fresh_confirmation_executes_once(self):
        executed = []
        with patch.dict(_computer_control.ACTIONS, {"reboot": lambda: executed.append(1)}):
            _computer_control.PENDING_CONFIRMATION = "reboot"
            _computer_control.PENDING_CONFIRMATION_AT = time.time()
            run_command("да")

        self.assertEqual(executed, [1])

    def test_voice_shutdown_is_gated_before_execution(self):
        executed = []
        with patch.dict(_computer_control.ACTIONS, {"shutdown": lambda: executed.append(1)}):
            run_command("выключи компьютер")
            self.assertTrue(has_pending_confirmation())
            self.assertEqual(executed, [])
            run_command("нет")
            self.assertFalse(has_pending_confirmation())
            self.assertEqual(executed, [])


if __name__ == "__main__":
    unittest.main()
