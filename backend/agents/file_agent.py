from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid

from core.agent_base import Agent
from services.file_operation_service import FILE_OPERATIONS

logger = logging.getLogger("jarvis.file")


class FileAgent(Agent):
    """Natural-language FILE 1.0 router.

    The agent only chooses a fixed operation and its parameters.  All path
    validation and filesystem work belongs to FileSystemService/PathSecurity.
    """

    def __init__(self, bus):
        super().__init__("file", bus)

    async def handle_message(self, msg):
        if msg["type"] != "tool_request":
            return

        payload = msg["payload"]
        request_id = payload["original_msg_id"]
        step_meta = payload.get("step_meta") or {}
        chat_id = str(payload.get("chat_id") or "default")

        action = step_meta.get("file_action")
        params = step_meta.get("file_params") or {}
        if not action:
            action, params = self._parse(payload.get("goal") or payload.get("step") or "")

        if action == "clarify":
            result = params.get("message") or "Уточните файловую операцию и путь."
        else:
            try:
                if action in {"search", "largest"}:
                    outcome = await asyncio.to_thread(
                        FILE_OPERATIONS.perform, action, params, chat_id=chat_id
                    )
                else:
                    outcome = FILE_OPERATIONS.perform(action, params, chat_id=chat_id)
                result = outcome.text
            except Exception:
                logger.exception("file operation failed")
                result = "Файловая операция не выполнена. Проверьте путь и права доступа."

        await self.bus.send(
            "executor",
            {
                "id": str(uuid.uuid4()),
                "from": self.name,
                "to": "executor",
                "type": "tool_result",
                "payload": {
                    "original_msg_id": request_id,
                    "result": result,
                },
            },
        )

    # ------------------------------------------------------------------
    # natural-language parsing (fixed verbs, no shell/LLM)
    # ------------------------------------------------------------------

    @staticmethod
    def _clean(text: str) -> str:
        return " ".join(str(text or "").lower().replace("ё", "е").split()).strip(" .!?")

    @staticmethod
    def _strip_object(value: str) -> str:
        value = value.strip().strip('"').strip("'").strip("«»").strip()
        for prefix in (
            "файл ", "файла ", "папку ", "папка ", "каталог ", "каталога ",
            "директорию ", "директория ", "документ ", "документа ", "этот ", "эту ",
        ):
            if value.startswith(prefix):
                value = value[len(prefix):].strip()
        return value

    @staticmethod
    def _quoted(text: str) -> str:
        match = re.search(r'["«\']([^"»\']+)["»\']', text)
        return match.group(1).strip() if match else ""

    def _parse(self, goal: str) -> tuple[str, dict]:
        text = self._clean(goal)
        quoted = self._quoted(goal)

        if not text:
            return "list", {"target": "."}

        if any(token in text for token in ("занимает больше всего", "самые большие файлы", "топ файлов по размеру")):
            return "largest", {}

        if "найди" in text or "поиск" in text or "найти" in text or (
            "недавно" in text and "документ" in text
        ):
            if any(token in text for token in ("файл", "pdf", "документ", "папк", "каталог", "недавно")):
                return "search", self._search_params(text)

        if any(token in text for token in ("информация о", "информацию о", "сколько весит", "размер файла", "размер папки")):
            target = quoted or self._strip_object(text.split(" о ", 1)[-1] if " о " in text else text)
            if target:
                return "info", {"target": target}
            return "clarify", {"message": "Уточните файл или папку, информацию о которой нужно показать."}

        if text.startswith(("удали", "удалить", "сотри", "стереть")):
            target = quoted or self._strip_object(re.sub(r"^(удали|удалить|сотри|стереть)\s+", "", text))
            if not target or target in {"этот файл", "эту папку", "файл", "папку"}:
                return "clarify", {"message": "Уточните точный путь, который нужно удалить."}
            return "delete", {"target": target}

        copy_match = re.match(
            r"^(скопируй|скопировать|перемести|переместить|переименуй|переименовать)\s+(.+?)\s+(?:в|во|into|->|как)\s+(.+)$",
            text,
        )
        if copy_match:
            verb, source, destination = copy_match.groups()
            source = self._strip_object(source)
            destination = self._strip_object(destination)
            if not source or not destination or destination.startswith("для "):
                return "clarify", {"message": "Уточните исходный и целевой пути."}
            if verb.startswith(("скопируй", "скопировать")):
                return "copy", {"source": source, "destination": destination}
            if verb.startswith(("перемести", "переместить")):
                return "move", {"source": source, "destination": destination}
            return "rename", {"source": source, "new_name": destination}

        if text.startswith(("добавь", "допиши")):
            target, content = self._write_parts(text, "в файл")
            if not target:
                return "clarify", {"message": "Уточните файл, в который нужно добавить текст."}
            if not content:
                return "clarify", {"message": "Уточните текст, который нужно добавить."}
            return "append", {"target": target, "content": content}

        if text.startswith(("замени", "заменить")):
            target, content = self._write_parts(text, "в файле")
            if not target:
                return "clarify", {"message": "Уточните файл, в котором нужно заменить текст."}
            parts = re.split(r"\s+(?:на|->)\s+", content, maxsplit=1)
            if len(parts) != 2:
                return "clarify", {"message": "Укажите замену в формате: старый текст -> новый текст."}
            return "replace", {"target": target, "old": parts[0].strip(), "new": parts[1].strip()}

        if text.startswith(("создай", "создать", "сделай")):
            folder = re.match(
                r"^(?:создай|создать|сделай)\s+(?:папку|каталог|директорию|структуру папок)\s+(.+)$",
                text,
            )
            if folder:
                target = self._strip_object(folder.group(1))
                if not target or target.startswith("для "):
                    return "clarify", {"message": "Уточните имя папки, которую нужно создать."}
                return "create_dir", {"target": target}
            file_match = re.match(r"^(?:создай|создать)\s+файл\s+(.+)$", text)
            if file_match:
                target, content = self._write_parts(file_match.group(1), "")
                if not target:
                    return "clarify", {"message": "Уточните имя файла, который нужно создать."}
                return "create_file", {"target": target, "content": content or ""}

        if text.startswith(("запиши", "записать", "сохрани", "сохранить", "обнови", "обновить")):
            target, content = self._write_parts(text, "в файл")
            if not target:
                return "clarify", {"message": "Уточните файл, который нужно изменить."}
            if not content:
                return "clarify", {"message": "Уточните новый текст файла."}
            return "write", {"target": target, "content": content}

        if any(token in text for token in (
            "покажи файлы", "список файлов", "содержимое папки", "содержимое рабочей",
            "что находится", "что в папке", "что в каталоге", "сколько файлов",
            "покажи папку", "открой папку", "открой каталог", "открой директорию",
        )):
            return "list", {"target": self._list_target(text) or "."}

        if text.startswith(("прочитай", "прочитать", "read")) or "покажи содержимое" in text:
            target = quoted or self._strip_object(
                re.sub(r"^(прочитай|прочитать|read|покажи содержимое)\s+", "", text)
            )
            if not target:
                return "clarify", {"message": "Уточните файл, который нужно прочитать."}
            return "read", {"target": target}

        if text.startswith("открой"):
            target = quoted or self._strip_object(re.sub(r"^открой\s+", "", text))
            if target and ("." in target or "/" in target or "\\" in target):
                return "read", {"target": target}
            if target:
                return "list", {"target": target}

        return "clarify", {
            "message": "Уточните файловую операцию: показать, прочитать, создать, изменить, "
                       "скопировать, переместить, переименовать, найти или удалить."
        }

    def _list_target(self, text: str) -> str:
        if any(token in text for token in ("рабоч", "этой", "текущ")):
            return "."
        if not any(token in text for token in ("папк", "каталог", "директор")):
            return ""
        match = re.search(
            r"(?:в|из)\s+(?:папке|каталоге|директории)\s+(.+)$",
            text,
        )
        if not match:
            match = re.search(r"(?:папку|каталог|директорию)\s+(.+)$", text)
        if not match:
            return ""
        value = self._strip_object(match.group(1))
        return "" if value in {"этой", "текущей", "рабочей"} else value

    def _write_parts(self, text: str, marker: str) -> tuple[str, str]:
        if ":" in text:
            head, content = text.split(":", 1)
            content = content.strip()
        else:
            head, content = text, ""
        if marker and marker in head:
            head = head.split(marker, 1)[1]
        else:
            head = re.sub(r"^(запиши|записать|сохрани|сохранить|обнови|обновить|добавь|допиши|замени|заменить|создай|создать)\s+", "", head)
            head = re.sub(r"^(в|во)\s+", "", head)
        target = self._strip_object(head)
        return target, content

    @staticmethod
    def _search_params(text: str) -> dict:
        params: dict = {"pattern": "", "extension": ""}
        ext = re.search(r"\b(pdf|docx?|xlsx?|pptx?|txt|md|json|ya?ml|csv|png|jpe?g|gif|zip|rar|mp3|wav|mp4|py|js|html|css)\b", text)
        if ext:
            params["extension"] = ext.group(1)
        if "недавно" in text or "последн" in text:
            params["modified_after"] = time.time() - 7 * 24 * 3600
        size = re.search(r"(?:больше|свыше|от)\s+(\d+)\s*(гб|мб|кб|gb|mb|kb)", text)
        if size:
            value = int(size.group(1))
            unit = size.group(2).lower()
            multiplier = 1024 ** 3 if unit in {"гб", "gb"} else 1024 ** 2 if unit in {"мб", "mb"} else 1024
            params["min_size"] = value * multiplier
        match = re.search(r"найди\s+(?:файл|файлы|документ|документы)?\s*(.+)", text)
        if match:
            candidate = match.group(1).strip()
            candidate = re.sub(r"\b(все|файл|файлы|документ|документы)\b", " ", candidate)
            candidate = re.sub(r"\b(pdf|docx?|xlsx?|pptx?|txt|md|json|ya?ml|csv|png|jpe?g|gif|zip|rar|mp3|wav|mp4|py|js|html|css)\b", " ", candidate)
            candidate = re.sub(r"\b(больше|свыше|от|недавно|изменённые|измененные)\b.*$", " ", candidate)
            candidate = re.sub(r"\b(последний|последние|изменённый|измененный)\b", " ", candidate)
            candidate = " ".join(candidate.split()).strip()
            if len(candidate) < 2 or candidate in {"файл", "файлы", "документ", "документы", "ы"}:
                candidate = ""
            if candidate:
                params["pattern"] = candidate
        return params
