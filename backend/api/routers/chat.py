"""Core chat endpoint."""

from __future__ import annotations

import asyncio
import os
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from core.agent_base import ChatTurnFailed


def chat_turn_timeout_seconds() -> float:
    """Server-side budget for one agent turn (A24-005).

    It must stay below the desktop client's read timeout so that the client
    always receives a definite answer or error instead of its own timeout
    while the backend later stores a reply.
    """
    try:
        value = float(os.getenv("JARVIS_CHAT_TURN_TIMEOUT", "240"))
    except ValueError:
        value = 240.0
    return max(5.0, value)


class ChatRequest(BaseModel):
    message: str
    attachments: list[dict] = Field(default_factory=list)
    chat_id: str = "default"
    reply_to: str | None = None
    turn_id: str | None = None
    custom_instructions: str = ""
    preferred_address: str = ""
    chat_system_prompt: str = ""


def create_chat_router(
    *,
    chat_store,
    runtime_registry,
    active_chat_tasks,
    bus,
    main_agent,
    self_learning_service,
    FILE_OPERATIONS,
    SYSADMIN,
    SelfLearningService,
):
    router = APIRouter()

    @router.post("/chat")
    async def chat(req: ChatRequest):

        msg_id = str(uuid.uuid4())
        turn_id = str(req.turn_id or uuid.uuid4())
        current_task = asyncio.current_task()
        if current_task is not None:
            active_chat_tasks[turn_id] = current_task
        existing_thread = chat_store.get_session(req.chat_id) is not None
        runtime_registry.publish_event(
            event_type="thread.resumed" if existing_thread else "thread.started",
            source="chat",
            request_id=msg_id,
            payload={"chat_id": req.chat_id, "turn_id": turn_id},
        )
        runtime_registry.publish_event(
            event_type="turn.started",
            source="chat",
            request_id=msg_id,
            payload={"chat_id": req.chat_id, "turn_id": turn_id},
        )

        first_title = str(req.message or "").strip().replace("\n", " ")[:60]
        chat_store.touch_session(req.chat_id, title=first_title or "Вложение")
        user_message = chat_store.add_message(
            chat_id=req.chat_id,
            role="user",
            content=req.message,
            attachments=req.attachments[:12],
            reply_to=req.reply_to,
            message_id=msg_id,
            source="chat",
        )
        # Copying user-selected files can block on slow disks, network mounts or
        # large media. Keep that work out of FastAPI's event loop.
        cached_attachments = await asyncio.to_thread(
            chat_store.register_attachments,
            req.attachments[:12],
            message_id=msg_id,
        )
        chat_store.replace_message_attachments(msg_id, cached_attachments)
        user_message = chat_store.get_message(msg_id) or user_message

        # Keep a small, ordered context window for conversational replies.  The
        # current message is stored separately below, so only earlier turns are
        # sent to the agents.
        # Text and voice share one conversation.  `source` remains provenance
        # metadata, but must never hide the other input mode from the model.
        try:
            # Voice 2.0 stage 2: older turns are summarized in the background
            # by the local model; the social agent adds that summary and the
            # user's facts to any provider's system prompt.
            from services.conversation_context import CONTEXT

            CONTEXT.schedule_summary(req.chat_id, chat_store)
        except Exception:  # noqa: BLE001 - memory must never block a chat turn
            pass
        # A psychologist session needs a longer memory of the conversation.
        history_limit = 40 if chat_store.get_session_mode(req.chat_id) == "PSYCHOLOGIST" else 12
        context_messages = chat_store.list_messages(req.chat_id, limit=history_limit, latest=True)
        context_messages = [
            {"role": item.get("role", "user"), "content": item.get("content", "")}
            for item in context_messages
            if item.get("id") != msg_id and item.get("content")
        ]

        # SYSADMIN confirmations are scoped to one chat and one proposed action.
        # A non-confirmation message cancels the proposal instead of leaving it
        # available for an unrelated later "да".
        if SYSADMIN.pending_for(req.chat_id) is not None:
            sysadmin_result = SYSADMIN.resolve(req.chat_id, req.message)
            if sysadmin_result is None:
                SYSADMIN.cancel(req.chat_id, remember=True)
        else:
            sysadmin_result = SYSADMIN.consume_cancelled_confirmation(req.chat_id, req.message)
        if sysadmin_result is not None:
            assistant_message = chat_store.add_message(
                chat_id=req.chat_id,
                role="assistant",
                content=sysadmin_result,
                source="chat",
            )
            runtime_registry.publish_event(
                event_type="item.completed",
                source="chat",
                request_id=msg_id,
                payload={
                    "chat_id": req.chat_id,
                    "turn_id": turn_id,
                    "item_type": "sysadmin_result",
                    "message_id": assistant_message.get("id"),
                    "content": sysadmin_result,
                },
            )
            runtime_registry.publish_event(
                event_type="turn.completed",
                source="chat",
                request_id=msg_id,
                payload={"chat_id": req.chat_id, "turn_id": turn_id},
            )
            active_chat_tasks.pop(turn_id, None)
            return {
                "response": sysadmin_result,
                "turn_id": turn_id,
                "message_id": assistant_message.get("id"),
                "user_message_id": user_message.get("id"),
                "attachments": user_message.get("attachments", []),
                "mode": "SYSADMIN",
            }

        # FILE confirmations use the same per-chat TTL/binding model.  They are
        # checked separately because PolicyManager has no UI permission channel.
        if FILE_OPERATIONS.pending_for(req.chat_id) is not None:
            file_result = FILE_OPERATIONS.resolve(req.chat_id, req.message)
            if file_result is None:
                FILE_OPERATIONS.cancel(req.chat_id, remember=True)
        else:
            file_result = FILE_OPERATIONS.consume_cancelled_confirmation(req.chat_id, req.message)
        if file_result is not None:
            assistant_message = chat_store.add_message(
                chat_id=req.chat_id,
                role="assistant",
                content=file_result,
                source="chat",
            )
            runtime_registry.publish_event(
                event_type="item.completed",
                source="chat",
                request_id=msg_id,
                payload={
                    "chat_id": req.chat_id,
                    "turn_id": turn_id,
                    "item_type": "file_result",
                    "message_id": assistant_message.get("id"),
                    "content": file_result,
                },
            )
            runtime_registry.publish_event(
                event_type="turn.completed",
                source="chat",
                request_id=msg_id,
                payload={"chat_id": req.chat_id, "turn_id": turn_id},
            )
            active_chat_tasks.pop(turn_id, None)
            return {
                "response": file_result,
                "turn_id": turn_id,
                "message_id": assistant_message.get("id"),
                "user_message_id": user_message.get("id"),
                "attachments": user_message.get("attachments", []),
                "mode": "FILE",
            }

        if chat_store.get_session_mode(req.chat_id) == SelfLearningService.mode:
            try:
                learning_result = await self_learning_service.process(req.message, cached_attachments)
                result = self_learning_service.format_report(learning_result)
            except Exception as exc:
                result = (
                    "SELF-LEARNING: обучение не завершено. Материал не подтверждён и не сохранён. "
                    f"Причина: {type(exc).__name__}."
                )
            assistant_message = chat_store.add_message(
                chat_id=req.chat_id,
                role="assistant",
                content=result,
                source="chat",
            )
            runtime_registry.publish_event(
                event_type="item.completed",
                source="chat",
                request_id=msg_id,
                payload={
                    "chat_id": req.chat_id,
                    "turn_id": turn_id,
                    "item_type": "self_learning_result",
                    "message_id": assistant_message.get("id"),
                    "content": result,
                },
            )
            runtime_registry.publish_event(
                event_type="turn.completed",
                source="chat",
                request_id=msg_id,
                payload={"chat_id": req.chat_id, "turn_id": turn_id},
            )
            active_chat_tasks.pop(turn_id, None)
            return {
                "response": result,
                "turn_id": turn_id,
                "message_id": assistant_message.get("id"),
                "user_message_id": user_message.get("id"),
                "attachments": user_message.get("attachments", []),
                "mode": SelfLearningService.mode,
            }

        loop = asyncio.get_event_loop()

        future = loop.create_future()

        main_agent.pending[msg_id] = future

        original_goal = req.message.strip()
        goal = original_goal
        safe_attachments = []
        semantic_attachments = []
        for attachment in cached_attachments:
            if not isinstance(attachment, dict):
                continue
            name = str(attachment.get("name") or "Вложение").strip()[:180]
            kind = str(attachment.get("kind") or "file").strip()[:40]
            if kind in {"mult", "sticker"} or attachment.get("emote"):
                # Semantic picker items are already part of the message payload;
                # never let the planner interpret a filename as a URL/tool input.
                semantic_attachments.append(name)
            else:
                safe_attachments.append(f"{name} ({kind})")
        if safe_attachments:
            goal += "\n\nПрикреплённые материалы: " + ", ".join(safe_attachments)
        if semantic_attachments:
            goal += (
                "\n\nСемантические мульты/стикеры: "
                + ", ".join(semantic_attachments)
                + ". Это локальные визуальные вложения, а не URL и не имена хостов. "
                  "Не выполняй по ним сетевые запросы, загрузку или открытие инструментом; "
                  "считай их уже прикреплёнными материалами пользователя."
            )

        # Uploading a document/media item is a chat event, not a file-agent
        # command.  Previously an empty message (or "Отправляю файл") plus an
        # attachment was routed to FileAgent, whose only safe fallback is
        # "не понял действие".  Preserve explicit read/write/delete requests,
        # but acknowledge a plain upload through the conversational path.
        operation_words = (
            "прочитай", "открой", "покажи содержимое", "сохрани", "запиши",
            "создай", "удали", "удалить", "перемести", "скопируй",
        )
        upload_words = ("отправ", "прикреп", "загруз", "вложени")
        if safe_attachments and (
            not original_goal or any(word in original_goal.lower() for word in upload_words)
        ) and not any(word in original_goal.lower() for word in operation_words):
            goal = (
                "Пользователь передал вложение. "
                "Подтверди получение в одном коротком живом ответе; "
                "не запускай операции с диском без отдельной команды."
            )

        # The text chat is intentionally limited to commands and the selected AI
        # model. Knowledge 3.0 remains available to Voice Mode, but its indexed
        # cards must not hijack ordinary requests such as content planning.

        await bus.send(
            "planner",
            {
                "type": "create_plan",
                "payload": {
                    "goal": goal,
                    "id": msg_id,
                    "chat_id": req.chat_id,
                    "turn_id": turn_id,
                    "history": context_messages,
                    "custom_instructions": req.custom_instructions.strip(),
                    "preferred_address": req.preferred_address.strip(),
                    "chat_system_prompt": req.chat_system_prompt.strip(),
                    "mode": str(chat_store.get_session_mode(req.chat_id) or "").lower(),
                },
            },
        )

        try:
            # shield: a timeout must not cancel the shared future object that
            # MainAgent may still resolve; the pending entry is dropped below.
            result = await asyncio.wait_for(
                asyncio.shield(future), timeout=chat_turn_timeout_seconds()
            )
        except asyncio.CancelledError:
            main_agent.pending.pop(msg_id, None)
            runtime_registry.mark_request_cancelled(msg_id)
            runtime_registry.publish_event(
                event_type="turn.aborted",
                source="chat",
                request_id=msg_id,
                payload={"chat_id": req.chat_id, "turn_id": turn_id},
            )
            current = asyncio.current_task()
            if (
                runtime_registry.is_request_cancelled(f"turn:{turn_id}")
                and current is not None
                and hasattr(current, "uncancel")
            ):
                # User pressed «Стоп»: a definite, clean answer.
                current.uncancel()
                return JSONResponse(
                    status_code=409,
                    content={"detail": "Запрос отменён", "cancelled": True, "turn_id": turn_id},
                )
            raise
        except asyncio.TimeoutError:
            main_agent.pending.pop(msg_id, None)
            runtime_registry.mark_request_cancelled(msg_id)
            runtime_registry.publish_event(
                event_type="turn.failed",
                source="chat",
                request_id=msg_id,
                payload={"chat_id": req.chat_id, "turn_id": turn_id, "error": "timeout"},
            )
            raise HTTPException(
                status_code=504,
                detail="Модель не ответила вовремя. Попробуйте ещё раз.",
            )
        except ChatTurnFailed as error:
            main_agent.pending.pop(msg_id, None)
            runtime_registry.publish_event(
                event_type="turn.failed",
                source="chat",
                request_id=msg_id,
                payload={"chat_id": req.chat_id, "turn_id": turn_id, "error": str(error)},
            )
            raise HTTPException(status_code=502, detail=str(error)[:400])
        finally:
            active_chat_tasks.pop(turn_id, None)

        assistant_message = chat_store.add_message(
            chat_id=req.chat_id,
            role="assistant",
            content=str(result),
            source="chat",
        )
        runtime_registry.publish_event(
            event_type="item.completed",
            source="chat",
            request_id=msg_id,
            payload={
                "chat_id": req.chat_id,
                "turn_id": turn_id,
                "item_type": "assistant_message",
                "message_id": assistant_message.get("id"),
                "content": str(result),
            },
        )
        runtime_registry.publish_event(
            event_type="turn.completed",
            source="chat",
            request_id=msg_id,
            payload={"chat_id": req.chat_id, "turn_id": turn_id},
        )

        return {
            "response": result,
            "turn_id": turn_id,
            "message_id": assistant_message.get("id"),
            "user_message_id": user_message.get("id"),
            "attachments": user_message.get("attachments", []),
        }

    return router, chat
