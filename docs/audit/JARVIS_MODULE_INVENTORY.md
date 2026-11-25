# JARVIS — Module Inventory & State

Дата: 2026-11-22  
Статус: **AUDIT BASELINE**  
Код не изменялся. Статусы отражают только то, что реально проверено в этом run;
исторические результаты помечены как `historical`.

## 0. Легенда

| Статус | Значение |
|---|---|
| **PASS** | Проверено в этом run; в границах проверки дефектов не найдено |
| **PARTIAL** | Часть сценария проверена; остальное не проверено |
| **FAIL** | Воспроизведён или доказан по коду дефект |
| **BLOCKED** | Проверка невозможна без live-устройства/разрешения/внешнего сервиса |
| **NOT TESTED** | Проверка не проводилась |

`PASS` unit-теста **не** означает PASS пользовательского сценария.
Исторические frozen-результаты имеют дату и не пересчитаны как текущие.

## 1. Масштаб

| Метрика | Значение |
|---|---|
| Git | `master` @ `a3608c8`, ahead 6; 6 modified, 3 untracked |
| Backend Python (tracked) | 244 файла |
| Frontend Python (tracked) | 104 файла (81 без tests) |
| Core Python (tracked) | 2 файла |
| API (live) | 88 paths / 92 operations / 13 prefixes |
| Backend tests | 44 модуля, **268 OK (2 skipped)**, 61.6 s |
| Frontend tests | 22 модуля, **200 OK**, 9.2 s |
| Live backend | PID 7776, Python 3.14.2, `:8000`, health 200 |
| Chat DB | 42 sessions / 124 messages, WAL, integrity ok |
| Installed build | Jarvis Assistant 0.2.0, exe SHA-256 `adf97b2e...` |

## 2. Backend modules

| Модуль | Назначение | Зависимости | Потребители | Данные/API | Тесты | Статус |
|---|---|---|---|---|---|---|
| `backend/main.py` | FastAPI composition root, 11 routers, 16 agents | config, services, agents, routers | uvicorn, launcher | HTTP app | `test_contract_snapshot`, full suite | **PARTIAL**: import-time `startup_check`/`ChatStore`/migration; live backend на Python 3.14 |
| `api/routers/chat.py` | `POST /chat`, оркестрация turn | ChatStore, bus, MainAgent, SYSADMIN, FILE | UI, GAME | user/assistant messages, runtime events | chat tests, game | **PARTIAL**: context `source="chat"`; no idempotency by `turn_id`; no stream finalization on provider error beyond exception |
| `api/routers/chat_sessions.py` | CRUD sessions | ChatStore | UI | sessions | `test_chat_modes`, `test_chat_store` | **PASS** (API), **PARTIAL** UI delete/unpin confirmation |
| `api/routers/chat_messages.py` | history, `/api/messages`, media, reactions, pins | ChatStore | JS, UI | messages/media | contract tests | **PARTIAL**: второй message API; media download bridge broken (frontend) |
| `services/chat_store.py` | SQLite repository | sqlite3, config | routers, voice, game, app_server | `jarvis_state.sqlite3` (WAL) | `test_chat_store`, storage tests | **PARTIAL**: no schema version/pre-migration backup; WAL copy risk in backup |
| `api/routers/voice.py` | voice lifecycle API | VoiceSessionManager, VoiceRuntime, ChatStore | UI voice | `/voice/*` | voice tests | **PARTIAL**: live audio not tested; persistence depends on session/route |
| `services/voice_session_manager.py` | one active voice owner | threading | voice router/runtime | in-memory | `test_voice_runtime_isolated` | **PASS** (unit) |
| `services/voice_runtime.py` | STT/VAD/TTS/turn routing/persistence | voice engine, ChatStore, knowledge | voice router | voice messages, status | 12 voice test files | **FAIL**: early handlers bypass persistence; small-talk assistant not saved; repeated transcript dedupe; `source="voice"` context split |
| `voice_engine/*` | Vosk/faster-whisper/Silero/Fish/XTTS adapters | optional native deps | voice runtime | model files/WAV | `test_stt_route_selection`, `test_tts_routing`, `test_voice_models` | **PARTIAL**: unit PASS; live mic/audible TTS **BLOCKED** |
| `api/routers/runtime.py` | events/providers/context/commands/cancel | RuntimeRegistry, services | UI polling, agents | `/runtime/*`, `/commands/*` | `test_runtime_service`, `test_cors_policy` | **PASS** (unit), **PARTIAL** event loss under >256 events |
| `services/runtime_service.py` | event deque, provider snapshot, context | provider config | chat/router | `deque(maxlen=256)` | `test_runtime_service` | **PARTIAL**: global bounded deque; no per-turn persistence |
| `services/provider_adapters.py` | Ollama/OpenAI-compatible/DeepSeek/etc. | requests | llm/runtime | provider HTTP | `test_provider_adapters`, `test_provider_activation` | **PARTIAL**: no retry/backoff; error mapping; stream edge cases |
| `services/config_service.py`, `llm_service.py` | profiles/models/keys/runtime LLM | config, adapters | settings/chat/agents | `/settings/llm*` | provider tests | **PARTIAL**: profile fallback; FreeLLMAPI upstream 400/429 documented |
| `agents/*` | planner/executor/critic + specialized | bus, services | `/chat`, runtime | runtime events | `test_agent_lifecycle`, planner/action tests | **PARTIAL**: unit-level; live multi-step not exercised |
| `services/knowledge_*` | unified knowledge facade/index | data roots | voice, `/knowledge/*` | JSON/SQLite roots | `test_knowledge_*`, `test_conversation_resolver` | **PASS** (unit/integrity), live UI **NOT TESTED** |
| `services/filesystem_service.py` | filesystem index | SQLite, WAL | runtime/commands | `filesystem_index.db` | `test_file_system` | **PARTIAL**: 4 instances open same DB; no parallel test |
| `services/file_operation_service.py`, `sysadmin_service.py` | FILE/SYSADMIN with confirmations | OS APIs | `/chat`, commands | pending confirmations | `test_file_system`, `test_sysadmin` | **PASS** (unit), live **NOT TESTED** |
| `backend/account/*` | local account/domain/sync + DPAPI | SQLite, DPAPI, HTTP | UI account | account DB + `credentials.dpapi` | account/storage tests | **PARTIAL**: frozen migration copies DB but not `credentials.dpapi` |
| `backend/account_server/*` | separate cloud/auth service | FastAPI/PostgreSQL | deployment only | HTTP/PostgreSQL | account server tests | **NOT TESTED**; отдельный boundary |
| `agents/backup_agent.py` + `utils/tooling.py` | scheduled/manual backup | ChatStore paths, config | `/backups/*`, policy | zip + staging dir | `test_backup_agent_config` (source-text) | **FAIL**: WAL sidecar omission, no restore/integrity, staging leak, secrets plaintext |
| `config.py` | paths/env/runtime config | dotenv, storage registry | все | `.env`, `dev.env` | config/home tests | **PARTIAL**: `CONFIG_HOME/.env` не загружается в env при старте; `dev.env` split |
| `startup_check.py`, `health.py` | startup/heartbeat | psutil, requests | main, launcher | `/health` | launcher contract (source-text) | **PARTIAL**: health блокирует 0.5 s CPU + 2 s Ollama; no build id |
| `packaging/*` | PyInstaller/Inno build | Python 3.11.9 | release | exe/installer | none behavioral | **PARTIAL/FAIL**: built from dirty tree; no commit/build id; installed build stale |

## 3. Frontend modules

| Модуль | Назначение | Зависимости | Потребители | Тесты | Статус |
|---|---|---|---|---|---|
| `launch_jarvis.py` | backend child + UI lifecycle | requests, PySide6, instance activation | user | `test_launcher_contract` (source-text) | **PARTIAL**: 1 s health probe vs 2.5 s health; `terminate()` only; no build identity |
| `jarvis_ui.py` | UI composition, settings, HUD | all mixins | app | multiple UI tests | **PARTIAL**: 1 806 строк; global request/voice state |
| `app/network.py` | HTTP worker queue + GUI delivery | requests, QTimer | all features | `test_gui_thread_network`, `test_backend_read_worker` | **PARTIAL**: worker object может быть удалён до конца `run()`; blocking calls elsewhere |
| `app/api.py` | API root/port | env | network | launcher tests | **PASS** |
| `app/diagnostics.py` | UI trace | file I/O | all | none | **PARTIAL**: synchronous file append on GUI paths |
| `features/chat/controller.py` | send/stream/finish | network, JS bridge | composer | chat tests | **FAIL/PARTIAL**: глобальный `_chat_request_in_flight` блокирует другой чат; `[Processing...]` cleanup зависит от истории |
| `features/chat/sessions.py` | create/select/pin/delete/history | network, JS | UI | `test_chat_flow`, `test_chat_session_integrity` | **PASS** (unit), **PARTIAL** live switch/delete |
| `features/chat/bridge.py` | QWebChannel adapter | QtWebChannel | JS | source-text only | **FAIL**: `downloadAttachment` → `AttributeError` (`_media_download_pending` отсутствует на bridge) |
| `features/chat/runtime_delta.py` | poll deltas | `/runtime/events` | controller | none direct | **PARTIAL**: no disconnect/reconnect test |
| `features/voice/controller.py` | dictation/voice chat | QThread, Vosk, backend | composer | `test_voice_input`, error contract | **FAIL/PARTIAL**: uncommitted path fix; mic disabled during voice chat; ref-nulling on timeout |
| `features/voice/dictation.py` | Vosk worker | sounddevice/Vosk | controller | none behavioral | **PARTIAL**: model load can exceed 1.5 s; no cancellation test |
| `features/voice/status_client.py` | poll voice status | requests/QTimer | UI | voice tests | **PARTIAL** |
| `features/game/*` | GAME COACH window/tabs/send | chat API, Qt | menu | `test_game_mode_ui`, backend game | **PARTIAL**: tabs/send not live-tested; frozen lifecycle 5/5 historical |
| `features/hud/*`, `jarvis_hud.py` | HUD render/animation | psutil, Qt | UI | `test_hud_label_calibration` | **PARTIAL**: parentless timers; no visual acceptance |
| `features/weather/*` | weather card/detached widget | network, Qt | UI | `test_weather_widget`, command | **PASS** historical, **NOT TESTED** current live |
| `features/iron/*` | IRON dialog | QSettings | menu | none | **NOT TESTED** |
| `pages/settings/*` | 13 settings sections | QSettings, API | UI | UI shell/provider tests | **PARTIAL**: prior 13 sections PASS historical; round-trip not re-run |
| `features/settings/provider_dialog.py` | AI provider dialog | API | settings | `test_settings_provider_section` | **PASS** source historical, **PARTIAL** current |
| `tray_manager.py`, `instance_activation.py` | tray/single instance | QtNetwork | app | `test_tray` | **PASS** unit; exit/backend stop **NOT TESTED**; historical 0xC0000005 |
| `features/window/lifecycle.py` | close/quit/shutdown | requests, Qt | app | `test_tray` | **PARTIAL**: synchronous `/voice/stop` 2 s on GUI; dictation wait 1.5 s |
| `account_ui.py` | account dialogs | account coordinator | UI | account tests | **NOT TESTED** UI; parentless `QThread` risk |
| `pages/shell.py` | UI shell builder | QtWebEngine, composer | UI | UI shell contract | **PASS** (source), **PARTIAL** live |
| `chat_composer.py` | input/recording/attachments | Qt | UI | composer contract | **PASS** (unit) |
| `assets/CHAT/chat.html` | chat renderer | QWebEngine | UI | none (JS) | **PARTIAL**: remove+append placeholder race; no JS tests |

## 4. Infrastructure

| Область | Факт | Статус |
|---|---|---|
| SQLite chat | WAL, integrity ok, 42 sessions/124 messages | **PARTIAL** |
| SQLite filesystem | `data/filesystem_index.db` ~4.4 MB, 16 963 rows (historical/subagent) | **PARTIAL** |
| Account DB | LocalAppData copy **без** `credentials.dpapi`; source copy с ним | **FAIL/PARTIAL** |
| Schema/migrations | `CREATE IF NOT EXISTS` + 2 `ALTER`, `user_version=0` | **PARTIAL** |
| Backup | 988 MB staging+zip leak; archive contains state DB, uploads, chroma/facts, config/.env after fix | **FAIL** |
| Restore | Нет реализации/endpoint; `list_backups` считает любой zip валидным | **FAIL** |
| QSettings | `HKCU\Software\Jarvis\Jarvis Assist`; в backup не входит; key `data_path` без потребителей | **PARTIAL** |
| `.env` | `dev.env` (8 keys: PICC/OpenAI/OpenWeather/Google) не входит в backup; `config/.env` (23 HEL_* keys) входит plaintext | **FAIL/PARTIAL** |
| Process lifecycle | launcher `terminate()`; второй запуск зависит от QLocalServer (он есть) | **PARTIAL** |
| Frozen paths | Vosk frozen path подтверждён; installed `backend/` 57.1 MB и `frontend/` 48.4 MB — asset payload (WAV/icons/commands), не исходники; `.env`/DB не найдены | **PARTIAL** |
| Installer/update | v0.2.0; installed 00:19, installer 00:30, source voice 00:42 | **FAIL** (provenance) |
| Logging | backend logging + UI trace; no rotation evidence in audit | **PARTIAL** |

## 5. Итог по покрытию

- **Backend**: 268 unit/integration OK. Не покрыты: WAL-safe backup, restore,
  mixed-source voice context, early voice command persistence, stream
  disconnect/retry, schema migration failure, parallel filesystem DB access.
- **Frontend**: 200 tests OK, но 22 модуля — в основном contract/source-text и
  probe-тесты; нет JS-тестов, нет live GUI-тестов, нет теста `downloadAttachment`,
  нет теста переключения чата во время генерации.
- **Frozen/live**: исторические PASS не пересчитаны; текущий установленный build
  старше source; live mic/TTS/installer gates **BLOCKED/NOT TESTED**.

## 6. Диск, бэкапы, установщики

- `backups/` **30.41 GB** / 88 447 файлов; `dist*`+`build*` **13.46 GB**;
  две установки **4.99 GB**.
- SHA-256 скан 180 888 файлов: 26 292 группы дубликатов, **32.86 GB waste**
  (включая внутренние копии PyInstaller).
- B1 pre-arch 58 748/58 748 hash OK; B2 full 13 866/13 866 OK; B3 user
  320/320 OK; 0 SQLite integrity errors среди 213 DB.
- 3 уникальных installer; installed UI `adf97b2e...` не совпадает ни с одним
  build output; `dist_regression` отсутствует.
- Детали: [`JARVIS_DISK_INVENTORY.md`](JARVIS_DISK_INVENTORY.md),
  [`JARVIS_BACKUP_INVENTORY.md`](JARVIS_BACKUP_INVENTORY.md),
  [`JARVIS_INSTALLER_INVENTORY.md`](JARVIS_INSTALLER_INVENTORY.md),
  [`JARVIS_CLEANUP_RECOMMENDATIONS.md`](JARVIS_CLEANUP_RECOMMENDATIONS.md).
