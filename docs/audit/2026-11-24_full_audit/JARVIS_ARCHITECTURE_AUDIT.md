# JARVIS — Architecture Audit (независимый повторный аудит)

Дата: 2026-11-24 (MSK). Режим: **read-only**. Аудит начат заново с этапа 1 по просьбе владельца.
Предыдущие отчёты в `docs/audit/*.md` (22.11) не использовались как источник истины; совпадения
отмечены ссылками `AUDIT-xxx` только для сверки.

## 0. Preflight (зафиксированное состояние)

| Параметр | Значение |
|---|---|
| Ветка / HEAD | `master` @ `a3608c818968a25aa9d25fd0d578ab6806db6e91` |
| Относительно origin | ahead 6, behind 0 |
| Staged / stash | нет / пусто |
| Unstaged (tracked) | 14 файлов, +591/−74 (voice persistence, chat, navigation, backup, тесты) — последнее изменение 22.11 14:51 |
| Untracked | `1` (лог launcher), `backend/tests/test_backup_agent_config.py`, `backend/tests/test_voice_persistence_phase31.py`, `frontend/tests/test_voice_phase31_contracts.py`, `docs/architecture/audits/AR_DEV_01_3_FINAL_ACCEPTANCE_REPORT.md`, `docs/audit/` |
| Запущенные процессы Jarvis | **нет** (порт 8000 свободен, `JarvisAssistant.exe`/`main.py` не запущены) |
| Установленная версия | **отсутствует** (нет `%LOCALAPPDATA%\Programs\Jarvis*`, нет записи Uninstall в HKCU). QSettings `HKCU\Software\Jarvis` существует |
| Объём кода | 1293 tracked-файлов; ~42 тыс. строк Python вне тестов; 69 тестовых модулей |

Git-состояние в ходе аудита не менялось.

## 1. Карта процессов и слоёв

```
frontend/launch_jarvis.py  (launcher, QLockFile %LOCALAPPDATA%\Jarvis Assist\jarvis.lock)
   ├─ если :8000 отвечает /health и /voice/models содержит jarvis/fish_* → ПЕРЕИСПОЛЬЗУЕТ чужой backend
   └─ иначе Popen(sys.executable backend/main.py)  | frozen: backend_runtime\JarvisBackend.exe
frontend/jarvis_ui.py: JarvisUI(QWidget + 10 mixin-контроллеров из frontend/features/*)
   ├─ HTTP: app/network.py (requests в Python-потоках, Qt-сигналы обратно)
   ├─ QWebEngine chat: assets/CHAT/chat.html  (fetch /api/messages, /chat/messages/*, DELETE /api/messages/{id})
   └─ RuntimeDeltaWorker: опрос GET /runtime/events каждые ~80 мс (псевдо-streaming)
backend/main.py (FastAPI, uvicorn 127.0.0.1:API_PORT)
   ├─ routers: settings, system(/health), voice, chat_sessions, chat_messages, devices(backup),
   │           runtime, app_server(JSON-RPC/WS), knowledge(49 маршрутов), hardware, chat
   ├─ MessageBus (asyncio.Queue на агента) + 16 агентов, каждый — ОДИН последовательный цикл
   │     main ← critic ← executor ← {social, game_coach, file, network, web, vision, memory, ...} ← planner
   ├─ services/: ChatStore (SQLite WAL, глобальный RLock), llm_service + provider_adapters,
   │     voice_runtime (потоки: capture, conversation, TTS-queue), knowledge_search_service,
   │     sysadmin/file_operation (подтверждения), app_server, runtime_service (кольцо 256 событий)
   └─ BackupAgent: каждые 6 ч копирует chroma/facts/uploads/STATE_DB/CONFIG_HOME → dir + zip
backend/account_server/  — отдельный сервис (PostgreSQL/alembic), локальным backend не поднимается
core/jarvis_api.py — второй, легаси FastAPI-app на том же порту 8000 (не используется)
```

## 2. Backend

- **Композиция**: всё создаётся на уровне модуля `main.py` при импорте (ChatStore, 15 сервисов, 16 агентов).
  Импорт `config.py` имеет побочные эффекты: `load_dotenv(backend/dev.env)`, `CONFIG_HOME.mkdir`,
  миграция legacy `.env` (только frozen) — поэтому импорт backend в тестах пишет в реальные каталоги,
  если не переопределить `JARVIS_CONFIG_HOME/JARVIS_DATA_HOME/LOCALAPPDATA`.
- **Хранилища (source-режим)**: `backend/data/jarvis_state.sqlite3` (чат, 155 КБ, изм. 22.11 21:15),
  `backend/data/jarvis.sqlite3` (март), `backend/data/account_system/account_state.sqlite3` + `credentials.dpapi`.
  Runtime-конфиг: `backend/config/.env` (866 байт, изм. 22.11 21:09) + открытый `env.pre-freellmapi-20261119.bak`.
  Frozen-режим: `%LOCALAPPDATA%\Jarvis Assistant\{data,config}` — **каталога нет**.
- **Агентный конвейер текстового чата**: `/chat` → ChatStore(user) → `bus.send("planner")` → executor →
  social/game_coach/… (LLM stream → `message.delta` в runtime-кольцо) → executor → critic
  (для «длинных» не-командных запросов **второй LLM-проход**, переписывающий ответ) → main → `future`
  → ChatStore(assistant) → HTTP-ответ. Таймаута у `await future` нет.
- **Голос**: `/voice/start` (widget без chat_id ⇒ новая сессия «Голосовой разговор») → VoiceSessionManager
  (один владелец, in-memory) → VoiceRuntime: Vosk+Silero (по умолчанию) или faster-whisper, своя
  маршрутизация (dictation, telegram, окна, приложения, smalltalk WAV, news WAV, команды, Knowledge/LLM),
  запись в ChatStore с идемпотентными id `voice:{turn}:user|assistant` (изменения 22.11, не закоммичены).
- **LLM**: `llm_service` + `provider_adapters` (Ollama по умолчанию `qwen3:8b`, OpenAI-compatible, DeepSeek,
  FreeLLMAPI). Retry 2 (+backoff) × timeout 45 с для non-stream; stream — без retry, в отдельном потоке
  без возможности отмены.
- **Knowledge**: `KnowledgeSearchService` — фасад над `voice_responses`/`offline_knowledge`/`knowledge3`;
  используется **только голосом**. Текстовый чат намеренно в обход (комментарий в `chat.py`).

## 3. Frontend

- `JarvisUI` = QWidget + mixin'ы: Chat (controller/sessions/bridge/widgets/dialogs), Voice (controller,
  dictation, status_client), Navigation, Weather, Hud, Game, Iron, Settings, Window, Assistant.
  Mixin'ы опираются на глобальные имена модуля; после модуляризации JAR-ARCH-02 (c79c214) часть
  глобалов осталась в `jarvis_ui.py` → NameError-регрессии (часть исправлена в b421d86, 2 остаются — см. реестр).
- Сеть: `_run_network_operation` → worker в потоке → сигналы QueuedConnection; `chat-send` таймаут 60 с.
- Чат-рендер: QWebEngine HTML (~3000 строк HTML+JS), локальный файл с `LocalContentCanAccessRemoteUrls=True`,
  собственный polling `/api/messages?after_id=` + отдельный Python-polling `/runtime/events`.
- GAME: отдельная сессия с mode=`game`, отправка через тот же `/chat`; «Trainer» = GameCoachAgent (LLM-чат,
  без телеметрии/интеграции с игрой). Библиотека игр — разбор локальных каталогов/Steam.
- **Knowledge Library UI отсутствует**: ни один из 49 маршрутов `/knowledge|/mentor|/coding` (router knowledge.py) не вызывается из UI.
- Settings → `/settings/llm*` (provider, модели, тест), `/hardware/settings`, `/voice/model`; Account → `account_ui.py`
  напрямую импортирует backend-пакет `account.*` (не через HTTP).

## 4. Интеграционные цепочки (фактическое состояние)

| Цепочка | Начало | Где хранится | Возврат результата | Разрывы / риски |
|---|---|---|---|---|
| UI → API → Service → DB → UI | `send_command` (`features/chat/controller.py`) | ChatStore SQLite | HTTP-ответ `/chat` + polling | нет таймаута на backend; 60 с на клиенте (A24-005/006) |
| Chat → Provider → Streaming → ChatStore | social_agent `chat_stream` | только финальный ответ | `message.delta` через кольцо 256 + опрос 12 req/s | O(n²) трафик, отмена не останавливает генерацию, critic переписывает (A24-008/009/010) |
| Mic → STT → VoiceRuntime → ChatStore | `/voice/start` | ChatStore `source=voice` | `/voice/status` + chat polling | widget-старт создаёт новый чат; ответы на ошибках не сохраняются (A24-011/012) |
| VoiceRuntime → Voice Response → Chat UI | conversation-поток | ChatStore | polling `/api/messages` | работает при открытом чате (фикс 22.11 не закоммичен) |
| Settings → Config → Backend → Provider | Settings AI | `backend/config/.env` | `/settings/llm` | текущий `.env` не зарезервирован (A24-034); `.env` читается `llm_service` напрямую (`llm_service.py:63`), но в `os.environ` при старте не загружается — сервисы на `os.getenv` его не видят (AUDIT-020) |
| Account → Auth → Sessions → Devices | `account_ui.py` | account_state.sqlite3 + DPAPI | прямой вызов Python | auth-сервер (`account_server`) не развёрнут; `/auth/*` локально не существуют |
| Backup → DB → Config → Restore | BackupAgent / `/backups/run` | `backend/backups/<ts>{,.zip}` | путь к zip | WAL без sidecar, нет restore, нет QSettings, нет ротации (A24-013) |
| GAME UI → API → Trainer → Response | `_send_game_message` | ChatStore (game-сессия) | `/chat` | общий последовательный конвейер с чатом; Trainer = LLM без игровой интеграции |
| Knowledge UI → Backend → Index → Search | — | data/knowledge3, voice_responses | — | **UI нет**; 49 маршрутов без потребителя (A24-018) |

## 5. Сборка и выпуск

- PyInstaller: `JarvisAssistant.spec`, `JarvisAssistantFinal.spec`, `JarvisBackend.spec`, `JarvisTrayTest.spec`
  (4 спецификации в корне + `packaging/`); Inno Setup в `packaging/`.
- Артефакты в репозитории (игнорируемые): `build/`, `dist/`, `dist_final/`, `dist_install_final/`.
  Актуальный установщик `dist/Jarvis-Assistant-Setup.exe` (22.11 00:30) **старше** незакоммиченных
  правок (22.11 14:51) и не привязан к commit/build-id.
- `/health` не возвращает версию/commit/data-home → launcher не может отличить свой backend от чужого.
