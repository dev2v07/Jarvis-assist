import asyncio
import uuid
import uvicorn
import os
import requests
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# -----------------------------
# CORE
# -----------------------------

from core.message_bus import MessageBus

# -----------------------------
# AGENTS
# -----------------------------

from agents.main_agent import MainAgent
from agents.planner_agent import Planner
from agents.executor_agent import ExecutorAgent
from agents.critic_agent import CriticAgent

from agents.file_agent import FileAgent
from agents.network_agent import NetworkAgent
from agents.web_agent import WebAgent
from agents.vision_agent import VisionAgent
try:
    from agents.voice_agent import VoiceAgent
except Exception as exc:
    # Голосовой стек не должен блокировать запуск текстового ядра.
    VoiceAgent = None
    print(f"Voice agent disabled: {exc}")
from agents.memory_agent import MemoryAgent
from agents.backup_agent import BackupAgent
from agents.performance_agent import PerformanceAgent
from agents.game_coach_agent import GameCoachAgent
from agents.psychologist_agent import PsychologistAgent
from agents.social_agent import SocialAgent

from agents.policy_manager import PolicyManager
from agents.selfcheck_agent import SelfCheckAgent

# -----------------------------
# SERVICES
# -----------------------------

from startup_check import check
from utils.logging_setup import configure_logging

# -----------------------------
# CONFIG
# -----------------------------

from config import API_PORT, LOG_DIR, STORAGE_PATHS, UPLOAD_DIR, WORKSPACE_DIR, update_runtime_config, read_runtime_config
from services.chat_store import ChatStore, normalize_session_mode
from services.runtime_service import runtime_registry
from services.voice_runtime import VoiceRuntime
from services.voice_session_manager import VoiceSessionManager
from voice_engine.tts import select_voice_model, voice_models_status
from services.app_server import AppServer
from services.device_capabilities import device_capabilities
from services.sysadmin_service import SYSADMIN
from services.file_operation_service import FILE_OPERATIONS
from services.filesystem_service import FileSystemService
from services.application_service import ApplicationService
from services.local_response_service import LocalResponseService
from services.offline_knowledge_service import OfflineKnowledgeService
from services.knowledge_index_service import KnowledgeIndexService
from services.knowledge_search_service import KnowledgeSearchService
from services.programming_mentor_service import ProgrammingMentorService
from services.coding_sandbox_service import CodingSandboxService
from services.music_intelligence_service import MusicIntelligenceService
from services.music_production_service import MusicProductionService
from services.voice_production_service import VoiceProductionService
from services.guitar_encyclopedia_service import GuitarEncyclopediaService
from services.psychology_service import PsychologyService
from services.literature_service import LiteratureService
from services.daw_control_service import DawControlService
from services.mixing_service import MixingService
from services.llm_service import LocalLLMService
from services.self_learning_service import SelfLearningService
from utils.tooling import backup_data

# -----------------------------
# APP
# -----------------------------

app = FastAPI(title="Jarvis Backend")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1",
        "http://127.0.0.1:8000",
        f"http://127.0.0.1:{API_PORT}",
        "http://localhost",
        "http://localhost:8000",
        f"http://localhost:{API_PORT}",
        # The PySide6 QWebEngine chat is loaded from a local file and sends
        # this explicit origin on its fetch requests. Keep it scoped to the
        # local desktop UI; do not replace the allow-list with a wildcard.
        "file://",
    ],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    allow_credentials=False,
)

from api.routers.settings import router as settings_router
from api.routers.system import router as system_router

app.include_router(settings_router)
app.include_router(system_router)

from api.routers.edition import require_feature, router as edition_router

app.include_router(edition_router)

from api.routers.voice import create_voice_router
from api.routers.chat_sessions import create_chat_sessions_router
from api.routers.devices import create_devices_router
from api.routers.runtime import create_runtime_router
from api.routers.chat_messages import create_chat_messages_router
from api.routers.app_server import create_app_server_router
from api.routers.knowledge import create_knowledge_router
from api.routers.hardware import create_hardware_router
from api.routers.chat import ChatRequest, create_chat_router

print("Startup check:", check())

# -----------------------------
# MESSAGE BUS
# -----------------------------

bus = MessageBus()
chat_store = ChatStore()
# The binding is persisted by chat ID.  The title lookup is only a one-time
# migration for the existing user-created chat; renaming it later does not
# remove the mode or leak it into ordinary sessions.
for _learning_title in ("Самообучение Jarvis", "Самообучение"):
    if chat_store.bind_session_mode_by_title(_learning_title, "SELF_LEARNING"):
        break
# A fresh install has no self-learning chat yet: create the pinned one.
chat_store.ensure_mode_session("SELF_LEARNING", "Самообучение Jarvis", "self_learning")
app_server = AppServer(chat_store, runtime_registry)
voice_sessions = VoiceSessionManager()
filesystem_service = FileSystemService(
    Path(__file__).resolve().parent,
    workspace_dir=WORKSPACE_DIR,
    db_path=STORAGE_PATHS.filesystem_index,
)
application_service = ApplicationService(Path(__file__).resolve().parent)
local_response_service = LocalResponseService(Path(__file__).resolve().parent)
offline_knowledge_service = OfflineKnowledgeService(Path(__file__).resolve().parent)
knowledge_index_service = KnowledgeIndexService(Path(__file__).resolve().parent)
knowledge_search_service = KnowledgeSearchService(Path(__file__).resolve().parent, local_response_service)
# Lite: the Knowledge Library (music, DAW, guitars, psychology, literature,
# programming) is a PRO feature; conversational instant answers stay.
from services.edition_service import gate_knowledge_service

gate_knowledge_service(knowledge_search_service)
voice_runtime = VoiceRuntime(
    Path(__file__).resolve().parent,
    chat_store,
    voice_sessions,
    knowledge_search_service=knowledge_search_service,
)
try:
    # Dialogue branches can lead to library cards (Voice 2.0 stage 5).
    from services.dialogue_library import DIALOGUE

    DIALOGUE.knowledge = knowledge_search_service
except Exception:  # noqa: BLE001 - optional
    pass
try:
    # A fired reminder is said aloud ("Сэр, напоминаю: …"), not only shown
    # as a tray notification (Voice 2.0).  The scheduler itself is started
    # by the integrations router.
    from services.reminder_service import REMINDERS

    REMINDERS.add_notifier(lambda reminder: voice_runtime.announce(f"Сэр, напоминаю: {reminder.text}"))
except Exception as reminder_error:  # noqa: BLE001 - reminders must not block startup
    import logging as _logging

    _logging.getLogger("jarvis").warning("reminder_voice_notifier_unavailable error=%s", type(reminder_error).__name__)
programming_mentor_service = ProgrammingMentorService(Path(__file__).resolve().parent)
coding_sandbox_service = CodingSandboxService(Path(__file__).resolve().parent)
music_intelligence_service = MusicIntelligenceService(Path(__file__).resolve().parent)
music_production_service = MusicProductionService(Path(__file__).resolve().parent)
voice_production_service = VoiceProductionService(Path(__file__).resolve().parent)
guitar_encyclopedia_service = GuitarEncyclopediaService(Path(__file__).resolve().parent)
psychology_service = PsychologyService(Path(__file__).resolve().parent)
literature_service = LiteratureService(Path(__file__).resolve().parent)
daw_control_service = DawControlService(Path(__file__).resolve().parent)
mixing_service = MixingService()
self_learning_service = SelfLearningService(Path(__file__).resolve().parent.parent)
active_chat_tasks: dict[str, asyncio.Task] = {}

app.include_router(
    create_chat_sessions_router(
        chat_store=chat_store,
        normalize_session_mode=normalize_session_mode,
    )
)
app.include_router(create_chat_messages_router(chat_store=chat_store))
app.include_router(
    create_app_server_router(app_server=app_server, runtime_registry=runtime_registry)
)
app.include_router(
    create_knowledge_router(
        knowledge_index_service=knowledge_index_service,
        knowledge_search_service=knowledge_search_service,
        music_intelligence_service=music_intelligence_service,
        music_production_service=music_production_service,
        guitar_encyclopedia_service=guitar_encyclopedia_service,
        psychology_service=psychology_service,
        literature_service=literature_service,
        daw_control_service=daw_control_service,
        mixing_service=mixing_service,
        programming_mentor_service=programming_mentor_service,
        coding_sandbox_service=coding_sandbox_service,
        voice_production_service=voice_production_service,
    ),
    dependencies=[Depends(require_feature("knowledge_library"))],
)
app.include_router(
    create_runtime_router(
        filesystem_service=filesystem_service,
        application_service=application_service,
        active_chat_tasks=active_chat_tasks,
        runtime_registry=runtime_registry,
    )
)
app.include_router(create_hardware_router(voice_runtime=voice_runtime))
from api.routers.integrations import create_integrations_router

app.include_router(create_integrations_router())
app.include_router(
    create_voice_router(
        chat_store=chat_store,
        voice_sessions=voice_sessions,
        voice_runtime=voice_runtime,
        voice_models_status=voice_models_status,
        select_voice_model=select_voice_model,
        local_response_service=local_response_service,
        offline_knowledge_service=offline_knowledge_service,
    )
)

# -----------------------------
# AGENTS
# -----------------------------

main_agent = MainAgent(bus, app)

planner = Planner(bus)
executor = ExecutorAgent(bus)
critic = CriticAgent(bus)

file_agent = FileAgent(bus)
network_agent = NetworkAgent(bus)
web_agent = WebAgent(bus)
vision_agent = VisionAgent(bus)
voice_agent = VoiceAgent(bus) if VoiceAgent else None
memory_agent = MemoryAgent(bus)
backup_agent = BackupAgent(bus)

app.include_router(
    create_devices_router(
        backup_agent=backup_agent,
        backup_data=backup_data,
        device_capabilities=device_capabilities,
        upload_dir=UPLOAD_DIR,
    )
)
performance_agent = PerformanceAgent(bus)
game_agent = GameCoachAgent(bus)
psychologist_agent = PsychologistAgent(bus, chat_store=chat_store, psychology_service=psychology_service)
social_agent = SocialAgent(bus)

policy_manager = PolicyManager(bus, app)
selfcheck_agent = SelfCheckAgent(bus)

agents = [
    main_agent,
    planner,
    executor,
    critic,
    file_agent,
    network_agent,
    web_agent,
    vision_agent,
    *([voice_agent] if voice_agent else []),
    memory_agent,
    backup_agent,
    performance_agent,
    game_agent,
    psychologist_agent,
    social_agent,
    policy_manager,
    selfcheck_agent,
]

# -----------------------------
# START AGENTS
# -----------------------------


async def start_agents():

    for agent in agents:
        # Agent.start() переводит агент в состояние _running=True.
        # Прямой вызов run() оставлял цикл завершённым сразу после старта.
        agent.start()


@app.on_event("startup")
async def startup_event():

    configure_logging(LOG_DIR)

    # Keep the selected local model warm so the first free-form question does
    # not pay the cold-start cost. The warmup is one bounded request and does
    # not write to ChatStore or trigger the voice runtime.
    if os.getenv("JARVIS_OLLAMA_WARMUP", "true").strip().lower() not in {"0", "false", "no", "off"}:
        # Background: the window opens while the model is loading (it used to
        # hold /health, and so the desktop window, for the whole model load).
        async def _warmup():
            try:
                warmup = await LocalLLMService().warmup_ollama()
                print("Ollama warmup:", warmup.get("status"), warmup.get("model", ""), warmup.get("error_type", ""))
            except Exception as exc:  # noqa: BLE001 - warm-up is best effort
                print("Ollama warmup failed:", type(exc).__name__)

        app.state.ollama_warmup_task = asyncio.create_task(_warmup())

    await start_agents()

    print("Jarvis agents started")


@app.on_event("shutdown")
async def shutdown_event():
    """Release voice and agent tasks before the backend process exits."""

    voice_runtime.stop()
    for agent in reversed(agents):
        try:
            await agent.stop()
        except Exception as exc:
            print(f"Shutdown warning for {agent.name}: {exc}")
    print("Jarvis agents stopped")


# -----------------------------
# REQUEST MODEL
# -----------------------------


chat_router, chat_handler = create_chat_router(
    chat_store=chat_store,
    runtime_registry=runtime_registry,
    active_chat_tasks=active_chat_tasks,
    bus=bus,
    main_agent=main_agent,
    self_learning_service=self_learning_service,
    FILE_OPERATIONS=FILE_OPERATIONS,
    SYSADMIN=SYSADMIN,
    SelfLearningService=SelfLearningService,
)
app.include_router(chat_router)


async def app_server_turn_runner(
    thread_id: str,
    turn_id: str,
    text: str,
    attachments: list[dict],
) -> dict:
    return await chat_handler(
        ChatRequest(
            message=text,
            attachments=attachments,
            chat_id=thread_id,
            turn_id=turn_id,
        )
    )


app_server.set_turn_runner(app_server_turn_runner)


# -----------------------------
# HEALTH
# -----------------------------


# -----------------------------
# RUN SERVER
# -----------------------------


if __name__ == "__main__":

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=API_PORT,
        reload=False,
    )
