from core.agent_base import Agent
import uuid
import re


class Planner(Agent):

    def __init__(self, bus):
        super().__init__("planner", bus)

    async def handle_message(self, msg):

        if msg["type"] != "create_plan":
            return

        goal = msg["payload"]["goal"]
        msg_id = msg["payload"].get("id") or msg["payload"].get("original_msg_id")
        mode = str(msg["payload"].get("mode") or "social").strip().lower()

        self.publish_runtime_event("item.started", msg, {"item_type": "planner", "goal": goal})

        steps = self._formalize_plan(goal, self.create_plan(goal, mode))

        self.publish_runtime_event(
            "plan.created",
            msg,
            {"goal": goal, "steps": steps, "step_count": len(steps)},
        )

        self.publish_runtime_event(
            "item.completed",
            msg,
            {"item_type": "planner", "step_count": len(steps)},
        )

        await self.bus.send(
            "executor",
            {
                "id": str(uuid.uuid4()),
                "from": self.name,
                "to": "executor",
                "type": "execute_plan",
                "payload": {
                    "original_msg_id": msg_id,
                    "goal": goal,
                    "mode": mode,
                    "steps": steps,
                    "chat_id": msg["payload"].get("chat_id"),
                    "turn_id": msg["payload"].get("turn_id"),
                    "history": msg["payload"].get("history", []),
                    "custom_instructions": msg["payload"].get("custom_instructions", ""),
                    "preferred_address": msg["payload"].get("preferred_address", ""),
                    "chat_system_prompt": msg["payload"].get("chat_system_prompt", ""),
                },
            },
        )

    @staticmethod
    def _formalize_plan(goal, steps):
        """Add stable step IDs and cheap verification metadata.

        This is deliberately deterministic and local: it adds no LLM call to
        the fast path and gives the UI a useful, inspectable execution plan.
        """

        formal = []
        for index, raw_step in enumerate(steps or [], start=1):
            step = dict(raw_step)
            step.setdefault("id", f"step-{index}")
            step.setdefault("title", str(goal))
            step.setdefault("expected", "non_empty_result")
            step.setdefault("verification", {"strategy": "non_empty_result", "required": True})
            formal.append(step)
        return formal

    # ---------------------------------------------------
    # основной планировщик
    # ---------------------------------------------------

    def create_plan(self, goal, mode="social"):

        # PSYCHOLOGIST mode: explicit on/off phrases switch the chat's mode;
        # while it is on, every turn goes to the psychologist agent.
        from services.psychologist_mode import parse_switch

        mode_name = str(mode or "").lower()
        switch = parse_switch(goal)
        if (switch == "on" and mode_name != "game") or (switch == "off" and mode_name == "psychologist"):
            return [{
                "title": str(goal or ""),
                "route": "psychologist",
                "action": f"psych_{switch}",
            }]
        if mode_name == "psychologist":
            return [{
                "title": str(goal or ""),
                "route": "psychologist",
                "action": "session",
            }]

        if mode_name == "game":
            # GAME sessions are routed straight to the existing game coach;
            # the normal planner heuristics would otherwise steal game
            # questions into the social route.
            return [{
                "title": str(goal or ""),
                "route": "game",
                "action": "game_coach",
            }]

        g = goal.lower()
        steps = []

        # Desktop app/window/browser commands (свернуть, развернуть,
        # полноэкранный режим, написать в приложение, скриншот...) use one
        # strict parser shared with Voice Mode.  It only matches full command
        # phrases, so ordinary conversation never reaches it.
        from services.app_command_service import APP_COMMANDS
        from services.figma_mcp_service import FigmaService
        from services.plugin_service import PLUGINS

        def sysadmin(action, params=None):
            return [{
                "title": goal, "route": "system", "action": "sysadmin",
                "sysadmin_action": action, "sysadmin_params": params or {},
            }]

        # User plugins (plugins/*.py) and Figma over MCP come first: both
        # match only their own explicit phrases.
        from services.clock_answers import answer as clock_answer

        if clock_answer(goal):
            return sysadmin("clock", {"text": goal})
        # Reminders, notes, calendar, game mode and routes, including the
        # answer to their follow-up question ("Когда напомнить, сэр?").
        from services.command_bridge import COMMANDS

        if COMMANDS.claims(goal, chat_id="text", channel="text"):
            return sysadmin("command_service", {"text": goal, "chat_id": "text"})
        if PLUGINS.match(goal) is not None:
            return sysadmin("plugin", {"text": goal})
        if FigmaService.parse(goal) is not None:
            return sysadmin("figma", {"text": goal})

        app_command = APP_COMMANDS.parse(goal)
        if app_command is not None:
            return [{
                "title": goal,
                "route": "system",
                "action": "sysadmin",
                "sysadmin_action": "app_command",
                "sysadmin_params": {
                    "action": app_command.action,
                    "target": app_command.target,
                    "text": app_command.text,
                },
            }]

        # FILE 1.0 owns workspace file/folder requests.  Known Windows shell
        # folders stay with SYSADMIN's existing "open folder" path.
        if self._is_file_request(g) and not self._is_system_folder_request(g):
            return [{
                "title": goal,
                "route": "files",
                "action": "file_operation",
            }]

        sysadmin_step = self._sysadmin_step(g, goal)
        if sysadmin_step:
            return [sysadmin_step]

        # Opening media or a browser is an action only when the user actually
        # asks Jarvis to perform it.  Topic words on their own are not tool
        # commands: e.g. "составь контент-план по теме музыка" must go to the
        # selected AI model instead of opening Yandex Music.
        action_request = bool(
            re.match(
                r"^\s*(?:джарвис[,.]?\s*)?(?:пожалуйста\s+)?"
                r"(?:открой|открывай|запусти|запускай|включи|включай|поставь|врубай)\b",
                g,
            )
        )

        # ------------------------------------------------
        # youtube
        # ------------------------------------------------

        if action_request and any(word in g for word in ["youtube", "ютуб"]):

            steps.append(
                {
                    "title": "Open YouTube",
                    "route": "web",
                    "action": "open_url",
                    "target": "https://youtube.com",
                }
            )

            return steps

        # ------------------------------------------------
        # браузер
        # ------------------------------------------------

        if action_request and any(word in g for word in ["браузер", "browser", "интернет"]):

            steps.append(
                {
                    "title": "Open Browser",
                    "route": "web",
                    "action": "open_url",
                    "target": "https://google.com",
                }
            )

            return steps

        # ------------------------------------------------
        # музыка
        # ------------------------------------------------

        if action_request and any(word in g for word in ["музыку", "музыка", "music"]):

            steps.append(
                {
                    "title": "Open Yandex Music",
                    "route": "web",
                    "action": "open_url",
                    "target": "https://music.yandex.ru",
                }
            )

            return steps

        # ------------------------------------------------
        # скриншот
        # ------------------------------------------------

        if any(word in g for word in ["скрин", "screenshot", "экран"]):

            steps.append(
                {
                    "title": "Take Screenshot",
                    "route": "vision",
                    "action": "screenshot",
                }
            )

            return steps

        # ------------------------------------------------
        # работа с файлами
        # ------------------------------------------------

        if self._is_file_request(g):

            steps.append(
                {
                    "title": goal,
                    "route": "files",
                    "action": "file_operation",
                }
            )

            return steps

        # ------------------------------------------------
        # проверить сайт
        # ------------------------------------------------

        url = self._extract_url(g)

        if url:

            steps.append(
                {
                    "title": f"Check website {url}",
                    "route": "network",
                    "action": "fetch",
                    "target": url,
                }
            )

            return steps

        # ------------------------------------------------
        # системная информация
        # ------------------------------------------------

        if any(word in g for word in ["cpu", "ram", "память", "нагрузку"]):

            steps.append(
                {
                    "title": "Check system performance",
                    "route": "system",
                    "action": "monitor",
                }
            )

            return steps

        # ------------------------------------------------
        # fallback → social agent
        # ------------------------------------------------

        steps.append(
            {
                "title": goal,
                "route": "social",
                "action": "ai_response",
            }
        )

        return steps

    def _sysadmin_step(self, g: str, goal: str):
        """Recognise conservative SYSADMIN intents without free-form commands."""

        def step(action: str, params: dict | None = None):
            return {
                "title": goal,
                "route": "system",
                "action": "sysadmin",
                "sysadmin_action": action,
                "sysadmin_params": params or {},
            }

        if re.search(r"(перезагруз|перезапусти|ребут)", g) and re.search(r"(компьютер|пк|windows|виндовс)", g):
            return step("reboot")
        if re.search(r"выключи\s+(компьютер|пк|windows|виндовс)", g):
            return step("shutdown")
        if re.search(r"(выключи|отключи|убери)\s+звук", g):
            return step("mute")
        if re.search(r"(включи|верни)\s+звук", g):
            return step("unmute")
        volume_match = re.search(r"громкость\s*(\d{1,3})|(\d{1,3})\s*%\s*громкост", g)
        if volume_match:
            value = volume_match.group(1) or volume_match.group(2)
            return step("volume", {"percent": int(value)})
        if "диспетчер задач" in g:
            return step("open_task_manager")
        if "диспетчер устройств" in g:
            return step("open_device_manager")
        if "управление дисками" in g:
            return step("open_disk_management")
        if re.search(r"(настройки|параметры)\s+windows|открой\s+настройки", g):
            return step("open_settings")
        if re.search(r"свободн\w*\s+мест|сколько\s+мест|место\s+на\s+диск|занято\s+на\s+диск", g):
            match = re.search(r"диск[а-я]*\s*([a-zA-Z])", g)
            return step("disks", {"drive": match.group(1) if match else ""})
        if re.search(r"оператив|озу|\bram\b", g) and re.search(r"сколько|занят|использ|свободн|загруж|что\s+происходит|покажи", g):
            return step("memory")
        if re.search(r"процессор|\bcpu\b", g) and re.search(r"загруж|нагруз|сколько", g):
            return step("cpu")
        if re.search(r"характеристик|что за компьютер|какой у меня компьютер|оборудован", g):
            return step("hardware")
        if re.search(r"что\s+.*нагружает|кто\s+.*нагружает|самый\s+.*нагруз|топ\s+процесс", g):
            return step("top")
        if re.search(r"как\s+себя\s+чувствует\s+компьютер|состояние\s+компьютера|как\s+дела\s+у\s+компьютера", g):
            return step("status")
        folder_prefixes = ("открой папку", "открой каталог", "перейди в папку", "покажи папку")
        if g.startswith(folder_prefixes):
            target = g
            for prefix in folder_prefixes:
                if target.startswith(prefix):
                    target = target[len(prefix):].strip(" ,.!?")
                    break
            return step("open_folder", {"target": target})
        match = re.search(r"открой\s+(?:локальный\s+)?диск\s*([a-zA-Z])", g)
        if match:
            return step("open_folder", {"target": f"{match.group(1).upper()}:\\"})
        match = re.search(r"^закрой\s+(.+)", g)
        if match:
            target = match.group(1).strip(" ,.!?")
            if target.startswith("приложение "):
                target = target[len("приложение "):].strip()
            if target and target not in {"окно", "браузер", "вкладку"}:
                return step("close_app", {"target": target})

        launch_match = re.match(
            r"^\s*(?:джарвис[,.]?\s*)?(?:пожалуйста\s+)?(?:открой|запусти|включи)\s+(.+)",
            g,
        )
        if launch_match:
            target = launch_match.group(1).strip(" ,.!?")
            blocked = ("youtube", "ютуб", "браузер", "browser", "музык", "файл", "документ", "сайт", "ссылк", "url", "http")
            if target and not any(token in target for token in blocked):
                return step("launch_app", {"target": target})
        return None

    def _is_system_folder_request(self, g: str) -> bool:
        if not g.startswith(("открой папку", "открой каталог")):
            return False
        return any(token in g for token in (
            "загрузк", "документ", "рабочий стол", "музык", "видео",
            "изображен", "картинк", "компьютер", "this pc",
        ))

    def _is_file_request(self, g: str) -> bool:
        verbs = r"(покажи|показать|открой|открыть|прочитай|прочитать|создай|создать|запиши|записать|сохрани|сохранить|добавь|допиши|замени|заменить|обнови|обновить|скопируй|скопировать|перемести|переместить|переименуй|переименовать|удали|удалить|найди|найти|сколько|информац|размер)"
        objects = r"(файл|file|папк|каталог|директор|документ|readme|что занимает|место на диске)"
        if re.search(verbs, g) and re.search(objects, g):
            return True
        if re.search(r"\.(md|txt|json|ya?ml|toml|ini|csv|pdf|docx?|xlsx?|pptx?|png|jpe?g|gif|zip|py|js|html|css)\b", g):
            return True
        if re.search(r"(найди|найти|поиск).*(pdf|docx?|xlsx?|pptx?|txt|md|json|csv|png|jpe?g|zip)", g):
            return True
        if re.search(r"(скопируй|перемести|переименуй|удали)\s+[a-zа-я0-9_.-]{2,}", g):
            return True
        return False

    # ---------------------------------------------------
    # извлечение url
    # ---------------------------------------------------

    def _extract_url(self, text):

        match = re.search(r"(https?://\S+)", text)

        if match:
            return match.group(1).rstrip(",.;:!?)]}")

        # Bare domains are accepted only when they look like domains.  A
        # filename such as ``air_kiss.gif`` is semantic chat media, not a URL;
        # treating every dotted token as a network target was the reason Mail.Ru
        # emotes were sent to NetworkAgent in Jarvis instead of remaining
        # attachments.  This mirrors Crazy Tad's separation of media metadata
        # from tool routing.
        bare_domain = re.search(
            r"(?<![\w-])(?:www\.)?[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:com|ru|org|net|io|dev|ai|app|me|tv|info|biz)(?:/[^\s]*)?",
            text,
            re.IGNORECASE,
        )
        if bare_domain:
            return bare_domain.group(0).rstrip(",.;:!?)]}")

        return None
