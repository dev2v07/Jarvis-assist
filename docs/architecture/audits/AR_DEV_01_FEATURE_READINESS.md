# AR-DEV-01 — Feature Readiness Audit

Дата: 2026-11-21  
Статус: **READINESS COMPLETE / IMPLEMENTATION NOT STARTED**  
Архитектурный checkpoint: `c79c214`  
Полная backup: `backups/JARVIS_ARCH_02_FULL_20261121_150728`  
Более раннее архитектурное описание: `docs/architecture/audits/JAR_ARCH_02_FINAL_REPORT.md`

## 1. Границы этапа

AR-DEV-01 открывает функциональное развитие на уже существующей модульной
архитектуре. Этот документ не объявляет ни одну новую функцию реализованной и не
разрешает менять публичные API, SQLite schemas, QSettings keys, runtime config или
пользовательские данные без отдельного согласования.

## 2. Актуальная карта

### 2.1 Точки входа и композиция

| Блок | Реализация | Создание/жизненный цикл | Интерфейс | Зависимости |
|---|---|---|---|---|
| Desktop launcher | `frontend/launch_jarvis.py` | запускает backend child, ждёт `/health`, импортирует `jarvis_ui.main` | CLI/process boundary | env, requests, PySide6, backend exe/source |
| Desktop composition | `frontend/jarvis_ui.py` (1 805 строк, один `JarvisUI`) | `JarvisUI.__init__` → `build_ui()` → mixins | QWidget + mixin methods | `app/*`, `features/*`, `pages/*`, account, tray |
| UI shell | `frontend/pages/shell.py` (563) | `build_main_ui(owner)` | owner-facing builder | QtWebEngine, chat bridge, composer, weather, settings |
| HTTP composition | `backend/main.py` (374) | module composition; 11 routers; startup/shutdown | FastAPI app | services, agents, routers, config |
| Account server | `backend/account_server/` | separate FastAPI entrypoint | HTTP/PostgreSQL boundary | not part of local runtime |

### 2.2 Frontend functional blocks

| Функциональный блок | Реализация | Кто владеет жизненным циклом | Подключение | Покрытие |
|---|---|---|---|---|
| Chat controller | `frontend/features/chat/controller.py` | `ChatControllerMixin` на `JarvisUI` | `JarvisChatBridge`, HTTP `/chat` | `test_chat_session_integrity`, `test_gui_thread_network`, backend chat tests |
| Chat sessions/history | `frontend/features/chat/sessions.py` | `ChatSessionsMixin` | bridge HTTP session endpoints | `test_chat_session_integrity`, `test_contract_snapshot` |
| Runtime streaming | `frontend/features/chat/runtime_delta.py` | `RuntimeDeltaWorker` per active UI | `/runtime/events` polling | `test_gui_thread_network`, live runtime events |
| Voice UI/dictation | `frontend/features/voice/*` | `VoiceMixin` + child widgets/workers | `/voice/*`, Vosk adapter | 19 frontend voice-related tests, backend voice tests |
| HUD/Assistant | `frontend/features/hud/*`, `frontend/jarvis_hud.py`, `pages/assistant/page.py` | `HudMixin` + `JarvisHUD` | HUD actions, `/runtime`, weather | `test_hud_label_calibration`, `test_ui_shell_contract`, `test_assistant_toggle_contract` |
| Weather | `frontend/features/weather/*` | `WeatherMixin` + floating widgets | `/weather`, settings | `test_weather_command`, UI contracts |
| Game/Desk | `frontend/features/game/*` | `GameMixin`, `GameCoachWindow` | GAME page/window | `test_game_mode_ui`, backend `test_game_mode` |
| Settings | `frontend/pages/settings/page.py` + 12 section modules | `build_main_ui`, `JarvisUI` settings methods | QSettings + `/settings/*` | `test_ui_shell_contract`, provider/UI regression tests |
| Tray/lifecycle | `frontend/tray_manager.py`, `features/window/*` | `TrayManager`, `WindowLifecycleMixin` | QSystemTrayIcon + QLocalServer | `test_tray` |
| Account UI | `frontend/account_ui.py`, `profile_dialog.py` | `JarvisUI` / `AccountCoordinator` | account local boundary | account/storage tests |

Все 81 frontend Python-модулей (без tests/cache) имеют статическую ссылку из
другого исходника; отдельного «мёртвого» frontend-модуля в проверке не найдено.

### 2.3 Backend functional blocks

| Блок | Реализация | Интерфейс | Зависимости | Покрытие |
|---|---|---|---|---|
| API routers | `backend/api/routers/*` (11) | HTTP/WS, 93 routes | services через фабрики | `test_contract_snapshot`, full backend suite |
| Chat store | `backend/services/chat_store.py` | in-process repository | SQLite state DB | `test_chat_store`, `test_chat_modes`, storage tests |
| Runtime/app server | `backend/services/runtime_service.py`, `app_server.py` | HTTP/WS runtime | ChatStore, provider registry | `test_app_server`, `test_runtime_service` |
| Voice runtime | `backend/services/voice_runtime.py` (1 421), `voice_session_manager.py` | `/voice/*` | VAD/STT/TTS, knowledge, ChatStore | `test_voice_*` (12 files), live lifecycle test |
| Voice engine | `backend/voice_engine/*` | adapter interfaces | Vosk/Silero/faster-whisper/Fish/XTTS | `test_stt_route_selection`, `test_tts_routing`, `test_voice_models` |
| Knowledge | `knowledge_*`, `offline_knowledge`, `local_response`, `conversation_resolver` | `/knowledge/*` | `data/` physical roots | knowledge integrity/variation tests |
| Filesystem/sysadmin | `filesystem_service.py`, `file_operation_service.py`, `sysadmin_service.py`, `path_security.py` | `/runtime/*`, `/commands/*`, `/sysadmin/*` | Windows APIs, SQLite index | `test_file_system`, `test_sysadmin`, contracts |
| App/window control | `app_control_service.py`, `window_control_service.py`, `uia_service.py`, `text_input_service.py`, `telegram_service.py` | command/runtime actions | Win32/UIA | `test_sysadmin`, `test_game_mode` |
| Providers/LLM | `config_service.py`, `runtime_service.py`, `provider_adapters.py`, `llm_service.py` | `/settings/llm/*`, `/chat` | Ollama/OpenAI-compatible APIs | provider tests, live provider smoke |
| Account domain | `backend/account/*` | local account boundary | SQLite, DPAPI | `test_account_*`, storage tests |
| Packaging | `packaging/build_windows.ps1`, `packaging/specs/*.spec`, `packaging/*.iss` | build/installer CLI | PyInstaller/Inno Setup | E2E build record (not a unit test) |

Backend routers are registered in `main.py`; no `@app.get/post/...` route handler
remains there. Static import references were found for all services except two
unreferenced modules noted below.

## 3. Проверенные факты

- `git diff --check` перед commit: только Markdown trailing spaces / два
  whitespace-предупреждения; секретов, `.env`, SQLite, logs, uploads, dist в
  staged diff нет.
- Staged checkpoint: 169 files; backend **264 OK (2 skipped)**, frontend **192 OK**
  in one process.
- Production installer: 839 335 051 bytes, SHA-256
  `3d9b3bca94eef96b874409f7ce3b7b4d0cc60277a5b09e9ae46742d60722718a`.
- Full backup: 13 866 content files / 6 240 242 464 bytes (6.24 GB); restore in
  a separate directory checked 13 866 files, 0 errors; three SQLite stores
  `integrity_check=ok`; `.env`, QSettings and user data present by explicit request.
- Live acceptance (previous step): Chat end-to-end and restart, HUD/Desk, all 13
  Settings sections, Fish Audio synthesis, Voice start/stop lifecycle, tray hide
  and second-launch restore passed. Live voice commands, audible TTS, Game visual,
  tray Exit and user-data BACKUP remain BLOCKED.

## 4. Технический долг и незавершённые места

### AR-DEV-01.1 regression recovery

The post-checkpoint regression sweep found and fixed incomplete imports in the
extracted UI modules. Details, scenarios and source/frozen evidence:
[AR_DEV_01_1_REGRESSION_AUDIT.md](AR_DEV_01_1_REGRESSION_AUDIT.md).

- Chat new/send/response/switch/restart: source **PASS**; frozen backend API
  **PASS**; frozen visual chat **partially verified**.
- Models & Providers: source dialog **PASS**; frozen API profiles/models **PASS**;
  frozen Settings/AI dialog visual **PASS** (13 sections and Ollama configure).
- GAME: source open/close/reopen **PASS**; frozen GAME window open **PASS**;
  frozen close/reopen **PASS** (native WM_CLOSE + reopen).
- Weather detached widget: source **PASS**; frozen weather card/window **PASS**.
- FreeLLMAPI configured `gemini-3.7-flash` test fails with HTTP 400; `AUTO`
  succeeds. This is a remaining provider-specific issue, not a module import bug.
- The fixes are uncommitted pending explicit permission; no push.

## 5. Технический долг (продолжение)

1. `JarvisUI` всё ещё 1 805 строк: theme/accent/hardware handling, account
   profile, chat-model settings and network orchestration are composed there.
   This is accepted composition debt, not a reason for a mass refactor.
2. `frontend/platform` and `frontend/services` remain intentionally absent; see
   `JAR_ARCH_02_PACKAGE_DECISION.md`. Do not add top-level packages that collide
   with stdlib `platform` or `backend.services`.
3. `backend/services/state_store.py` and `backend/services/ollama_task_contract.py`
   have **0 static import references** in the current backend/frontend tree.
   Treat them as unused/legacy candidates; do not delete without an ownership
   decision and tests.
4. Empty chat sessions are hidden by `ChatStore.list_sessions()` until they have
   a message (except `default`). This is current semantics; changing it needs a
   UX/API decision.
5. Voice live commands, recovery after a real speech error, audible Fish Audio,
   Game visual behaviour, tray Exit and real user-data backup remain unverified.
6. `compileall` still reports three unrelated pre-existing defects outside the
   changed architecture (vendor `text_embedder_test.py` and two
   `knowledge3/generate_*` generators).
7. `backend/main.py` still performs import-time startup checks and builds the
   service graph at module import. This is existing composition behavior; do not
   turn it into request-time global initialization without a separate change.
8. `account_server` is a separate cloud/auth boundary; local UI acceptance does
   not prove deployment.

## 6. Feature Roadmap

Ниже — только предлагаемые задачи, ни одна не реализована в этом checkpoint.

### P0 — Voice Turn Reliability

- **Ценность:** закрыть главный live-BLOCKED сценарий: несколько последовательных
  голосовых команд без зависших сессий.
- **Модули:** `backend/services/voice_runtime.py`,
  `voice_session_manager.py`, `backend/voice_engine/{vad,stt,wakeword,tts}.py`,
  `frontend/features/voice/*`.
- **Зависимости:** физический микрофон, Silero/Vosk/faster-whisper, Ollama.
- **Сложность:** M.
- **Риски:** hardware/audio timing; нельзя подменять live-тест synthetic fixture.
- **Готово, когда:** 3 последовательные команды, turn completion, recovery after
  one induced failure, no active/stale session; логи содержат turn IDs.
- **Тесты:** `test_voice_sequence`, `test_voice_control`, `test_voice_runtime_*`,
  `test_voice_error_recovery_contract`, bounded loopback smoke.

### P0 — TTS Playback Observability and Fallback

- **Ценность:** доказать путь Fish Audio WAV → playback и дать явный статус
  ошибки/fallback вместо `tts_available=true`.
- **Модули:** `backend/voice_engine/{tts,voice_models,voice_player,tts_queue}.py`,
  `backend/services/voice_runtime.py`, `frontend/features/voice/*`.
- **Зависимости:** Fish Audio API/key, audio output device.
- **Сложность:** M.
- **Риски:** внешний API/стоимость, отсутствие слышимого контроля в automation.
- **Готово, когда:** synthesis request → non-empty WAV → playback call →
  observable `playing/completed/failed`; fallback не скрывает ошибку.
- **Тесты:** `test_tts_routing`, `test_voice_models`, playback contract; one
  explicit live synthesis/playback acceptance record.

### P1 — Tray Exit and Process Lifecycle

- **Ценность:** гарантировать Exit без orphan backend/GUI и корректный
  single-instance restore.
- **Модули:** `frontend/tray_manager.py`, `frontend/features/window/*`,
  `frontend/launch_jarvis.py`.
- **Зависимости:** Windows system tray, QLocalServer, backend child process.
- **Сложность:** S–M.
- **Риски:** shell/tray automation; не менять существующий exit UX.
- **Готово, когда:** Exit из tray завершает GUI и backend; повторный запуск
  восстанавливает окно; нет listener/child после выхода.
- **Тесты:** `test_tray`, live process cleanup smoke; no forced kill as PASS.

### P1 — Settings Persistence Contract

- **Ценность:** все 13 секций сохраняются и восстанавливаются после restart без
  изменения пользовательских данных в тесте.
- **Модули:** `frontend/pages/settings/*`, `frontend/features/settings/*`,
  `frontend/app/theme.py`, `backend/api/routers/settings.py`.
- **Зависимости:** QSettings keys, isolated test profile.
- **Сложность:** M.
- **Риски:** случайная миграция QSettings; пользовательские настройки.
- **Готово, когда:** documented round-trip for representative keys; restart
  preserves values; no unexpected key deletion.
- **Тесты:** `test_ui_shell_contract`, contract snapshot, isolated QSettings test.

### P2 — Chat Stream Recovery and Empty-Session UX

- **Ценность:** устойчивый streaming при timeout/reconnect и понятное поведение
  новой пустой сессии.
- **Модули:** `backend/api/routers/chat.py`, `backend/services/chat_store.py`,
  `frontend/features/chat/*`.
- **Зависимости:** runtime event protocol, ChatStore.
- **Сложность:** M.
- **Риски:** изменение публичной семантики `/chat`/sessions требует согласования.
- **Готово, когда:** partial delta/failed turn не оставляет «вечный» streaming;
  empty-session behavior документирован и покрыт тестом.
- **Тесты:** chat session integrity, GUI thread network, contract snapshot,
  focused reconnect smoke.

## 7. Следующее решение

Нужно выбрать **одну** задачу roadmap. Рекомендуемый первый выбор: **P0 Voice
Turn Reliability** — он снимает самый крупный фактический BLOCKED и не требует
изменения публичных API.
