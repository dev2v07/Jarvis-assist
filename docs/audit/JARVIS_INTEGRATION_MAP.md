# JARVIS — Integration Map (Frontend ↔ Backend ↔ Data)

Дата: 2026-11-22  
Статус: **AUDIT BASELINE**; код не изменялся.  
Источник контракта: live `GET http://127.0.0.1:8000/openapi.json`
(88 paths / 92 operations) + чтение `frontend/app/network.py`,
`frontend/assets/CHAT/chat.html`, `frontend/features/*`, `backend/api/routers/*`.

## 1. Границы

```
PySide6 UI (JarvisUI mixins / QWebEngine chat.html)
    |  HTTP (requests в Python threads)          | QWebChannel slots
    v                                            v
backend FastAPI (11 router modules, 92 ops)  JarvisChatBridge
    |
    +--> ChatStore (SQLite WAL)
    +--> RuntimeRegistry (in-memory events, deque 256)
    +--> VoiceSessionManager + VoiceRuntime (in-memory + threads)
    +--> Provider adapters (Ollama/OpenAI-compatible/DeepSeek/FreeLLMAPI)
    +--> Knowledge/Filesystem/SYSADMIN/FILE/Account services
    +--> BackupAgent -> zip
```

**Проверено:** все 26 уникальных frontend-эндпоинтов существуют в live OpenAPI
(0 mismatch). Обратный список: 62 backend path не вызываются из Python UI
напрямую; часть используется JS (`/api/messages`, `/api/media`), launcher'ом
(`/health`, `/voice/models`), runtime worker'ом (`/runtime/events`), либо
предназначена агентам/внешним API (knowledge/mentor/coding).

## 2. HTTP-контракт по доменам

| Домен | Frontend caller | Endpoint | Backend owner | Формат |
|---|---|---|---|---|
| Chat send | `app/network.py` (`chat-send`) | `POST /chat` | `api/routers/chat.py` | JSON `{message, attachments, chat_id, turn_id, prompts}` → `{response, message_id, user_message_id, attachments}` |
| Chat history (native) | `network.py` (`chat-history`) | `GET /chat/history?chat_id&limit&latest` | `chat_messages.py` | `{messages:[...]}` |
| Chat history (JS) | `chat.html` polling | `GET /api/messages?chat_id&limit&after_id&before_id&ids` | `chat_messages.py` | `{data:[...]}` |
| Session list | `network.py` (`sessions`,`history-sessions`) | `GET /chat/sessions` | `chat_sessions.py` | `{sessions:[...]}` |
| Session create/rename/pin/archive/delete/clear | `network.py` (`session-*`) | `/chat/sessions*` | `chat_sessions.py` | session / `{ok}` |
| Message reaction/pin/delete | `network.py` + bridge | `/chat/messages/*`, `/api/messages/{id}` | `chat_messages.py` | message / `{ok}` |
| Media cache | JS + bridge | `GET /api/media/{attachment_id}` | `chat_messages.py` | file stream |
| Cancel | `network.py` (`chat-cancel`) | `POST /chat/cancel/{turn_id}` | `runtime.py` | `{ok,cancelled}` |
| Runtime events | `features/chat/runtime_delta.py` | `GET /runtime/events?turn_id&limit` | `runtime.py` | `{events:[{event_id,event_type,payload}]}` |
| Runtime publish | external/agent | `POST /runtime/events` | `runtime.py` | event |
| Providers/Models | `network.py` (`load/save/test/models`) | `/settings/llm*` | `settings.py` | profiles/models/test result |
| Voice start/stop | `network.py` (`voice-start/stop`) | `/voice/start`, `/voice/stop` | `voice.py` | runtime status + `voice_session` |
| Voice chat | `network.py` (`voice-session-start/stop`) | `/voice/session/*` | `voice.py` | runtime status |
| Voice status | `features/voice/status_client.py` | `GET /voice/status` | `voice.py` | runtime + models + session |
| Voice model/mic | `network.py` (`voice-model`,`voice-microphone`) | `/voice/model`, `/voice/microphone` | `voice.py` | status |
| Hardware settings | `network.py` (`hardware-settings`) | `POST /hardware/settings` | `hardware.py` | `{ok, JARVIS_*}` |
| Backup | `network.py` (`backup-run/status`) | `/backups/*` | `devices.py` + `BackupAgent` | status/path |
| Capabilities/camera | `network.py` | `/devices/*` | `devices.py` | capability payload |
| Health | `launch_jarvis.py` | `GET /health` | `system.py` | cpu/ram/disk/ollama |
| Voice registry | `launch_jarvis.py` | `GET /voice/models` | `voice.py` | model ids |

## 3. `/chat` — фактический контракт

### Request

```json
{
  "message": "text",
  "attachments": [],
  "chat_id": "default|draft_<uuid>|<uuid>",
  "reply_to": null,
  "turn_id": "<uuid|null>",
  "custom_instructions": "",
  "preferred_address": "",
  "chat_system_prompt": ""
}
```

### Success response

```json
{
  "response": "assistant text",
  "turn_id": "...",
  "message_id": "...",
  "user_message_id": "...",
  "attachments": []
}
```

`SYSADMIN`/`FILE` добавляют `"mode": "SYSADMIN"|"FILE"`; self-learning —
`"mode": "SELF_LEARNING"`. Поля `metrics`, `route`, `last_turn_metrics`
**отсутствуют** (AUDIT-041), хотя UI их читает
(`features/chat/controller.py:169-172`).

### Failure behavior

| Сбой | HTTP | Тело | Проблема |
|---|---|---|---|
| Provider HTTP 4xx/5xx (non-stream) | 200 | `_chat_stub` текст | выглядит как ответ; кэшируется (AUDIT-007) |
| Provider error (stream/social) | 200 | «Ошибка SocialAgent…» | UI не классифицирует как error |
| Agent exception до `request_failed` | 200/зависание | нет | нет `turn.failed` (AUDIT-008) |
| Client timeout 60 с | — | — | backend продолжает (AUDIT-009) |
| `turn_id` повтор | 200 | дубль user/assistant | нет idempotency (P2 latent) |

### Persistence side effects

- `touch_session` (title только если «Новый чат»).
- user row `source="chat"` **до** provider call.
- assistant row `source="chat"` после `await future`.
- runtime events: `thread.started/resumed`, `turn.started`, `item.completed`,
  `turn.completed`; `turn.aborted` только при `CancelledError`; `turn.failed`
  отсутствует.

## 4. Voice state machine

```
POST /voice/session/start {chat_id}
  -> VoiceSessionManager.active = {session_id,source:"chat",chat_id,state}
  -> VoiceRuntime.start()
       -> threads: jarvis-voice, jarvis-conversation
       -> state listening
  -> transcript
       -> _handle_transcript:
            early handlers (no persist) |
            _persist_voice_user(source="voice") ->
            route -> response -> _persist_voice_assistant*
  -> POST /voice/session/stop -> VoiceRuntime.stop() -> VoiceSessionManager.stop()
```

| Инвариант | Фактически |
|---|---|
| Один active voice session | Да (`VoiceSessionManager`) |
| chat_id фиксирован на сессию | Да (`voice_sessions.active`) |
| Смена чата останавливает сессию | Только composer voice, не sidebar (AUDIT-006) |
| Каждый turn сохраняется | Нет (AUDIT-001) |
| UI видит backend voice rows | Нет без polling (AUDIT-005) |
| Один источник UI-состояния | Нет (AUDIT-014) |

## 5. Runtime events

- Registry: `deque(maxlen=256)` (`runtime_service.py:251-252`).
- `GET /runtime/events` фильтрует `chat_id`/`turn_id` и `limit`.
- `RuntimeDeltaWorker` опрашивает каждые ~80 мс, timeout 0.7 с, dedupe по
  `event_id`, аккумулирует `message.delta.accumulated`, завершает на
  `turn.completed|aborted|failed`.
- Риски: ring 256; отсутствие `turn.failed` в REST; WS cursor bug
  (AUDIT-040); `step_started` UI маппит, но backend его не emits
  (AUDIT-041).

## 6. Data ownership matrix

| Данные | Owner | Writer(s) | Reader(s) | Риск |
|---|---|---|---|---|
| Chat sessions/messages | `ChatStore` | `/chat`, voice runtime, JS delete/reaction/pin | UI, JS, voice, GAME | WAL backup; source split |
| Voice session state | `VoiceSessionManager` | voice router/runtime | voice runtime, status | process-local; chat switch |
| Text turn state | `JarvisUI` fields | chat controller | chat controller | global in-flight; placeholder races |
| Runtime events | `RuntimeRegistry` | agents/chat/app-server | runtime delta/WS | ring loss; no terminal event |
| Filesystem index | `FileSystemService` | scan/commands | runtime/voice/knowledge | 4 instances |
| Account | account store + DPAPI | account UI/coordinator | UI/account | DPAPI not migrated |
| Config | `CONFIG_HOME/.env`, `dev.env` | settings/hardware | config/services/agents | env not loaded at start |
| UI settings | QSettings | UI | UI | not in backup; dead `data_path` |
| Backup | `backup_data` | BackupAgent/API | user manually | WAL/no restore/staging leak |

## 7. Config and settings boundary

- `backend/dev.env` — source-only: `PICOVOICE_TOKEN`, `OPENAI_TOKEN`,
  `OPENWEATHER_API_KEY`, `GOOGLE_*`, `JARVIS_ACCOUNT_API_URL` (8 keys).
- `backend/config/.env` / frozen `CONFIG_HOME/.env` — 23 `HEL_*` provider keys +
  `JARVIS_CAMERA_INDEX`, `JARVIS_MICROPHONE_INDEX`.
- `load_dotenv` читает только `dev.env`; `CONFIG_HOME/.env` — через
  `read_runtime_config` (не в `os.environ` при старте) → AUDIT-020.
- QSettings (`HKCU\Software\Jarvis\Jarvis Assist`) — UI-настройки; backup их не
  включает → AUDIT-022.
- `JARVIS_API_PORT`/`JARVIS_API_BASE_URL`: launcher экспортирует base URL до
  импорта UI; live backend на 8000 соответствует.

## 8. Backup boundary

```
UI/API POST /backups/run
  -> devices router -> backup_agent/backup_data
  -> sources: CHROMA_PATH, FACTS_PATH, UPLOAD_DIR, STATE_DB_PATH, CONFIG_HOME
  -> staging dir + zip в BACKUP_ROOT
  -> GET /backups/status
(нет restore)
```

Фактический архив `2026-11-21_22-55-24.zip` (148 001 B, 18 entries):
`jarvis_state.sqlite3`, `chroma/documents.json`, `facts/facts.json`, uploads;
config отсутствовал в этом архиве (создан до source-фикса). Текущий source
включает `CONFIG_HOME`. QSettings и `dev.env` не включаются.

## 9. Cross-boundary дефекты

| ID | Граница | Симптом |
|---|---|---|
| AUDIT-001 | voice runtime ↔ ChatStore | voice turn не сохраняется |
| AUDIT-004 | chat ↔ voice context | половина истории не видна |
| AUDIT-005 | backend voice ↔ JS UI | строки не появляются |
| AUDIT-006 | voice session ↔ UI chat switch | ответ в старом чате |
| AUDIT-007 | provider ↔ LLM cache ↔ `/chat` | фиктивный ответ 5 минут |
| AUDIT-008 | agent ↔ `/chat` ↔ runtime | нет terminal event |
| AUDIT-009 | backend retry ↔ UI timeout | поздний ответ/зависание |
| AUDIT-013 | JS ↔ bridge slot | download AttachmentError |
| AUDIT-014 | sidebar ↔ composer | mic disabled desync |
| AUDIT-019 | account DB ↔ DPAPI file | потеря login |
| AUDIT-022 | backup ↔ config/QSettings | неполный backup |
| AUDIT-023 | launcher ↔ `/health` | второй backend |
| AUDIT-032 | voice ↔ sidebar state | recents/unread не обновляются |

## 9.1 Provenance boundary (build/install)

- Installed UI `adf97b2e...` / backend `fa74b4a8...` не совпадают с `dist`,
  `dist_final`, `dist_install_final`.
- Build log AR-DEV-01.3 ссылается на `dist_regression`; каталог отсутствует.
- Installer I1 `971bf102...`; I2 `3d9b3bca...` ×3; I3 `1b0d3a3c...` (0.1.0).
- Следствие: нельзя доказать, что установленный build соответствует HEAD;
  `/health` не отдаёт build id. Детали:
  [`JARVIS_INSTALLER_INVENTORY.md`](JARVIS_INSTALLER_INVENTORY.md).

## 10. Что проверено и чем

- **PASS:** все frontend endpoints существуют в live OpenAPI; success payload
  `/chat` и `/chat/sessions` совпадает с caller'ами; `/health` 200; voice model
  registry доступен.
- **PARTIAL:** runtime event schema; voice status; settings models.
- **NOT TESTED:** live WS, real provider disconnect, frozen UI end-to-end,
  установленный EXE после текущего source.
