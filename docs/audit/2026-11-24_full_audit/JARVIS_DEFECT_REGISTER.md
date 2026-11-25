# JARVIS — Defect Register (повторный аудит 2026-11-24)

Базовое состояние: `master` @ `a3608c8` + 14 незакоммиченных файлов (worktree). Код не изменялся.
Нумерация `A24-xxx`; в колонке «Связь» — соответствие прежнему реестру `docs/audit/JARVIS_DEFECT_REGISTER.md` (22.11).

**Типы:** CONFIRMED — подтверждённый баг (воспроизведён или доказан кодом/артефактом) · POTENTIAL — потенциальный баг ·
ARCH — архитектурный риск · DEBT — технический долг · UNVERIFIED — не удалось проверить.

## Методы проверки (выполнены в рамках этого аудита)

- pyright 1.1.414 (конфиг проекта): 353 файла, 1180 errors / 79 warnings; ~815 — шум от `from PySide6.* import *` в mixin'ах.
- Собственный AST-анализ 354 tracked `.py`: 2 SyntaxError, 3 bare `except`, 61 `except: pass`, 78 star-import, 387 неиспользуемых импортов.
- Поиск неопределённых `self.*` в frontend-mixin'ах: 0 реально отсутствующих атрибутов (только Qt-API).
- Тесты в изолированной копии репозитория (temp-каталог, `LOCALAPPDATA/APPDATA/JARVIS_*` перенаправлены, `QT_QPA_PLATFORM=offscreen`):
  backend **270/282 OK** (12 падений — отсутствуют неотслеживаемые ассеты: WAV-кэш, Bible-manifest, Vosk-модель);
  frontend по модулям **208/209 OK** (1 падение — нет `voice_engine/model_small`). `test_tray`: 12/12 OK, access violation не воспроизведён.
- Поведенческое воспроизведение A24-001 и A24-002 скриптом в изолированной копии.
- Сопоставление 115 маршрутов API с потребителями во frontend/HTML/JS/тестах.

## Сводка

| ID | P | Тип | Компонент | Кратко | Связь |
|---|---|---|---|---|---|
| A24-001 | P1 | CONFIRMED | Chat sessions UI | Контекстное меню чата (закрепить/переименовать/удалить) падает `NameError: BASE_DIR` | новое |
| A24-002 | P2 | CONFIRMED | Chat controller | Обработчик ошибки отмены падает `NameError: _ui_trace` | новое |
| A24-003 | P1 | CONFIRMED | Dictation | В `HEAD` кнопка микрофона в composer падает `NameError: Path/BASE_DIR`; фикс только в worktree | AUDIT-011 |
| A24-004 | P1 | ARCH | Launcher | Переиспользуется любой «здоровый» backend на :8000; `/health` без версии/data-home | AUDIT-012/023 |
| A24-005 | P1 | CONFIRMED | Chat/LLM | Клиентский таймаут 60 с < бюджет backend (45 с×3 + backoff + critic) | AUDIT-009 |
| A24-006 | P1 | CONFIRMED | Agents | Исключение в агенте не завершает `future` — `/chat` висит без ответа | AUDIT-008 |
| A24-007 | P1 | ARCH | MessageBus | Каждый агент обрабатывает сообщения строго последовательно — все чаты и GAME в одной очереди | новое |
| A24-008 | P2 | CONFIRMED | Critic | Второй LLM-проход переписывает уже показанный streamed-ответ, удваивает время | новое |
| A24-009 | P2 | ARCH | Streaming | «Streaming» = HTTP-опрос 12 req/s, каждая дельта несёт весь текст (O(n²)), кольцо 256 | частично AUDIT-040 |
| A24-010 | P2 | CONFIRMED | LLM stream | Отмена хода не останавливает генерацию у провайдера (поток не отменяется) | новое |
| A24-011 | P2 | CONFIRMED | Voice API | `/voice/start` из виджета каждый раз создаёт новый чат и создаёт его даже при ответе 409 | новое |
| A24-012 | P2 | CONFIRMED | Voice persistence | При ошибке/непонятой команде голосовой ход сохраняется без ответа ассистента | остаток AUDIT-001 |
| A24-013 | P1 | CONFIRMED | Backup | WAL-БД без `-wal`, нет restore, нет QSettings, нет ротации, dir+zip дублируются | AUDIT-002/003/021/022 |
| A24-014 | P2 | UNVERIFIED | Web chat / CORS | `DELETE /api/messages/{id}` из chat.html отклоняется preflight при текущем CORS | новое |
| A24-015 | P3 | POTENTIAL | Executor | Вызов несуществующего `_build_permission` (ветка пока недостижима) | новое |
| A24-016 | P2 | CONFIRMED | Memory | MemoryAgent передаёт dict в `store_fact(str)`; извлечение фактов никем не вызывается | новое |
| A24-017 | P3 | CONFIRMED | Vision | Импорт несуществующего `services.awesome_chat` — AI-vision всегда выключен; `mkdir` по CWD при импорте | новое |
| A24-018 | P1 | ARCH | Knowledge | 49 маршрутов Knowledge/Mentor/Coding/DAW/Mixing без UI; Knowledge Library UI отсутствует | новое |
| A24-019 | P2 | DEBT | Unconnected modules | wakeword_engine, mode_coordinator, import_preview_service, state_store и др. не подключены | AUDIT-033 (расширено) |
| A24-020 | P3 | DEBT | core | `core/jarvis_api.py` — второе FastAPI-приложение на порту 8000 | новое |
| A24-021 | P3 | CONFIRMED | knowledge3 | 2 генератора не компилируются (SyntaxError) | AUDIT-034 |
| A24-022 | P2 | DEBT | Tests | Тесты не герметичны и проверяют текст исходника; A24-001/002 тестами не ловятся | AUDIT-035/036 |
| A24-023 | P1 | CONFIRMED | Release | Установщик старше worktree, не привязан к commit; установленной версии сейчас нет | AUDIT-012 |
| A24-024 | P2 | CONFIRMED | Frozen runtime | История `launcher_crash.log` (21–22.11): массовые NameError в frozen-сборках после модуляризации | новое (исторически) |
| A24-025 | P3 | ARCH | ChatStore | Синхронный SQLite под глобальным RLock из async-обработчиков; соединения не закрываются явно | частично AUDIT-038 |
| A24-026 | P2 | CONFIRMED | Chat UI | Отправка во время генерации молча игнорируется (один in-flight на всё окно) | AUDIT-010 |
| A24-027 | P3 | DEBT | Code quality | 78 star-import, 387 неисп. импортов, 61 `except: pass`, print вместо logging | новое |
| A24-028 | P1 | ARCH | Process | 14 файлов исправлений (+591/−74) не закоммичены; HEAD ≠ рабочая версия | AUDIT-011 |
| A24-029 | P3 | POTENTIAL | Account | `GoogleLoopbackOAuthClient.authenticate() -> str`, фактически возвращает `GoogleAuthorization` | новое |
| A24-030 | P3 | POTENTIAL | App server | `_turn_runner` может быть `None` при вызове (`app_server.py:142`) | новое |
| A24-031 | P3 | POTENTIAL | Backup API | `/backups/run` без защиты от параллельного запуска; клиентский таймаут 30 с | новое |
| A24-032 | P2 | UNVERIFIED | Stability | `0xC0000005` в Tray-тестах: offscreen 12/12 OK; нативная платформа не запускалась | AUDIT-015 |
| A24-033 | P3 | UNVERIFIED | UI | «Окно меняет цвет при генерации» — в коде меняется только 9×9 статус-точка | — |
| A24-034 | P2 | CONFIRMED | Config / Backup | ~~`.env` отсутствует~~ (ложная находка отозвана); текущий `backend/config/.env` изменён после последнего бэкапа и не зарезервирован | новое |
| A24-035 | P2 | POTENTIAL | Voice threads | `stop()` ждёт поток 3 с и обнуляет ссылку — при зависшем потоке `start()` запустит второй захват микрофона | частично AUDIT-014 |

Итого 35 записей: P1 — 10, P2 — 15, P3 — 10 (A24-034 переклассифицирована после перепроверки). P0 (потеря данных/неработоспособность ядра) в текущем worktree не выявлено.

---

## Подробности

### A24-001 — Контекстное меню чата падает (P1, CONFIRMED, регрессия JAR-ARCH-02)
- **Файл:** `frontend/features/chat/sessions.py:51-53` (`chat_menu`); вызовы: `frontend/pages/shell.py:153-154,184-185` (ПКМ), `sessions.py:395` (кнопка «⋯»).
- **Причина:** `BASE_DIR` не импортирован в модуль после переноса кода из `jarvis_ui.py` (коммит c79c214). В соседних `widgets.py`/`bridge.py` есть `from app.paths import BASE_DIR`.
- **Доказательство:** pyright `reportUndefinedVariable` ×3; скрипт в изолированной копии: `chat_menu: NameError name 'BASE_DIR' is not defined`.
- **Последствия:** закрепление, переименование и удаление чатов из списка недоступны (исключение в Qt-слоте, меню не появляется).
- **Рекомендация:** `from app.paths import BASE_DIR` + поведенческий тест вызова `chat_menu`.

### A24-002 — `cancel_failed` падает (P2, CONFIRMED)
- **Файл:** `frontend/features/chat/controller.py:175`. `_ui_trace` не импортирован (проверено: атрибута нет в модуле).
- **Последствия:** если `/chat/cancel/{turn_id}` не удался, вместо красного статуса «Не удалось остановить ответ» — NameError.
- **Рекомендация:** `from app.diagnostics import ui_trace as _ui_trace`.

### A24-003 — Dictation в HEAD (P1, CONFIRMED)
- `git show HEAD:frontend/features/voice/controller.py:348` — `Path(BASE_DIR)` без импортов `Path` и `BASE_DIR`. В worktree исправлено (`_dictation_model_path`), не закоммичено. Исторически подтверждено `launcher_crash.log`: `NameError: name 'Path' is not defined … toggle_voice_from_composer` (10 раз).

### A24-004 — Launcher переиспользует чужой backend (P1, ARCH) — известная проблема №14
- **Файл:** `frontend/launch_jarvis.py:187-197`; критерий «свой» — только наличие моделей `jarvis/fish_jarvis/fish_dean` в `/voice/models`.
- **Доказательство (live, 21.11):** порт 8000 держал `C:\Python314\python.exe backend\main.py` (системный Python 3.14, не `jarvis_env` 3.11), одновременно работал установленный `JarvisAssistant.exe`; каталог frozen-данных содержал только `account_state.sqlite3` — т.е. установленный UI работал с dev-backend и dev-данными. `/health` (`api/routers/system.py`) не возвращает версию/commit/data-home.
- **Рекомендация:** `/health` → `{build_id, commit, frozen, data_home, pid}`; launcher сверяет и при несовпадении отказывается с понятным сообщением.

### A24-005 — Таймауты (P1, CONFIRMED) — известная проблема №8/9
- `frontend/app/network.py:96` `timeout=60` на `POST /chat`, ответ приходит только целиком.
- Backend: `llm_service.py:164,169` 45 с × (2 retry + 1) + backoff; `critic_agent.py:46` — ещё один полный LLM-вызов; `chat.py:296` `await future` без таймаута.
- **Последствия:** при долгой генерации UI показывает «Ошибка ответа», а backend позже сохраняет ответ — он «появляется потом» через polling.

### A24-006 — Нет terminal event при сбое агента (P1, CONFIRMED)
- `core/agent_base.py:73-83`: исключение в `handle_message` только печатается; `MainAgent.pending[msg_id]` не завершается; `chat.py:296` ждёт вечно; `turn.completed/failed` не публикуется → `RuntimeDeltaWorker` опрашивает до остановки.

### A24-007 — Последовательный конвейер агентов (P1, ARCH) — проблемы №7, №9, №10
- `core/agent_base.py:73-80`: `await self.handle_message(message)` внутри единственного цикла агента. Пока social/game_coach ждёт LLM, следующий запрос любого чата (в т.ч. GAME) стоит в очереди. При переключении чатов во время генерации второй чат ждёт окончания первого.
- **Рекомендация:** обработка сообщения в отдельной задаче с ограничением параллелизма по chat_id.

### A24-008 — Critic переписывает ответ (P2, CONFIRMED) — проблема №6/9
- `agents/critic_agent.py:40-70`: если запрос > 120 символов и без «командных» слов, выполняется второй `llm_service.chat`, результат заменяет текст. Пользователь видит один текст в streaming, затем другой финальный; время ответа удваивается.

### A24-009 — Псевдо-streaming через опрос (P2, ARCH) — проблема №8
- `frontend/features/chat/runtime_delta.py:39-88`: новый `requests.get` (без Session/keep-alive) каждые ~80 мс, `timeout=0.7`.
- `agents/social_agent.py:56-66`: каждое событие `message.delta` содержит `accumulated` (весь текст) → объём ответа ~ N²; `services/runtime_service.py:251-252` — общий deque на 256 событий для всех источников: при длинном ответе/параллельных ходах старые события вытесняются (terminal event может быть потерян, см. AUDIT-040).
- **Рекомендация:** SSE/WebSocket с монотонным sequence и дельтами.

### A24-010 — Отмена не останавливает генерацию (P2, CONFIRMED)
- `services/llm_service.py:319-338`: `produce()` крутится в `asyncio.to_thread`; `task.cancel()` не прерывает поток — провайдер продолжает генерировать, нагружая GPU/CPU, очередь растёт без потребителя.

### A24-011 — `/voice/start` плодит чаты (P2, CONFIRMED) — проблема №2
- `api/routers/voice.py:40-53`: при `source=widget` без `chat_id` создаётся сессия «Голосовой разговор» **до** проверки активной сессии; при 409 чат остаётся пустым. Каждый запуск из виджета — новый чат, а не активный диалог.

### A24-012 — Голосовой ход без ответа (P2, CONFIRMED) — проблема №1
- `services/voice_runtime.py:424-446`: ответ сохраняется только если `not self._last_error`; в ветках `command_action_missing`, `command: …`, `confirmation: …` (`~1320-1332`) пользователь слышит WAV-ответ, но в ChatStore остаётся только реплика пользователя. Ответы, озвученные WAV с латинским/служебным именем (`ack_*`, `news_*`, `model*`), текстом не сохраняются (`_assistant_text_from_last_response`, 401-422).

### A24-013 — Backup (P1, CONFIRMED) — проблема №12
- `agents/backup_agent.py:30-38` + `utils/tooling.py:60-77`: `STATE_DB_PATH` копируется `shutil.copy2` (WAL-режим `chat_store.py:81` → свежие транзакции в `-wal` теряются); целостность не проверяется; restore-маршрута/кода нет (поиск `restore` в agents/services/api пуст); staging-каталог не удаляется (в `backend/backups` лежат и каталоги, и zip одинакового содержания); ротации нет (каждые 6 ч); QSettings (`HKCU\Software\Jarvis`) и `dev.env` не входят; `CONFIG_HOME` (.env с ключами) добавлен в незашифрованный zip (worktree).
- `backup_agent.py:70-77`: таймер `asyncio.sleep(6 ч)` стартует заново при каждом запуске backend → при сессиях короче 6 ч автоматический backup **никогда не выполняется**. Факт: последний авто-backup — 22.11 04:55, хотя БД менялась 22.11 21:15 (+7 сессий, +24 сообщения не зарезервированы ничем).
- Факт уникальности: снимки `backend/backups/2026-11-1x` и `phase4_baseline_20261115_204813` содержат 5+9 сессий / 56+74 сообщения и 168.7 MiB `chat-media`, которых **нет** в текущей БД и в полной копии — история частично утрачена из живых данных и сохранилась только там (подробно — `JARVIS_BACKUP_INVENTORY.md`).

### A24-014 — DELETE из веб-чата и CORS (P2, UNVERIFIED)
- `frontend/assets/CHAT/chat.html:2015` `fetch(..., {method:'DELETE'})`; `backend/main.py:106` `allow_methods=["GET","POST","OPTIONS"]`.
- Воспроизведено на эквивалентной конфигурации Starlette: preflight `OPTIONS` + `Access-Control-Request-Method: DELETE` → **400 Disallowed CORS method** (для Origin `file://` и `null`). Реальное поведение зависит от того, обходит ли QtWebEngine CORS при `LocalContentCanAccessRemoteUrls=True` — live не проверено.

### A24-015 — `_build_permission` (P3, POTENTIAL)
- `agents/executor_agent.py:251` вызывает несуществующий метод; планировщик нигде не ставит `requires_permission` → ветка мёртвая, но станет AttributeError при включении.

### A24-016 — Память фактов не подключена и сломана (P2, CONFIRMED)
- `agents/memory_agent.py:33` → `store_fact({...})`; `services/storage_service.py:61-63` ожидает `str` и вызывает `.strip()` → AttributeError. Сообщение `extract_facts` никто не отправляет (поиск по backend) → функция «запоминания фактов» фактически отключена.

### A24-017 — VisionAgent (P3, CONFIRMED)
- `agents/vision_agent.py:15` импорт `services.awesome_chat` (файла нет; есть `module/awesome_chat.py`, требующий `diffusers`, не установлен) → `AI_VISION_AVAILABLE=False` всегда. `vision_agent.py:22-23` создаёт `workspace` относительно текущего каталога при импорте.

### A24-018 — Knowledge Library не подключена к UI (P1, ARCH)
- 49 маршрутов `api/routers/knowledge.py` (+ `/voice/library`, `/voice/knowledge`, `/commands/*`, `/runtime/providers|context`, `/app-server/*`) — 58 локальных маршрутов без единого вызова из `frontend/` (py/html/js); есть только тесты. Текстовый чат осознанно не использует Knowledge (`chat.py`, комментарий перед `bus.send`). Музыка/DAW/микширование/наставники/песочница кода доступны только через API.
- **Решение владельца (24.11):** Knowledge Library — это `data/Bible` (2.1 GiB: 5 667 WAV, каталоги, индекс), её нужно развивать, и Jarvis должен искать в ней ответы. Значит, это **недостающая функция (P1)**. Почему отключена: в `/chat` стоит явное решение (`api/routers/chat.py:273-275`, комментарий «текстовый чат намеренно ограничен командами и моделью; Knowledge 3.0 остаётся голосу»), а UI библиотеки не создавался. `KnowledgeSearchService` уже читает `data/Bible/index/catalog.json` и `physical_manifest.json` и работает в голосовом режиме. Путь подключения: вызов `knowledge_search_service.answer()` в `/chat` с порогом уверенности и передачей найденных карточек модели как контекста + раздел UI на существующих `/knowledge/*`.

### A24-019 — Неподключённые модули (P2, DEBT)
Ни одного импорта из рабочего кода (проверено `git grep` по `import/from`, `.spec`, строковым импортам):
`backend/voice_engine/wakeword_engine.py` (wake-word движок; wake реализован фразой в VoiceRuntime), `backend/account/application/mode_coordinator.py`, `backend/account/application/import_preview_service.py`, `backend/account/ports/{credential_store,mapping_store,outbox_store}.py`, `backend/core/modes.py`, `backend/services/state_store.py`, `backend/services/ollama_task_contract.py`, `backend/tools.py`, `backend/module/{authenticator,models_server,project_manager,token_utils,awesome_chat}.py` (зависимости `mediapipe/diffusers/tiktoken` не установлены), `core/jarvis_api.py`. CLI-генераторы `voice_engine/*generate*/repair*/seed*` — утилиты, не дефект.

### A24-020 — `core/jarvis_api.py` (P3, DEBT)
- Отдельное `FastAPI()` с `/command`, `uvicorn.run(port=8000)` — при запуске конфликтует с основным backend. Не используется.

### A24-021 — Генераторы knowledge3 (P3, CONFIRMED)
- `backend/knowledge3/generate_audio_cards.py:76`, `generate_programming_audio.py:34` — IndentationError; `python -m compileall backend` из AGENTS.md падает.

### A24-022 — Тесты (P2, DEBT)
- 12 backend-тестов и 1 frontend-тест зависят от неотслеживаемых файлов (WAV-кэш, `model_small`, Bible-manifest) → на чистом клоне падают.
- Ни один тест не вызывает `chat_menu` и `cancel_failed`; многие «contract»-тесты проверяют строки исходника (`assertIn('...', SOURCE)`), поэтому A24-001/002 прошли зелёными.
- Frontend-тесты требуют `PYTHONPATH=.;frontend;backend` (не задокументировано в AGENTS.md).

### A24-023 — Release / frozen (P1, CONFIRMED) — проблема №13
- `dist/Jarvis-Assistant-Setup.exe` 839 335 591 байт, 22.11 00:30; последние правки worktree 22.11 14:51 → установщик не содержит текущих исправлений. Commit/build-id в сборке нет; сборка из грязного дерева.
- На 21.11 были **две** установки: `%LOCALAPPDATA%\Programs\Jarvis` (без записи Uninstall — осиротевшая) и `...\Programs\Jarvis Assistant` (0.2.0). Сейчас обе удалены; установленной версии нет.

### A24-024 — Исторические сбои frozen-сборок (P2, CONFIRMED, historical)
- `%LOCALAPPDATA%\Jarvis Assist\launcher_crash.log` (читался 21–22.11, сейчас каталога нет): 1636× `NameError: QRadialGradient` (`jarvis_hud.py:587`), 85× `time` (`features/voice/controller.py:287`), 28× `FloatingWeatherWidget`, 18× `json`, 12× `uuid` (`sessions.py`), 18× `re` (GAME), 10× `Path` (dictation), `self` в `settings/sections/ai.py:269`, `AttributeError: video_source_combo`. В текущем исходнике эти конкретные имена исправлены (pyright их не видит), но это доказывает, что frozen-сборки выпускались без smoke-проверки UI.

### A24-025 — ChatStore в event loop (P3, ARCH)
- `api/routers/chat.py` (async) вызывает синхронный `ChatStore` под `threading.RLock` (`chat_store.py:45`), который параллельно держат голосовые потоки → блокировка event loop. `with self._connect() as conn` не закрывает соединение (только commit).

### A24-026 — Отправка во время генерации (P2, CONFIRMED) — проблема №7
- `features/chat/controller.py:52`: при `_chat_request_in_flight` метод молча возвращается; флаг общий для всех чатов окна.

### A24-027 — Качество кода (P3, DEBT)
- 78 `from PySide6.* import *` (frontend), 387 неиспользуемых импортов (35 в `jarvis_ui.py`), 61 `except …: pass` (в т.ч. `voice_runtime.py` ×6, `jarvis_hud.py` ×4, `launch_jarvis.py` ×4), 3 bare `except` (`module/project_manager.py:224,249`, `jarvis_hud.py:229`), `print` вместо logging (main/agents/voice_engine). Дубли тел функций: `computer_control.py:233/240` (`open_settings`/`open_system_settings`), `features/hud/buttons.py:26/160` (`_animate_panel_state` дважды — второе определение перекрывает первое).

### A24-028 — Незакоммиченная рабочая версия (P1, ARCH)
- 14 изменённых + 3 новых тестовых файла. HEAD содержит A24-003; любой `git checkout`/сборка из HEAD вернёт регрессии. Предыдущий аудит (22.11) поставил статус HOLD.

### A24-029..031 (P3, POTENTIAL)
- `account/application/google_oauth.py:97/148` — аннотация `-> str`, возвращается dataclass (`account_coordinator.py:86` передаёт дальше; runtime-ошибки не найдено).
- `services/app_server.py:142` — `self._turn_runner` может быть `None`, если RPC придёт до `set_turn_runner` (в `main.py` ставится после include_router).
- `api/routers/devices.py:17-24` — нет блокировки повторного backup; две операции в одну секунду пишут в один каталог (`dirs_exist_ok=True`).

### A24-032 — 0xC0000005 (P2, UNVERIFIED) — проблема №11
- Offscreen: `test_tray` 12/12 OK, весь frontend по модулям без падений. Нативная платформа (реальный трей) не запускалась, чтобы не трогать рабочий стол; прежний отчёт фиксировал падение при общем discovery.

### A24-033 — «Окно меняет цвет» (P3, UNVERIFIED) — проблема №5
- `_set_chat_status_override` меняет только статус-точку; смены accent/палитры при генерации в коде не найдено. Нужна запись экрана.

### A24-034 — ~~Отсутствует runtime-конфиг~~ → WITHDRAWN, заменено: конфиг не зарезервирован (P2, CONFIRMED)
- Первичная проверка (`ls` без `-a`) ошибочно показала отсутствие файла. Перепроверено: `backend/config/.env` **существует** (866 байт, изменён 22.11 21:09). Ложная находка отозвана.
- Остаётся реальная проблема: последняя полная копия (B-1, 22.11 02:45) содержит версию `.env` размером 853 байта; текущая версия (изменена позже) **не зарезервирована**. Также рядом лежит открытый `backend/config/env.pre-freellmapi-20261119.bak` (815 байт) и `backend/account_server/.env` (941 байт). Содержимое не читалось.

### A24-035 — Двойной захват микрофона (P2, POTENTIAL) — проблема №3
- `voice_runtime.py` `stop()`: `thread.join(timeout=3)` и `self._thread = None` даже если поток жив; следующий `start()` создаёт новый поток захвата → два потока на одном устройстве. Плюс в UI composer-диктовка (Vosk, `features/voice/dictation.py`) и Voice Chat открывают микрофон независимо — взаимного запрета на уровне backend нет.

## Известные проблемы 1–14 — итог проверки

| № | Проблема | Вердикт | Доказательства |
|---|---|---|---|
| 1 | Голос не всегда в ChatStore | **Частично исправлено (worktree)**; остаются ответы на ошибках | A24-012 |
| 2 | Voice Chat не в активный диалог | **Подтверждено для виджета**: новый чат на каждый старт | A24-011 |
| 3 | Микрофон vs Voice Chat | **Потенциально**: нет взаимного запрета, риск второго потока | A24-035 |
| 4 | Анимация записи | Не удалось проверить статически (нужен live) | — |
| 5 | Смена цвета окна | Не подтверждено | A24-033 |
| 6 | Ответ сверху → вниз | Механизм есть: удаление placeholder + append, critic-подмена | A24-008, AUDIT-016 |
| 7 | Переключение чатов при генерации | **Подтверждено**: общий in-flight, последовательный конвейер | A24-007, A24-026 |
| 8 | Streaming / восстановление | **Подтверждено**: опрос, кольцо 256, нет terminal event | A24-006, A24-009 |
| 9 | Скорость | **Подтверждено архитектурно**: critic ×2, последовательная очередь, O(n²) | A24-007/008/009 |
| 10 | GAME tabs / Trainer | Wiring есть, тесты 14/14 OK; Trainer = LLM без игровой интеграции; live не проверено | §3 архитектуры |
| 11 | 0xC0000005 Tray | Не воспроизведено (offscreen) | A24-032 |
| 12 | Backup `.env`/config/QSettings | **Подтверждено**: QSettings нет, `.env` — в незашифрованном zip | A24-013 |
| 13 | Source ↔ frozen ↔ installed | **Подтверждено**: сборка старше кода, нет build-id; сейчас не установлено | A24-023 |
| 14 | Старый backend / порт | **Подтверждено** (live 21.11) | A24-004 |
