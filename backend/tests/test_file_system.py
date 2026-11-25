from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.file_agent import FileAgent
from agents.planner_agent import Planner
from services.file_operation_service import FileOperationService
from services.filesystem_service import FileSystemService
from services.path_security import FileConfirmationRequired, PathSecurityError


class _Bus:
    def __init__(self):
        self.sent = []

    def register_agent(self, name):
        pass

    async def send(self, target, message):
        self.sent.append((target, message))


class FileSandboxTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="jarvis-file-test-"))
        self.workspace = self.base / "workspace"
        self.workspace.mkdir()
        self.outside = self.base / "outside"
        self.outside.mkdir()
        self.fs = FileSystemService(self.base, self.workspace)
        self.ops = FileOperationService(self.fs)

    def tearDown(self):
        for link in self.workspace.glob("junction-*"):
            try:
                os.rmdir(link)
            except OSError:
                pass
        shutil.rmtree(self.base, ignore_errors=True)

    def write(self, relative: str, content: str = "data") -> Path:
        path = self.workspace / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    # ------------------------------------------------------------------
    # path security
    # ------------------------------------------------------------------

    def test_parent_traversal_and_absolute_escape_are_rejected(self):
        for target in ("../outside.txt", "sub/../../outside.txt", str(self.outside / "x.txt")):
            with self.subTest(target=target):
                with self.assertRaises(PathSecurityError):
                    self.fs.read_text(target)

    def test_copy_move_and_delete_cannot_escape_workspace(self):
        self.write("safe.txt", "safe")
        outside_target = self.outside / "copied.txt"
        with self.assertRaises(PathSecurityError):
            self.fs.copy("safe.txt", str(outside_target))
        with self.assertRaises(PathSecurityError):
            self.fs.move("safe.txt", str(outside_target))
        with self.assertRaises(PathSecurityError):
            self.fs.delete("../safe.txt", confirmed=True)
        self.assertTrue((self.workspace / "safe.txt").exists())

    def test_existing_copy_target_requires_confirmation(self):
        self.write("source.txt", "new")
        self.write("target.txt", "old")
        proposal = self.ops.perform("copy", {"source": "source.txt", "destination": "target.txt"}, chat_id="c")
        self.assertTrue(proposal.requires_confirmation)
        self.assertEqual((self.workspace / "target.txt").read_text(encoding="utf-8"), "old")
        self.ops.resolve("c", "да")
        self.assertEqual((self.workspace / "target.txt").read_text(encoding="utf-8"), "new")

    def test_workspace_root_cannot_be_deleted(self):
        with self.assertRaises(PathSecurityError):
            self.fs.delete(".", confirmed=True)

    def test_copy_into_itself_is_rejected(self):
        self.write("folder/a.txt")
        with self.assertRaises(ValueError):
            self.fs.copy("folder", "folder/inner")

    def test_symlink_outside_workspace_is_rejected(self):
        secret = self.outside / "secret.txt"
        secret.write_text("outside", encoding="utf-8")
        link = self.workspace / "link"
        try:
            link.symlink_to(self.outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"symlink unavailable: {error}")
        try:
            with self.assertRaises(PathSecurityError):
                self.fs.read_text("link/secret.txt")
            with self.assertRaises(PathSecurityError):
                self.fs.delete("link", confirmed=True)
        finally:
            if link.exists() or link.is_symlink():
                link.unlink()

    def test_junction_outside_workspace_is_rejected(self):
        secret = self.outside / "junction-secret.txt"
        secret.write_text("outside", encoding="utf-8")
        link = self.workspace / "junction-outside"
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(self.outside)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            self.skipTest(f"junction unavailable: {result.stderr or result.stdout}")
        try:
            with self.assertRaises(PathSecurityError):
                self.fs.read_text("junction-outside/junction-secret.txt")
        finally:
            try:
                os.rmdir(link)
            except OSError:
                pass

    # ------------------------------------------------------------------
    # functionality
    # ------------------------------------------------------------------

    def test_list_read_create_and_info(self):
        self.ops.perform("create_dir", {"target": "Reports"}, chat_id="c")
        self.ops.perform("create_file", {"target": "Reports/notes.txt", "content": "hello"}, chat_id="c")
        listing = self.ops.perform("list", {"target": "Reports"}, chat_id="c")
        self.assertIn("notes.txt", listing.text)
        read = self.ops.perform("read", {"target": "Reports/notes.txt"}, chat_id="c")
        self.assertIn("hello", read.text)
        info = self.ops.perform("info", {"target": "Reports/notes.txt"}, chat_id="c")
        self.assertIn("notes.txt", info.text)
        self.assertIn("Размер", info.text)

    def test_binary_and_large_reads_are_bounded(self):
        binary = self.workspace / "image.bin"
        binary.write_bytes(b"\x00\x01\x02" * 100)
        with self.assertRaises(ValueError):
            self.fs.read_text("image.bin")

        self.ops.perform("create_file", {"target": "large.txt", "content": "x" * 210_000}, chat_id="c")
        result = self.ops.perform("read", {"target": "large.txt"}, chat_id="c")
        self.assertIn("не полностью", result.text)
        self.assertLess(result.text.count("x"), 210_000)

    def test_existing_file_is_not_overwritten_without_confirmation(self):
        self.write("notes.txt", "old")
        proposal = self.ops.perform("write", {"target": "notes.txt", "content": "new"}, chat_id="c")
        self.assertTrue(proposal.requires_confirmation)
        self.assertEqual((self.workspace / "notes.txt").read_text(encoding="utf-8"), "old")
        confirmed = self.ops.resolve("c", "да")
        self.assertIn("Файл записан", confirmed)
        self.assertEqual((self.workspace / "notes.txt").read_text(encoding="utf-8"), "new")

    def test_create_existing_file_never_silently_overwrites(self):
        self.write("notes.txt", "old")
        result = self.ops.perform("create_file", {"target": "notes.txt", "content": "new"}, chat_id="c")
        self.assertIn("уже существует", result.text)
        self.assertEqual((self.workspace / "notes.txt").read_text(encoding="utf-8"), "old")

    def test_append_replace_copy_move_rename(self):
        self.write("notes.txt", "hello")
        proposal = self.ops.perform("append", {"target": "notes.txt", "content": " world"}, chat_id="c")
        self.assertTrue(proposal.requires_confirmation)
        self.ops.resolve("c", "да")
        self.assertEqual((self.workspace / "notes.txt").read_text(encoding="utf-8"), "hello world")
        proposal = self.ops.perform("replace", {"target": "notes.txt", "old": "world", "new": "Jarvis"}, chat_id="c")
        self.assertTrue(proposal.requires_confirmation)
        self.ops.resolve("c", "да")
        self.assertEqual((self.workspace / "notes.txt").read_text(encoding="utf-8"), "hello Jarvis")

        self.ops.perform("copy", {"source": "notes.txt", "destination": "copy.txt"}, chat_id="c")
        self.assertTrue((self.workspace / "copy.txt").exists())
        self.ops.perform("move", {"source": "copy.txt", "destination": "moved.txt"}, chat_id="c")
        self.assertTrue((self.workspace / "moved.txt").exists())
        self.ops.perform("rename", {"source": "moved.txt", "new_name": "final.txt"}, chat_id="c")
        self.assertTrue((self.workspace / "final.txt").exists())

    def test_delete_requires_confirmation_and_quarantines(self):
        self.write("trash-me.txt", "data")
        proposal = self.ops.perform("delete", {"target": "trash-me.txt"}, chat_id="c")
        self.assertTrue(proposal.requires_confirmation)
        self.assertTrue((self.workspace / "trash-me.txt").exists())
        result = self.ops.resolve("c", "да")
        self.assertIn("корзину", result)
        self.assertFalse((self.workspace / "trash-me.txt").exists())
        self.assertTrue(any((self.workspace / ".trash").iterdir()))

    def test_directory_delete_prompt_reports_children(self):
        self.write("folder/a.txt")
        self.write("folder/b.txt")
        proposal = self.ops.perform("delete", {"target": "folder"}, chat_id="c")
        self.assertTrue(proposal.requires_confirmation)
        self.assertIn("вложенных объектов: 2", proposal.text)
        self.ops.resolve("c", "да")
        self.assertFalse((self.workspace / "folder").exists())

    def test_search_filters_and_largest(self):
        self.write("docs/readme.md", "x")
        self.write("docs/report.pdf", "x" * 2048)
        self.write("images/photo.png", "x" * 4096)
        by_ext = self.ops.perform("search", {"extension": "pdf"}, chat_id="c")
        self.assertIn("report.pdf", by_ext.text)
        self.assertNotIn("readme.md", by_ext.text)
        by_size = self.ops.perform("search", {"min_size": 3000}, chat_id="c")
        self.assertIn("photo.png", by_size.text)
        largest = self.ops.perform("largest", {}, chat_id="c")
        self.assertIn("photo.png", largest.text)

    def test_secret_config_is_redacted(self):
        self.write("config.json", json.dumps({"api_key": "super-secret", "name": "x"}))
        result = self.fs.read_text("config.json")
        self.assertIn("***", result["content"])
        self.assertNotIn("super-secret", result["content"])

    # ------------------------------------------------------------------
    # confirmation lifecycle
    # ------------------------------------------------------------------

    def test_cancel_does_not_delete(self):
        self.write("keep.txt")
        self.ops.perform("delete", {"target": "keep.txt"}, chat_id="c")
        self.assertIn("отменена", self.ops.resolve("c", "нет"))
        self.assertTrue((self.workspace / "keep.txt").exists())

    def test_ttl_and_late_yes_do_not_delete(self):
        self.write("keep.txt")
        self.ops.perform("delete", {"target": "keep.txt"}, chat_id="c")
        self.ops._pending["c"].created_at -= 121
        self.assertIsNone(self.ops.pending_for("c"))
        self.assertIsNone(self.ops.resolve("c", "да"))
        self.assertIn("Ничего не выполняется", self.ops.consume_cancelled_confirmation("c", "да"))
        self.assertTrue((self.workspace / "keep.txt").exists())

    def test_failed_file_operation_sets_cancel_guard(self):
        self.ops.perform("delete", {"target": "missing.txt"}, chat_id="c")
        self.assertIn("Ничего не выполняется", self.ops.consume_cancelled_confirmation("c", "да"))

    def test_cross_chat_confirmation_is_isolated(self):
        self.write("keep.txt")
        self.ops.perform("delete", {"target": "keep.txt"}, chat_id="a")
        self.assertIsNone(self.ops.resolve("b", "да"))
        self.assertTrue((self.workspace / "keep.txt").exists())
        self.assertIsNotNone(self.ops.resolve("a", "нет"))

    def test_parameters_cannot_be_changed_after_proposal(self):
        self.write("notes.txt", "old")
        self.ops.perform("write", {"target": "notes.txt", "content": "approved"}, chat_id="c")
        # A later user message cannot supply a different payload.
        self.ops.resolve("c", "да")
        self.assertEqual((self.workspace / "notes.txt").read_text(encoding="utf-8"), "approved")

    def test_second_proposal_replaces_first(self):
        self.write("first.txt")
        self.write("second.txt")
        self.ops.perform("delete", {"target": "first.txt"}, chat_id="c")
        self.ops.perform("delete", {"target": "second.txt"}, chat_id="c")
        self.ops.resolve("c", "да")
        self.assertTrue((self.workspace / "first.txt").exists())
        self.assertFalse((self.workspace / "second.txt").exists())

    def test_changed_object_type_blocks_delete(self):
        self.write("changing.txt")
        self.ops.perform("delete", {"target": "changing.txt"}, chat_id="c")
        (self.workspace / "changing.txt").unlink()
        (self.workspace / "changing.txt").mkdir()
        answer = self.ops.resolve("c", "да")
        self.assertIn("Тип объекта изменился", answer)
        self.assertTrue((self.workspace / "changing.txt").is_dir())

    def test_path_revalidation_blocks_post_proposal_symlink_swap(self):
        self.write("victim.txt")
        self.ops.perform("delete", {"target": "victim.txt"}, chat_id="c")
        (self.workspace / "victim.txt").unlink()
        outside_file = self.outside / "outside.txt"
        outside_file.write_text("do not delete", encoding="utf-8")
        try:
            (self.workspace / "victim.txt").symlink_to(outside_file)
        except OSError as error:
            self.skipTest(f"symlink unavailable: {error}")
        result = self.ops.resolve("c", "да")
        # Either refusal is correct: the generic failure text or the path
        # guard's own message.  The test used to be skipped on this host
        # (no symlink privilege), so only the first wording was ever seen;
        # what matters is that nothing outside the workspace is touched.
        self.assertTrue(
            "не выполнена" in result.lower() or "вне разрешённой рабочей папки" in result.lower(),
            result,
        )
        self.assertNotIn("Подтверждение получено", result)
        self.assertTrue(outside_file.exists())

    def test_post_proposal_junction_swap_is_revalidated(self):
        victim = self.workspace / "victim-folder"
        victim.mkdir()
        (victim / "inside.txt").write_text("inside", encoding="utf-8")
        self.ops.perform("delete", {"target": "victim-folder"}, chat_id="c")
        shutil.rmtree(victim)
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(victim), str(self.outside)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            self.skipTest(f"junction unavailable: {result.stderr or result.stdout}")
        try:
            answer = self.ops.resolve("c", "да")
            self.assertTrue(self.outside.exists())
            self.assertNotIn("Подтверждение получено", answer)
        finally:
            try:
                os.rmdir(victim)
            except OSError:
                pass


class FileRoutingTests(unittest.TestCase):
    def setUp(self):
        self.planner = Planner(_Bus())

    def test_workspace_file_requests_route_to_file(self):
        for text in (
            "Покажи файлы в рабочей папке",
            "Открой папку projects",
            "Прочитай README.md",
            "Создай папку Reports",
            "Перемести README.md в Reports",
            "Удали notes.txt",
            "Найди все PDF",
        ):
            with self.subTest(text=text):
                step = self.planner.create_plan(text)[0]
                self.assertEqual(step["route"], "files")

    def test_system_folder_and_social_do_not_route_to_file(self):
        system_step = self.planner.create_plan("Открой папку Загрузки")[0]
        self.assertEqual(system_step["route"], "system")
        social_step = self.planner.create_plan("Расскажи, что такое файловая система")[0]
        self.assertEqual(social_step["route"], "social")

    def test_parser_covers_examples(self):
        agent = FileAgent(_Bus())
        cases = {
            "Покажи файлы в рабочей папке": "list",
            "Прочитай README.md": "read",
            "Создай папку Reports": "create_dir",
            "Создай файл notes.txt": "create_file",
            "Добавь строку в файл notes.txt: привет": "append",
            "Скопируй README.md в папку backup": "copy",
            "Перемести README.md в Reports": "move",
            "Переименуй notes.txt в archive.txt": "rename",
            "Удали notes.txt": "delete",
            "Найди все PDF": "search",
            "Покажи, что занимает больше всего места": "largest",
            "Удали этот файл": "clarify",
            "Расскажи, что такое файловая система": "clarify",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(agent._parse(text)[0], expected)

    def test_agent_returns_operation_result(self):
        base = Path(tempfile.mkdtemp(prefix="jarvis-file-agent-"))
        workspace = base / "workspace"
        workspace.mkdir()
        try:
            ops = FileOperationService(FileSystemService(base, workspace))
            bus = _Bus()
            agent = FileAgent(bus)
            with patch("agents.file_agent.FILE_OPERATIONS", ops):
                asyncio.run(agent.handle_message({
                    "type": "tool_request",
                    "payload": {
                        "original_msg_id": "m1",
                        "chat_id": "c",
                        "goal": "Создай папку Reports",
                        "step": "Создай папку Reports",
                        "step_meta": {},
                    },
                }))
            self.assertIn("Папка создана", bus.sent[0][1]["payload"]["result"])
        finally:
            shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
