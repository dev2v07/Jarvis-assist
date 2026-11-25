# JARVIS — System Architecture (Audit Baseline)

Дата: 2026-11-22  
Статус: **AUDIT BASELINE / CODE NOT CHANGED**  
Источник: `master` @ `a3608c8` + 6 modified + 3 untracked файлов (не закоммичены)  
Метод: Git, запуск тестов, чтение кода, Serena/Pyright, live OpenAPI на `127.0.0.1:8000`,
независимые read-only аудиты. Ни один файл кода в этом run не изменялся.

Документ описывает **фактическую** архитектуру, а не целевую. Расхождения с
документацией отмечены отдельно. Реестр дефектов:
[`JARVIS_DEFECT_REGISTER.md`](JARVIS_DEFECT_REGISTER.md).

## 1. Runtime topology

```
JarvisAssistant.exe (frozen)            frontend/launch_jarvis.py (source)
        |                                          |
        | QProcess/spawn                            | subprocess.Popen
        v                                          v
backend_runtime/JarvisBackend.exe        python backend/main.py
        |                                          |
        +---------------- FastAPI/HTTP ------------+----> 127.0.0.1:$JARVIS_API_PORT
                                                   |
        PySide6 UI  <--- QWebChannel / runJavaScript ---> chat.html (QWebEngine)
        |
        +--> SQLite (chat/index/account)  +--> QSettings (HKCU\Software\Jarvis)
        +--> Ollama / FreeLLMAPI / OpenAI-compatible providers
        +--> Vosk / faster-whisper / Silero VAD / Fish Audio TTS
```

- Desktop entry (source): `frontend/launch_jarvis.py` (224 строки).
- Desktop composition: `frontend/jarvis_ui.py` (1 806 строк), один `JarvisUI`,
  собранный из mixin-модулей.
- Backend composition root: `backend/main.py` (374 строки).
- Live backend в момент аудита: `C:\Python314\python.exe backend\main.py`,
  PID 7776, порт 8000, Python **3.14.2**. Тесты и сборка используют
  `backend\jarvis_env` Python **3.11.9**; installer требует 3.11.9
  (`packaging/build_windows.ps1:18-21`). Это подтверждённое расхождение
  dev/prod runtime.

## 2. Backend composition

`backend/main.py` — единственный нормальный composition root:

1. Импортирует конфиг и сервисы; `startup_check.check()` выполняется на import
   (`backend/main.py:127`).
2. Создаёт `ChatStore` на import (`backend/main.py:134`) — открытие/миграция
   SQLite происходят до старта uvicorn.
3. Создаёт сервисный граф: `AppServer`, `VoiceSessionManager`, `VoiceRuntime`,
   `FileSystemService`, `ApplicationService`, knowledge/mentor/DAW/coding
   сервисы.
4. Регистрирует 11 router-модулей: `settings`, `system`, `voice`,
   `chat_sessions`, `devices`, `runtime`, `chat_messages`, `app_server`,
   `knowledge`, `hardware`, `chat`.
5. Создаёт 16 агентов (`MainAgent`, `Planner`, `Executor`, `Critic`, file/network/
   web/vision/voice/memory/backup/performance/game/social/policy/selfcheck).
6. `startup_event` включает логирование, warmup Ollama (по умолчанию), запускает
   агентов; `shutdown_event` останавливает voice runtime и агентов.

Live-контракт (проверено `GET /openapi.json`): **88 paths / 92 operations**,
13 верхнеуровневых префиксов. Документация `ARCHITECTURE.md` говорит о 93
routes; расхождение на 1 operation — косметическое.

### 2.1 API routers

| Router | Префикс/назначение | Ключевые зависимости |
|---|---|---|
| `settings.py` | `/settings/llm*` | `ConfigService`, runtime registry |
| `system.py` | `/health` | `backend/health.py` (psutil + Ollama probe) |
| `chat.py` | `POST /chat` | `ChatStore`, `MessageBus`, `MainAgent`, `SelfLearningService`, `FILE_OPERATIONS`, `SYSADMIN` |
| `chat_sessions.py` | `/chat/sessions*` | `ChatStore` |
| `chat_messages.py` | `/chat/history`, `/api/messages*`, `/api/media*`, reactions/pins | `ChatStore` |
| `runtime.py` | `/runtime/events`, `/runtime/providers`, `/runtime/context`, `/commands/*`, `/chat/cancel` | `RuntimeRegistry`, `FileSystemService`, `ApplicationService` |
| `voice.py` | `/voice/*` | `VoiceSessionManager`, `VoiceRuntime`, ChatStore, voice models |
| `knowledge.py` | `/knowledge/*`, `/mentor/*`, `/coding/*` | knowledge/mentor/DAW/coding services |
| `devices.py` | `/devices/*`, `/backups/*` | capabilities, `BackupAgent` |
| `hardware.py` | `/hardware/settings` | `update_runtime_config`, `VoiceRuntime.set_device` |
| `app_server.py` | `/app-server/rpc` | `AppServer`, chat handler |

### 2.2 Services and ownership

| Область | Реализация | Владелец состояния |
|---|---|---|
| Chat history | `backend/services/chat_store.py` (583) | `jarvis_state.sqlite3`, WAL |
| Text runtime | `backend/api/routers/chat.py`, `services/runtime_service.py`, `services/llm_service.py` | in-process future/task registry + runtime event deque |
| Voice lifecycle | `services/voice_session_manager.py`, `services/voice_runtime.py` (1 421) | one in-memory active session + threads |
| Voice STT/TTS | `backend/voice_engine/*` | model files/WAV cache |
| Providers | `services/provider_adapters.py`, `config_service.py`, `runtime_service.py` | provider profiles in runtime config |
| Knowledge | `knowledge_search_service.py`, `knowledge_index_service.py` | physical roots + SQLite index |
| Filesystem/SYSADMIN/FILE | `filesystem_service.py`, `file_operation_service.py`, `sysadmin_service.py` | `data/filesystem_index.db` + OS state |
| Account | `backend/account/*` | account SQLite + DPAPI file |
| Backup | `agents/backup_agent.py`, `utils/tooling.py` | `BACKUP_ROOT` zip + staging dir |
| Account server | `backend/account_server/*` | separate FastAPI/PostgreSQL service; **не входит** в локальный backend |

### 2.3 Agents

Агенты общаются через `core/message_bus.py`; `MainAgent` держит `pending[msg_id]`
futures, которые завершает `/chat`. Планировщик/executor/critic публикуют
runtime-события (`message.delta`, `step.*`, `turn.*`). Агенты не являются
источником истины для чата; они вызываются из request path.

## 3. Frontend composition

`frontend/launch_jarvis.py`:

- Проверяет наличие PySide6 в текущем интерпретаторе.
- Берёт single-instance lock `%LOCALAPPDATA%\Jarvis Assist\jarvis.lock`.
- Определяет порт из `JARVIS_API_PORT` (по умолчанию 8000), экспортирует
  `JARVIS_API_BASE_URL` до импорта UI.
- Если порт уже слушается: проверяет `/health` и наличие 3 voice model id
  (`jarvis`, `fish_jarvis`, `fish_dean`); совместимый backend переиспользуется,
  несовместимый — не останавливается, launcher возвращает 4.
- Иначе запускает backend child (`JarvisBackend.exe` для frozen,
  `python backend/main.py` для source), ждёт `/health` до 25 с.
- В `finally` завершает child через `terminate()`/`kill()` — без graceful
  shutdown endpoint.

`frontend/jarvis_ui.py` — composition root UI:

- `JarvisUI` наследует mixins: chat, voice, weather, HUD, game, settings,
  capabilities, assistant, window, navigation.
- `frontend/pages/shell.py` (563) строит shell, composer, chat view, settings.
- `frontend/features/chat/` — controller, sessions, bridge, dialogs, widgets,
  runtime delta worker.
- `frontend/features/voice/` — controller, dictation worker, status client,
  floating widget, voice-mode overlay.
- `frontend/app/network.py` — HTTP operations в Python-потоках; результаты
  доставляются в GUI через `QTimer` + очередь, без emission Qt-сигналов из
  рабочего потока.
- `frontend/tray_manager.py` — tray + `QLocalServer("JarvisAssistantActivate")`;
  `frontend/instance_activation.py` — клиент активации.

## 4. Text chat request path (фактический)

```
composer.submit
  -> JarvisUI.send_command
     -> add_message(user) + add_message("[Processing...]", status=processing)  [JS append]
     -> POST /chat {message, chat_id, turn_id, attachments, prompts}
        -> ChatStore.touch_session
        -> ChatStore.add_message(role=user, source="chat")
        -> register_attachments (to_thread)
        -> ChatStore.list_messages(source="chat", limit=12)   [context]
        -> bus.send("planner", ...) -> MainAgent pending future
        -> await future
        -> ChatStore.add_message(role=assistant, source="chat")
        -> runtime events item.completed + turn.completed
     -> HTTP response
  -> JarvisUI._chat_request_finished
     -> update processing -> "[Typing...]"
     -> QTimer 140ms -> completeProcessingMessage (remove placeholder, append final)
  -> RuntimeDeltaWorker polls GET /runtime/events?turn_id=... every ~80ms
```

Особенности:

- Это не SSE/WebSocket: streaming реализован отдельным polling-циклом по
  `runtime_registry` (`deque(maxlen=256)`), а финальный ответ приходит обычным
  HTTP response.
- Контекст текстового чата фильтруется `source="chat"`; голосовые сообщения
  в него не попадают.
- `_chat_request_in_flight` — глобальный флаг окна: пока запрос активен,
  `send_command` игнорирует новые отправки в любом чате.

## 5. Voice path (фактический)

```
[composer mic]  toggle_voice_from_composer
  -> QThread + VoiceDictationWorker (sounddevice + Vosk model_small)
  -> recognized -> insert_transcript -> optional submit -> text /chat path

[voice chat] toggle_voice_chat_from_composer
  -> POST /voice/session/start {chat_id}
     -> VoiceSessionManager.start(source="chat", chat_id)
     -> VoiceRuntime.start() -> STT thread
  -> transcript -> _handle_transcript
     -> early command handlers (dictation/telegram/close-app/windows/open-app)
     -> _persist_voice_user(source="voice")
     -> ResponseRouter -> knowledge/local/Ollama
     -> _persist_voice_assistant(...) (не на всех ветках)
```

Voice persistence читает `chat_id` из `voice_sessions.active`
(`voice_runtime.py:203-205`), а не из UI. Ранние command-ветки возвращаются до
`_persist_voice_user` (`voice_runtime.py:987-996`). Ветка cached small-talk
сохраняет user, но не assistant (`voice_runtime.py:1044-1052`). Контекст голоса
загружается с фильтром `source="voice"` и fallback только если voice-сообщений
нет (`voice_runtime.py:248-255`), поэтому смешанный текст+голос чат теряет
текстовую часть контекста.

## 6. Data stores

| Store | Path (source) | Path (frozen) | Owner |
|---|---|---|---|
| Chat/state | `backend/data/jarvis_state.sqlite3` | `%LOCALAPPDATA%\Jarvis Assistant\data\jarvis_state.sqlite3` | `ChatStore` |
| Legacy requests | `backend/data/jarvis.sqlite3` | same data home | orphan `state_store.py` (0 importers) |
| Filesystem index | `data/filesystem_index.db` | data home | `FileSystemService` (4 instances) |
| Account | `backend/data/account_system/account_state.sqlite3` + `credentials.dpapi` | `%LOCALAPPDATA%\...\account_system\` | `backend/account/*` + UI |
| Chroma/facts | `backend/data/{chroma,facts}` | data home | agents/config |
| Uploads | `backend/data/uploads` | data home | `ChatStore` |
| Runtime config | `backend/config/.env` + `backend/dev.env` | `%LOCALAPPDATA%\Jarvis Assistant\config\.env` | `config.py` |
| UI settings | `HKCU\Software\Jarvis\Jarvis Assist` | same | QSettings |

`ChatStore` включает WAL (`chat_store.py:81`), schema создаётся
`CREATE TABLE IF NOT EXISTS` + два `ALTER TABLE`, без `user_version` и без
pre-migration backup. В live БД 42 sessions / 124 messages, `journal_mode=wal`,
`integrity_check=ok`.

## 7. Source vs frozen differences

- `JARVIS_DATA_HOME`/`LOCALAPPDATA` выбирает mutable data root
  (`storage_registry.py:102-120`).
- `CONFIG_HOME`: source `backend/config`, frozen
  `%LOCALAPPDATA%\Jarvis Assistant\config` (`config.py:226-245`).
- `load_dotenv` загружает только `backend/dev.env` (`config.py:21`);
  `CONFIG_HOME/.env` читается через `read_runtime_config`, но не загружается в
  `os.environ` при старте.
- Vosk model: source `backend/voice_engine/model_small`; frozen
  `backend_runtime/_internal/voice_engine/model_small` (подтверждено в
  установленном каталоге).
- Frozen UI data path: `backend_runtime/_internal/data` (installer исключает
  `data`, `config`, `*.env`, `*.sqlite3`).
- Установленный build v0.2.0: exe SHA-256
  `adf97b2e...`; installer `971bf102...`; собран из dirty tree; installed
  `JarvisBackend.exe` 00:17, installer 00:30, текущий
  `frontend/features/voice/controller.py` — 00:42, т.е. installed frozen код
  **старше** текущего source.

## 7.1 Installed build verification (bytecode)

Установленный `Jarvis Assistant 0.2.0` проверен не только по датам, но и по
bytecode внутри PyInstaller PYZ:

| Проверка | Installed | Worktree | HEAD |
|---|---|---|---|
| `_dictation_model_path` | **есть** | есть | **нет** (`Path(BASE_DIR)` → NameError) |
| `_last_new_chat_row_change` / `on_menu_item_clicked` | **есть** | есть | нет |
| `agents.backup_agent` содержит `CONFIG_HOME` | **есть** | есть | нет |
| `JarvisChatBridge.__init__` создаёт `_media_download_pending` | **нет** | нет | нет |
| `open_history_chat` вызывает `startPolling` | **нет** | нет | нет |

То есть installed содержит часть незакоммиченных фиксов; AUDIT-011 не является
активным дефектом installed, но является дефектом HEAD. AUDIT-005/013
подтверждены в installed.

Build provenance:

- installed UI `adf97b2e...` (6 127 631 B), backend `fa74b4a8...`;
- `dist` UI `9d669789...` (57 585 743 B), backend `9afc7ac3...`;
- `dist_final` UI `e6501ae9...`, backend `a7556aaa...`;
- `dist_install_final` UI `f0e436e1...`, backend `f34c7c71...`;
- build log ссылается на `dist_regression`, каталог **отсутствует**;
- ни один build output не совпадает с installed exe.

## 7.2 Disk/backup footprint

- `backups/` **30.41 GB** / 88 447 файлов; `dist*`+`build*` **13.46 GB**;
  две установки **4.99 GB**.
- SHA-256 скан 180 888 файлов: 26 292 группы дубликатов, **32.86 GB waste**
  (включая внутренние копии PyInstaller); 3 уникальных installer.
- B1 pre-arch 58 748/58 748 hash OK; B2 full 13 866/13 866 OK; B3 user
  320/320 OK; 0 SQLite integrity errors среди 213 DB.
- 65 chat_id в старых DB отсутствуют в live; это старые тестовые/
  диагностические чаты.
- Детали: [`JARVIS_DISK_INVENTORY.md`](JARVIS_DISK_INVENTORY.md),
  [`JARVIS_BACKUP_INVENTORY.md`](JARVIS_BACKUP_INVENTORY.md),
  [`JARVIS_INSTALLER_INVENTORY.md`](JARVIS_INSTALLER_INVENTORY.md).

## 8. Architectural conclusions

1. **Один backend, два разных контекста диалога.** Text и voice пишут в один
   ChatStore, но читают контекст с взаимоисключающими `source`-фильтрами.
2. **Два message API.** `/chat/history` (Python UI) и `/api/messages` (JS
   polling) читают один store разными контрактами; это работает, но требует
   синхронного изменения обоих при эволюции схемы.
3. **Streaming отделён от HTTP-запроса.** Надёжность финального ответа зависит
   от POST, а не от polling; потеря событий влияет на промежуточный текст.
4. **Voice persistence условна.** Она зависит от активной in-memory сессии и
   ветки обработки, а не от инварианта «каждый turn сохраняется».
5. **Backup не является crash-consistent backup.** Копируется main-файл SQLite
   без WAL sidecar, без integrity-check и без restore.
6. **Frozen provenance не связана с Git.** Нет build id в `/health`, installer
   собран из dirty tree через отсутствующий `dist_regression`; ни один build
   output не совпадает с installed exe; версия только `0.2.0` в Inno.
7. **UI-состояние частично глобально.** `_chat_request_in_flight`,
   `_voice_toggle_pending`, `_voice_chat_id` живут на окне, а не на чате.

## 9. Связанные документы

- [`JARVIS_MODULE_INVENTORY.md`](JARVIS_MODULE_INVENTORY.md)
- [`JARVIS_INTEGRATION_MAP.md`](JARVIS_INTEGRATION_MAP.md)
- [`JARVIS_DEFECT_REGISTER.md`](JARVIS_DEFECT_REGISTER.md)
- [`JARVIS_REGRESSION_STRATEGY.md`](JARVIS_REGRESSION_STRATEGY.md)
- [`JARVIS_ACCEPTANCE_REPORT.md`](JARVIS_ACCEPTANCE_REPORT.md)
- [`JARVIS_DISK_INVENTORY.md`](JARVIS_DISK_INVENTORY.md)
- [`JARVIS_BACKUP_INVENTORY.md`](JARVIS_BACKUP_INVENTORY.md)
- [`JARVIS_INSTALLER_INVENTORY.md`](JARVIS_INSTALLER_INVENTORY.md)
- [`JARVIS_CLEANUP_RECOMMENDATIONS.md`](JARVIS_CLEANUP_RECOMMENDATIONS.md)
- Исторические: `docs/architecture/audits/AR_DEV_01_3_FINAL_ACCEPTANCE_REPORT.md`,
  `docs/architecture/audits/AR_DEV_01_FEATURE_READINESS.md`,
  `docs/architecture/audits/JAR_ARCH_02_FINAL_REPORT.md`.
