# JARVIS — Defect Register (Audit Baseline)

Дата: 2026-11-22  
Базовый Git: `master` @ `a3608c8` + незакоммиченные изменения  
Статус: **AUDIT ONLY — код не исправлялся**  
Доказательства: чтение кода + запуск тестов + live OpenAPI + read-only проверки БД.
Runtime-repro каждого дефекта не выполнялся, если это указано явно.

## Сводка

Всего **42 ID**: **41 valid + 1 withdrawn** (AUDIT-042 — false positive,
проверено 2026-11-22). Из 41 valid: **36 фактически подтверждённых**
(код/файлы/байты/тесты) и **5 потенциальных рисков** (AUDIT-015, 016, 017,
030, 031). По приоритетам valid: **P0 — 1, P1 — 14, P2 — 17, P3 — 9**.
Контекст worktree/HEAD/installed — в §0.1.

| ID | Приоритет | Компонент | Проблема | Доказательство |
|---|---|---|---|---|
| AUDIT-001 | **P0** | Voice runtime / ChatStore | Голосовые turn'ы теряются или сохраняются наполовину | Код + тесты-пробелы |
| AUDIT-002 | P1 | Backup / SQLite | Backup копирует WAL-БД без sidecar и без integrity-check | Код + фактический архив |
| AUDIT-003 | P1 | Backup / restore | Нет restore; любой zip считается валидным | Код + OpenAPI |
| AUDIT-004 | P1 | Chat/Voice | Текст и голос читают взаимоисключающий контекст | Код |
| AUDIT-005 | P1 | Chat UI | Polling не запускается для открытого чата | Код |
| AUDIT-006 | P1 | Voice UI | Голосовая сессия не привязана к смене чата (sidebar START) | Код |
| AUDIT-007 | P1 | LLM | Ошибка провайдера кэшируется как фиктивный ответ на 300 с | Код |
| AUDIT-008 | P1 | `/chat` | Нет гарантированного terminal event при сбое агента | Код |
| AUDIT-009 | P1 | LLM / UI | Retry budget 141 с при клиентском timeout 60 с | Код |
| AUDIT-010 | P1 | Chat UI | Отправка во время генерации молча теряет текст | Код |
| AUDIT-011 | P1 | Dictation | В `HEAD` микрофон падает с `NameError`; фикс не закоммичен | `git show HEAD` |
| AUDIT-012 | P1 | Release | Установленный frozen build старше source; нет build id | Даты/хеши |
| AUDIT-013 | P1 | Chat bridge | `downloadAttachment` → `AttributeError` | Код |
| AUDIT-014 | P1 | Voice UI | Дублирование состояния voice chat; mic desync | Код |
| AUDIT-015 | P1 | Stability | Исторический `0xC0000005` не воспроизведён; lifetime-риски остаются | Тесты + код |
| AUDIT-016 | P2 | Chat renderer | Streaming-ответ удаляется и добавляется заново; scroll race | Код |
| AUDIT-017 | P2 | Chat controller | Отложенное завершение может закрыть чужой placeholder | Код |
| AUDIT-018 | P2 | Dictation | `_dictation_finished` без sender-check обнуляет новый worker | Код |
| AUDIT-019 | P2 | Account | Миграция копирует account DB без `credentials.dpapi` | Файлы |
| AUDIT-020 | P2 | Config | `CONFIG_HOME/.env` не загружается в env при старте | Код |
| AUDIT-021 | P2 | Backup | Staging-каталоги не удаляются; 988 MB | Факт |
| AUDIT-022 | P2 | Backup | Нет `dev.env`/QSettings; секреты в plaintext zip | Код |
| AUDIT-023 | P2 | Launcher | 1 s health probe vs 2.5 s health; второй backend | Код |
| AUDIT-024 | P2 | Lifecycle | Backend child только `terminate()`, без graceful shutdown | Код |
| AUDIT-025 | P2 | SQLite | Нет schema version/pre-migration backup | Код |
| AUDIT-026 | P2 | GUI | Blocking HTTP на GUI, parentless QTimer, sync trace I/O | Код |
| AUDIT-027 | P2 | Streaming | Empty/error/truncated stream выглядит успешным | Код |
| AUDIT-028 | P2 | Providers | 429 не ретраится, тело ошибки теряется | Код |
| AUDIT-029 | P2 | Account | Google OAuth frozen не видит `dev.env` | Код |
| AUDIT-030 | P2 | Navigation | New Chat защищён time-guard 0.5 s | Код |
| AUDIT-031 | P2 | GAME | Tabs/Trainer не проверены live; wiring есть | Код + история |
| AUDIT-032 | P2 | Voice/Chat UI | Voice turn не обновляет recents/unread | Код |
| AUDIT-033 | P3 | Dead code | `state_store.py`, `ollama_task_contract.py` без потребителей | Статпоиск |
| AUDIT-034 | P3 | Build checks | 2 tracked generator'а не компилируются | compileall |
| AUDIT-035 | P3 | Tests | Frontend suite требует недокументированный `PYTHONPATH` | Запуск |
| AUDIT-036 | P3 | Tests | Много source-text contract-тестов вместо поведения | Аудит тестов |
| AUDIT-037 | P3 | API | Два message API (`/chat/history`, `/api/messages`) | OpenAPI |
| AUDIT-038 | P3 | Filesystem | 4 экземпляра `FileSystemService` на одной WAL DB | Код |
| AUDIT-039 | P3 | Docs | Register/architecture drift | Сверка |
| AUDIT-040 | P3 | App server | WS cursor застревает на 256 событиях | Код |
| AUDIT-041 | P3 | Chat | Frontend читает `metrics/route`, backend их не отдаёт | Код |
| AUDIT-042 | P3 | Installer | ~~Пустые `backend/`, `frontend/`~~ | **WITHDRAWN — false positive** |

---

## 0.1 Матрица подтверждения и контекста (worktree / HEAD / installed)

Контексты:

- **Worktree** — текущая рабочая копия (HEAD `a3608c8` + 6 modified + 3
  untracked, включая незакоммиченные фиксы).
- **HEAD** — коммит `a3608c8` (21.11.2026 21:33 MSK).
- **Installed** — установленный `Jarvis Assistant 0.2.0`:
  UI exe 22.11.2026 00:19:54, SHA-256 `adf97b2e...`; backend exe 00:17:20.
  Ключевые модули проверены по bytecode внутри PyInstaller PYZ, а не только по
  датам. Пометка **(verified)** означает проверку bytecode/файлов;
  **(inferred)** — файл не менялся после HEAD и сборка новее HEAD, но
  содержимое установленного модуля отдельно не дизассемблировалось.

`PRESENT` — дефект есть; `FIXED` — исправлен; `PARTIAL` — исправлен частично;
`N/A` — контекст не содержит компонент; `POTENTIAL` — риск, не доказанный
фактом.

| ID | P | Подтверждение | Worktree | HEAD | Installed | Комментарий |
|---|---|---|---|---|---|---|
| 001 | P0 | Факт (код) | PRESENT | PRESENT | PRESENT (inferred) | `voice_runtime.py` не менялся; ветки ранних handlers те же |
| 002 | P1 | Факт механизма; потеря вероятна | PRESENT | PRESENT | PRESENT (inferred) | `tooling.py`/WAL не менялись |
| 003 | P1 | Факт | PRESENT | PRESENT | PRESENT (inferred) | restore отсутствует в API/UI |
| 004 | P1 | Факт | PRESENT | PRESENT | PRESENT (inferred) | source-фильтры в chat/voice |
| 005 | P1 | Факт | PRESENT | PRESENT | PRESENT (verified) | installed `open_history_chat` не вызывает `startPolling` |
| 006 | P1 | Факт | PRESENT | PRESENT | PRESENT (inferred) | sidebar voice не останавливается при switch |
| 007 | P1 | Факт | PRESENT | PRESENT | PRESENT (verified) | installed `llm_service` содержит `_chat_stub` и cache |
| 008 | P1 | Факт кода; влияние potential | PRESENT | PRESENT | PRESENT (inferred) | `Agent.run` глотает exception; `/chat` без `turn.failed` |
| 009 | P1 | Факт | PRESENT | PRESENT | PRESENT (inferred) | 45×3+backoff vs 60 s UI |
| 010 | P1 | Факт | PRESENT | PRESENT | PRESENT (inferred) | composer очищает до in-flight проверки |
| 011 | P1 | Факт в HEAD | **FIXED** | **PRESENT** | **FIXED (verified)** | Worktree/installed содержат `_dictation_model_path`; `BASE_DIR` отсутствует. В HEAD — `NameError` |
| 012 | P1 | Факт (артефакты) | N/A | N/A | **PRESENT** | installed build старше source; build input `dist_regression` отсутствует; `dist/JarvisAssistant` не совпадает с installed |
| 013 | P1 | Факт | PRESENT | PRESENT | PRESENT (verified) | installed bridge `__init__` не создаёт `_media_download_pending` |
| 014 | P1 | Факт | PRESENT | PRESENT | PRESENT (inferred) | два независимых voice-state |
| 015 | P1 | **POTENTIAL** | POTENTIAL | POTENTIAL | POTENTIAL | `0xC0000005` не воспроизведён; lifetime-риски не доказаны |
| 016 | P2 | Potential (структурный race) | PRESENT | PRESENT | PRESENT (inferred) | remove+append placeholder, scroll в rAF |
| 017 | P2 | Potential (race) | PRESENT | PRESENT | PRESENT (inferred) | один mutable processing id + 140 ms timer |
| 018 | P2 | Факт (код) | PRESENT | PRESENT | PRESENT (inferred) | `_dictation_finished` без sender-check |
| 019 | P2 | Факт (файлы/код) | PRESENT | PRESENT | PRESENT (inferred) | LocalAppData account DB без `credentials.dpapi` |
| 020 | P2 | Факт (код) | PRESENT | PRESENT | PRESENT (inferred) | `CONFIG_HOME/.env` не грузится в `os.environ` |
| 021 | P2 | Факт | PRESENT | PRESENT | PRESENT (inferred) | staging dir не удаляется |
| 022 | P2 | Факт (частично) | **PARTIAL** | **PRESENT** | **PARTIAL (verified)** | HEAD не включает CONFIG_HOME; worktree/installed включают config, но не dev.env/QSettings |
| 023 | P2 | Факт логики; runtime potential | PRESENT | PRESENT | PRESENT (inferred) | 1 s probe vs 0.5+2 s health |
| 024 | P2 | Факт кода; runtime potential | PRESENT | PRESENT | PRESENT (inferred) | terminate-only |
| 025 | P2 | Факт | PRESENT | PRESENT | PRESENT (inferred) | нет schema version/pre-migration backup |
| 026 | P2 | Факт кода; UX potential | PRESENT | PRESENT | PRESENT (inferred) | blocking voice-stop, parentless timers |
| 027 | P2 | Факт | PRESENT | PRESENT | PRESENT (inferred) | empty/error stream = success |
| 028 | P2 | Факт | PRESENT | PRESENT | PRESENT (inferred) | 429 не ретраится, body теряется |
| 029 | P2 | Факт | PRESENT | PRESENT | PRESENT (inferred) | OAuth frozen env |
| 030 | P2 | Potential (race) | PRESENT (новый guard) | N/A | PRESENT (verified) | Worktree/installed добавили `itemClicked`; HEAD не имеет этой ветки |
| 031 | P2 | Potential/статус | PARTIAL | PARTIAL | PARTIAL | wiring есть, tabs/answer live не проверены |
| 032 | P2 | Факт | PRESENT | PRESENT | PRESENT (inferred) | voice turn не обновляет recents/unread |
| 033 | P3 | Факт | PRESENT | PRESENT | N/A | dead modules не влияют на runtime |
| 034 | P3 | Факт | PRESENT | PRESENT | N/A | compileall tracked generators |
| 035 | P3 | Факт | PRESENT | PRESENT | N/A | test invocation |
| 036 | P3 | Факт | PRESENT | PRESENT | N/A | source-text tests |
| 037 | P3 | Факт | PRESENT | PRESENT | PRESENT (inferred) | два message API |
| 038 | P3 | Факт | PRESENT | PRESENT | PRESENT (inferred) | 4 FS service instances |
| 039 | P3 | Факт | PRESENT | PRESENT | N/A | docs drift |
| 040 | P3 | Факт кода; latent | PRESENT | PRESENT | PRESENT (inferred) | WS cursor ring |
| 041 | P3 | Факт | PRESENT | PRESENT | PRESENT (inferred) | metrics/route отсутствуют |
| 042 | P3 | **WITHDRAWN** | N/A | N/A | **NOT A DEFECT** | Каталоги содержат asset payload: `backend` 57.1 MB (voice WAV/commands), `frontend` 48.4 MB (icons/assets); исходников, `.env`, DB там нет |

### 0.2 Разделение исправленного и активного

**Исправлено в worktree и installed, но не в HEAD:**

- **AUDIT-011** — dictation path/`NameError`. В HEAD
  (`git show HEAD:frontend/features/voice/controller.py:348`) используется
  `Path(BASE_DIR)` без импортов. Worktree и установленный build содержат
  `_dictation_model_path`; в installed bytecode `BASE_DIR` отсутствует.
  Это **не активный дефект установленного приложения**, но активный дефект
  HEAD и причина не коммитить/не пересобирать из HEAD без фикса.

**Частично исправлено:**

- **AUDIT-022** — в HEAD `backup_agent` не включает `CONFIG_HOME`; worktree и
  installed включают (проверено по bytecode installed: `CONFIG_HOME` есть).
  Остаются `dev.env` и QSettings; поэтому статус PARTIAL, а не FIXED.

**Внесено рабочей копией (не было в HEAD):**

- **AUDIT-030** — `itemClicked` + time-guard. В HEAD повторный клик по строке
  «НОВЫЙ ЧАТ» не создаёт чат; worktree/installed создают, но защита основана
  на времени. Это новый риск, а не регресс HEAD.

**Активны во всех трёх контекстах:** AUDIT-001–010, 013–029, 032–041
(с оговорками PARTIAL/POTENTIAL в таблице).

### 0.3 Что это меняет в приоритетах

- **AUDIT-011** остаётся P1 для release/HEAD, но не для installed acceptance.
- **AUDIT-012** усиливается: установленный build содержит часть незакоммиченных
  фиксов, но собран из `dist_regression`, которого больше нет; `dist/` и
  `dist_final/` не совпадают с installed exe. Воспроизводимость сборки
  отсутствует.
- **AUDIT-005/013** подтверждены именно в installed, а не только в source.

### 0.4 Phase 3.0 strict status (2026-11-22)

Строгие статусы по Definition of Done (FIXED требует behavioral test +
regression; изменение кода само по себе недостаточно):

- **PRESENT — 33:** 001–010, 012–014, 018–021, 023–029, 032–034, 036–041.
- **PARTIAL — 3:** 011 (path-fix есть в worktree/installed; HEAD сломан;
  нет behavioral dictation-start test), 022 (CONFIG_HOME включён, но
  `dev.env`/QSettings отсутствуют), 035 (правильная команда описана в audit
  strategy, но не в root/CI docs).
- **POTENTIAL — 5:** 015, 016, 017, 030, 031.
- **WITHDRAWN — 1:** 042.
- **FIXED — 0.**

Актуальная матрица и план Phase 3.1:
[`PHASE_3_PREFLIGHT_REPORT.md`](PHASE_3_PREFLIGHT_REPORT.md).

### 0.5 Phase 3.1 status (2026-11-22)

После реализации Voice Persistence & Chat Integrity:

- **FIXED — 7:** 001, 004, 005, 006, 014, 018, 032.
- **PARTIAL — 3:** 011, 022, 035.
- **POTENTIAL — 5:** 015, 016, 017, 030, 031.
- **PRESENT — 26:** 002, 003, 007, 008, 009, 010, 012, 013, 019, 020, 021,
  023, 024, 025, 026, 027, 028, 029, 033, 034, 036, 037, 038, 039, 040, 041.
- **WITHDRAWN — 1:** 042.

AUDIT-001 FIXED для message-level persistence; persisted turn-status остаётся
в AUDIT-025 / Phase 3.2. AUDIT-011/030 не откатывались.

Tests: backend **282 OK (2 skipped)**; frontend **209 OK** (ordered; default
discovery still hits pre-existing AUDIT-015/026 access violation).
Report: [`PHASE_3_1_REPORT.md`](PHASE_3_1_REPORT.md).

---

## P0

### AUDIT-001 — Голосовые turn'ы теряются или сохраняются наполовину

- **Компонент:** `backend/services/voice_runtime.py`, `frontend/features/voice/controller.py`.
- **Описание:** Инвариант «каждый voice turn сохраняется в ChatStore обеими
  сторонами» не выполняется.
- **Шаги воспроизведения (по коду):**
  1. Открыть voice chat, привязанный к чату.
  2. Сказать команду, которую обрабатывает один из ранних handlers
     (`_handle_dictation`, `_handle_telegram_contact`, `_handle_close_application`,
     `_handle_windows_tool`, `_handle_open_application`).
  3. Открыть историю чата.
- **Ожидаемое:** user + assistant строки в ChatStore.
- **Фактическое:** ранние handlers возвращаются до `_persist_voice_user`
  (`voice_runtime.py:987-996` vs `:1011`) — **0 строк**. Cached small-talk
  сохраняет user, но не assistant (`:1044-1052`). Повторная одинаковая фраза
  подавляется dedupe `(chat_id, text)` (`:273-278`), который сбрасывается
  только при смене чата (`:239-244`). Если сессия завершилась между user и
  assistant, assistant теряется (`:281-284`).
- **Первопричина:** персистентность реализована как набор побочных вызовов в
  ветках, а не как единый turn-wrapper; нет per-turn idempotency key.
- **Затронуто:** Voice Chat, история, контекст, unread/recents.
- **Исправление:** обернуть обработку turn в `try/finally`, писать user и
  assistant по одному turn-id, не дедуплицировать по тексту, сохранять
  assistant даже при остановке сессии (в пределах turn).
- **Регрессионный тест:** `test_handle_transcript_command_persists_both_sides`
  с mock `computer_control`; `test_repeated_same_utterance_persists_twice`;
  `test_session_stop_mid_turn_keeps_assistant`.
- **Доказательство:** код; существующий
  `test_voice_runtime_isolated.py:71-103` вызывает `_persist_*` напрямую и
  обходит routing. Live-микрофон **NOT TESTED**.
- **Статус:** **FAIL (code-proven)**, live **NOT TESTED**.

---

## P1

### AUDIT-002 — Backup SQLite не crash-consistent

- **Компонент:** `backend/utils/tooling.py:60-77`.
- **Описание:** `backup_data` для файла БД делает `shutil.copy2` только
  main-файла. `ChatStore` работает в WAL (`chat_store.py:81`), поэтому
  committed-транзакции могут находиться в `-wal` и не попасть в архив.
  Integrity-check копии не выполняется.
- **Шаги:** записать сообщение при активном WAL → запустить
  `POST /backups/run` → распаковать архив → открыть `jarvis_state.sqlite3`.
- **Ожидаемое:** все committed-сообщения и `integrity_check=ok`.
- **Фактическое:** main-файл без `-wal`/`-shm`; возможна потеря последних
  сообщений или torn-copy. На момент аудита sidecar отсутствовал, поэтому
  текущий архив совпал (124 сообщения); механизм доказан кодом.
- **Первопричина:** файловое копирование вместо SQLite backup API.
- **Затронуто:** ChatStore, filesystem index, account DB (если добавят).
- **Исправление:** использовать `copy_sqlite_safely` (SQLite `Connection.backup`)
  + `PRAGMA integrity_check`; либо checkpoint WAL перед копированием.
- **Тест:** temp WAL DB → insert без checkpoint → backup → assert row present +
  integrity ok.
- **Статус:** **FAIL (code-proven)**, runtime loss **NOT REPRODUCED**.

### AUDIT-003 — Restore отсутствует, zip не валидируется

- **Компонент:** `backend/utils/tooling.py:80-84`, `api/routers/devices.py`,
  UI backup section.
- **Описание:** В API/UI нет restore. `list_backups` возвращает любой `*.zip`
  без `testzip()`. UI-кнопка backup вызывает только run.
- **Ожидаемое:** restore с проверкой архива, защитой от path traversal,
  backup целевого состояния перед заменой.
- **Фактическое:** backup write-only; повреждённый архив отображается как
  доступный. Zip-slip латентен (extractor отсутствует).
- **Исправление:** endpoint restore + `ZipFile.testzip()` + нормализация путей +
  temp+replace + pre-restore backup.
- **Тест:** zip с `../evil` и truncated zip → restore отклонён.
- **Статус:** **FAIL (code-proven)**.

### AUDIT-004 — Текст и голос используют взаимоисключающий контекст

- **Компонент:** `api/routers/chat.py:83-85`, `services/voice_runtime.py:248-255`.
- **Описание:** text context = `source="chat"`; voice context = `source="voice"`,
  fallback на все сообщения только если voice-строк **нет**. В смешанном чате
  обе стороны теряют половину истории; после первого voice-сообщения текстовая
  часть больше не загружается.
- **Ожидаемое:** один контекст диалога независимо от способа ввода.
- **Фактическое:** два параллельных контекста; voice не видит текст, text не
  видит voice.
- **Первопричина:** `source` используется как фильтр контекста, а не как
  метаданные происхождения.
- **Исправление:** читать историю без source-фильтра; `source` оставить для
  аналитики. При необходимости — отдельный параметр.
- **Тест:** чат с text+voice сообщениями → оба контекста содержат всю историю.
- **Статус:** **FAIL (code-proven)**. Существующий
  `test_voice_context_is_restored_from_selected_chat` проходит только благодаря
  fallback (в тесте нет voice-строк).

### AUDIT-005 — Chat polling не запускается для открытого чата

- **Компонент:** `frontend/assets/CHAT/chat.html:2796,2932-2955`;
  `frontend/features/chat/sessions.py:595-620`; `controller.py:371-399`.
- **Описание:** `polling=false` при загрузке. `startPolling` вызывается только
  из `create_new_chat` (`sessions.py:619`), clear history (`:241`) и при
  ошибке истории (`controller.py:411`). `open_history_chat`,
  `select_chat_item`, `load_chat_history` и `_on_chat_frontend_loaded`
  polling не запускают.
- **Следствие:** строки, записанные backend'ом (voice), не появляются в UI до
  повторного открытия чата/перезапуска; текст виден только потому, что UI
  добавляет его локально.
- **Ожидаемое:** polling активен для любого открытого чата.
- **Исправление:** `startPolling(chat_id, force=true)` в
  `_apply_chat_history`/open chat; `stopPolling` при уходе.
- **Тест:** probe `_apply_chat_history` → assert JS `startPolling` вызван.
- **Installed (verified):** в PYZ `features.chat.sessions` `create_new_chat`
  содержит вызов `startPolling`, а `open_history_chat` — **нет**; дефект
  подтверждён в установленном build.
- **Статус:** **FAIL (code-proven, installed bytecode-verified)**.

### AUDIT-006 — Голосовая сессия не переключается вместе с чатом

- **Компонент:** `frontend/features/voice/controller.py:317-338`,
  `backend/services/voice_session_manager.py:25-37`.
- **Описание:** `chat_id` фиксируется при старте сессии. Sidebar START
  (`_toggle_voice_runtime`, `:83-138`) не выставляет
  `composer._voice_chat_active` и не показывает overlay, поэтому
  `_stop_voice_mode_for_navigation` (`:248-255`) выходит early. При клике
  другого чата backend продолжает писать в старый `chat_id`.
- **Ожидаемое:** смена чата останавливает/перепривязывает голосовую сессию.
- **Фактическое:** ответы уходят в предыдущий диалог.
- **Исправление:** останавливать сессию по `jarvis_state`/`_voice_chat_id`, а не
  только по composer-state; либо явный `chat_id` в каждом turn.
- **Тест:** start sidebar voice → select another chat → assert
  `/voice/session/stop`.
- **Статус:** **FAIL (code-proven)**; live **NOT TESTED**.

### AUDIT-007 — Ошибка провайдера кэшируется как фиктивный ответ

- **Компонент:** `backend/services/llm_service.py:24,189-258`.
- **Описание:** `ProviderError` и любое исключение превращаются в
  `_chat_stub` («Jarvis (stub режим)…») и кэшируются в `TTLCache(ttl=300)`.
  Повторный идентичный запрос (тот же provider/system/messages) возвращает
  закэшированный stub **без обращения к провайдеру**.
- **Следствие:** после восстановления провайдера пользователь ещё 5 минут
  видит фиктивный ответ; 401/429/500 выглядят как обычный текст; acceptance
  «timeout recovery → fallback» объясняется этим механизмом.
- **Ожидаемое:** ошибка — типизированный результат/исключение; кэшируются
  только успешные ответы.
- **Исправление:** не кэшировать failure; вернуть статус/ошибку в `/chat`;
  stub оставить только для явного offline-режима.
- **Тест:** adapter fail → success; assert error first, 2 calls, no cached fail.
- **Статус:** **FAIL (code-proven)**; offline probe subagent подтвердил
  (429 → 1 call + stub; retry → 0 calls).

### AUDIT-008 — Нет гарантированного terminal event при сбое агента

- **Компонент:** `backend/core/agent_base.py:71-83`,
  `backend/api/routers/chat.py:295-332`.
- **Описание:** `Agent.run` глотает любое исключение (`print`), не отправляя
  `request_failed`. `/chat` не имеет `try/except/finally` вокруг `await future`
  и не публикует `turn.failed`; только app-server это делает
  (`services/app_server.py:151-155`).
- **Следствие:** при исключении внутри executor/planner future может никогда не
  завершиться; клиент ждёт 60 с, backend task/future остаётся; event-клиенты не
  получают terminal event. При полученном `request_failed` ответ приходит как
  HTTP 200 с текстом «Ошибка: …».
- **Исправление:** per-turn `try/except/finally`, `turn.failed`, watchdog,
  отмена pending future.
- **Тест:** force executor raise → terminal event < N s, assistant error row.
- **Статус:** **FAIL (code-proven)**.

### AUDIT-009 — Retry budget больше клиентского timeout

- **Компонент:** `backend/services/llm_service.py:395-427`,
  `backend/config.py:216-217`, `frontend/app/network.py:96`.
- **Описание:** `LLM_REQUEST_TIMEOUT=45`, `LLM_MAX_RETRIES=2` → до 3 попыток
  = 135 с + backoff `2/4` = 141 с. UI POST `/chat` timeout = 60 с; settings test
  = 20 с. Для 5xx backend продолжает после ухода UI и может сохранить поздний
  assistant.
- **Ожидаемое:** один общий deadline ниже клиентского; предсказуемая ошибка.
- **Исправление:** total deadline + attempts, отмена по disconnect.
- **Тест:** 500 → settings test <20 s; `/chat` terminal <60 s.
- **Статус:** **FAIL (code-proven)**; late persistence **SUSPECTED**.

### AUDIT-010 — Отправка во время генерации теряет текст

- **Компонент:** `frontend/chat_composer.py:902-916`,
  `frontend/features/chat/controller.py:30-31`.
- **Описание:** `composer.submit()` сначала emits `send_requested`, затем
  **всегда** очищает поле. `send_command` при `_chat_request_in_flight=True`
  возвращается до сохранения. Пользователь печатает/диктует во время ответа →
  текст исчезает, в ChatStore ничего нет.
- **Ожидаемое:** очередь или явный отказ **до** очистки.
- **Исправление:** проверять in-flight до очистки/эмита; вернуть причину в UI.
- **Тест:** `_SendProbe` с in-flight → submit → assert draft сохранён и показан
  отказ.
- **Статус:** **FAIL (code-proven)**.

### AUDIT-011 — Dictation в `HEAD` падает с `NameError`

- **Компонент:** `frontend/features/voice/controller.py` (HEAD).
- **Описание:** `git show HEAD:...` строка 348:
  `Path(BASE_DIR).parent / "backend" / ...`; в импортах HEAD нет ни `Path`, ни
  `BASE_DIR`. Qt глотает исключение слота, поэтому клик микрофона «ничего не
  делает», `set_voice_recording(True)`/анимация не запускаются.
- **Текущее worktree:** добавлены `Path`, `sys` и `_dictation_model_path()`
  (`controller.py:340-353`), path корректен для source и frozen. Фикс **не
  закоммичен**.
- **Установленный build (verified):** в PYZ
  `features.voice.controller` присутствует `_dictation_model_path`, `Path`,
  `sys`; строки `BASE_DIR` нет. То есть установленное приложение содержит
  path-фикс, HEAD — нет. Это **HEAD-only** дефект, не активный дефект
  installed.
- **Тест:** `test_dictation_model_resolves_in_source` зависит от
  gitignored `backend/voice_engine/model_small`; нет теста, вызывающего
  `toggle_voice_from_composer`.
- **Статус:** **FAIL (HEAD)**; worktree **FIXED**; installed **FIXED
  (bytecode-verified)**. Для release требуется commit фикса и behavioral test.

### AUDIT-012 — Frozen build не соответствует source

- **Компонент:** `packaging/*`, установленный `%LOCALAPPDATA%\Programs\Jarvis Assistant`.
- **Факты:**
  - installed `JarvisAssistant.exe` 22.11 00:19, SHA-256 `adf97b2e...`;
    installed backend exe 00:17, SHA-256 `fa74b4a8...`;
  - `dist/Jarvis-Assistant-Setup.exe` 00:30, SHA-256 `971bf102...`, 839 335 591 B;
  - текущий `frontend/features/voice/controller.py` — 00:42, т.е. **позже**
    установленного exe (но path-фикс в installed уже есть — проверено по
    bytecode; позднее изменение касается trace/импортов);
  - build log `ar_dev_01_3_build_nav.log` показывает сборку из
    `C:\projects\Jarvis\dist_regression\...`, а не из `dist/`; каталог
    `dist_regression` сейчас отсутствует;
  - `dist/JarvisAssistant/JarvisAssistant.exe` — 57 585 743 B, SHA-256
    `9d669789...`, 20.11 23:04; installed UI — 6 127 631 B, `adf97b2e...` —
    **не совпадает**; `dist_final`/`dist_install_final` exe также не совпадают
    с installed;
  - build собран из dirty worktree; в `/health` нет build id/commit; Inno
    версия только `0.2.0`.
- **Следствие:** installed содержит часть незакоммиченных фиксов
  (`_dictation_model_path`, `on_menu_item_clicked`, `CONFIG_HOME`), но точный
  build input отсутствует; воспроизводимость сборки не доказана, release
  provenance отсутствует.
- **Исправление:** build id/commit в exe и `/health`; сборка только из чистого
  commit; сравнение hash в acceptance.
- **Тест:** launcher отказывается переиспользовать backend с другим build id.
- **Статус:** **FAIL (proven by timestamps/hashes)**.

### AUDIT-013 — Attachment download падает с `AttributeError`

- **Компонент:** `frontend/features/chat/bridge.py:22-24,145-177`.
- **Описание:** bridge использует `self._media_download_pending`, но
  `__init__` создаёт только `self.window`. Атрибут инициализируется на окне
  (`jarvis_ui.py:257`). JS вызывает
  `pywebchannel.downloadAttachment(id)` (`chat.html:1229`) → AttributeError
  внутри WebChannel slot.
- **Ожидаемое:** диалог сохранения вложения.
- **Фактическое:** ничего не происходит.
- **Исправление:** инициализировать set на bridge или делегировать в window.
- **Тест:** stub window → `downloadAttachment("att_1")` → ровно один
  `media-probe`, без исключения.
- **Installed (verified):** PYZ `features.chat.bridge`:
  `JarvisChatBridge.__init__` содержит только `super().__init__(window)` и
  `self.window = window`; `_media_download_pending` в `__init__` не
  создаётся. Дефект есть в установленном build.
- **Статус:** **FAIL (code-proven, installed bytecode-verified)**; UI не
  запускался.

### AUDIT-014 — Дублирование состояния voice chat, mic desync

- **Компонент:** `chat_composer.py:532-544`, `voice/controller.py:83-138,
  224-233,248-259`.
- **Описание:** `composer._voice_chat_active` — единственный источник, который
  disable'ит mic. Sidebar START/STOP меняет только `jarvis_state`/
  `_voice_chat_id`. Итог: sidebar voice оставляет mic включённым (dictation и
  backend voice одновременно), а STOP после composer voice может оставить mic
  навсегда disabled и headphones «active».
- **Исправление:** один reconciler состояния (backend session → UI).
- **Тест:** start/stop через оба пути → одно состояние mic/headphones.
- **Статус:** **FAIL (code-proven)**.

### AUDIT-015 — `0xC0000005`: не воспроизведён, lifetime-риски остаются

- **Компонент:** `frontend/tests/test_tray.py`, `account_ui.py:189-199`,
  `voice/controller.py:317-335`.
- **Факты:** текущий полный frontend suite — **200 OK**, crash не
  воспроизведён. Исторический acceptance фиксировал AV в tray/second-instance.
  GUI-аудит не нашёл cross-thread widget/JS доступа; остаются:
  `GoogleLoginWorker` (`QThread()` без parent, ссылка обнуляется в
  `google_completed`), parentless QTimer, `wait(1500)` + обнуление ссылок
  dictation.
- **Ожидаемое:** AV не воспроизводится и имеет stack trace при повторе.
- **Что нужно:** `faulthandler`/WER stack, отдельный прогон tray, проверка
  teardown; не считать unit-PASS доказательством.
- **Статус:** **PARTIAL / NOT REPRODUCED**.

---

## P2

### AUDIT-016 — Streaming-ответ удаляется и добавляется заново

`completeProcessingMessage` делает `removeMessage(processingId)` +
`appendMessage(final)` (`chat.html:2331-2337`), `updateMessage` не скроллит
(`:2303-2321`), `appendMessage` скроллит только если `wasAtBottom` вычислен
после роста контента (`:2290-2301`). Это объясняет «ответ сверху, потом снизу»
и потерю позиции при streaming. **Исправление:** заменять placeholder in-place,
splice в `historyMessages`, сохранять scroll. **Тест:** JS node identity +
scroll assertions. **Статус:** SUSPECTED (static structure).

### AUDIT-017 — Отложенное завершение может закрыть чужой placeholder

`_chat_request_processing_id` — одно поле; QTimer 140 мс
(`controller.py:202,208-226`) захватывает его позже. Новый send в это окно
перезапишет id → старый таймер удалит новый placeholder и вставит старый ответ.
**Фикс:** захватывать id/chat_id в замыкание и проверять generation. **Тест:**
два send с интервалом 100 мс. **Статус:** SUSPECTED.

### AUDIT-018 — `_dictation_finished` обнуляет новый worker

`voice/controller.py:439-442` не проверяет sender. Stop → немедленный restart:
queued `finished` старого thread обнуляет `_dictation_thread/_worker` нового,
после чего запись нельзя остановить. **Фикс:** sender/generation check.
**Тест:** emit finished после второго start. **Статус:** CONFIRMED (code).

### AUDIT-019 — Account DPAPI не мигрирует

`%LOCALAPPDATA%\Jarvis Assistant\data\account_system\` содержит
`account_state.sqlite3`, но **не** `credentials.dpapi`; в source
`backend/data/account_system/` оба файла есть. `migrate_runtime_data`
копирует только DB (`storage_registry.py:154-163`), `account_coordinator.py:40`
читает `credentials.dpapi`. Итог: после frozen-миграции сессия в БД есть, токен
потерян → Local Mode. **Фикс:** мигрировать DPAPI-файл; тест round-trip.
**Статус:** CONFIRMED (files/code).

### AUDIT-020 — `CONFIG_HOME/.env` не загружается при старте

`config.py:21` грузит только `backend/dev.env`; `CONFIG_HOME/.env` читается
через `read_runtime_config`, но не попадает в `os.environ`. `update_runtime_config`
обновляет env только в текущем процессе (`config.py:367-368`). Сохранённые
`JARVIS_MICROPHONE_INDEX`, `JARVIS_CAMERA_INDEX`, `JARVIS_STT_ENGINE`,
`JARVIS_API_PORT` после restart не применяются к import-time потребителям
(например `wakeword_engine.py:48`). **Фикс:** `load_dotenv(CONFIG_HOME/".env",
override=False)` после resolve. **Тест:** save STT → child import → value.
**Статус:** CONFIRMED (code).

### AUDIT-021 — Staging-каталоги backup не удаляются

`backup_data` создаёт `backup_dir`, zip и никогда не удаляет dir
(`tooling.py:62-77`); retention нет. Фактически `backend/backups` = **988 MB**
из 3 zip + staging. **Фикс:** удалять dir после zip, retention N. **Тест:**
только zip остаётся. **Статус:** CONFIRMED (fact/code).

### AUDIT-022 — Backup неполон по config/QSettings

`backup_agent.py:30-38` включает `CONFIG_HOME` (config/.env + `.bak`), но не
`dev.env` (source: PICC/OpenAI/OpenWeather/Google keys) и не QSettings
registry. `config/.env` копируется в plaintext zip (23 HEL_* keys; secrets).
QSettings backup **FAIL/PARTIAL** по acceptance. **Фикс:** осознанное решение
по secrets, включать реально загружаемый env, экспорт QSettings. **Тест:**
archive содержит нужные ключи, не содержит `.bak`. **Контекст:** HEAD не
включает `CONFIG_HOME`; worktree и installed включают (installed — verified по
bytecode `agents.backup_agent`: `CONFIG_HOME` присутствует). **Статус:**
CONFIRMED; worktree/installed **PARTIAL**, HEAD **PRESENT (хуже)**.

### AUDIT-023 — Health probe короче health handler

`launch_jarvis.py:187` ждёт `/health` 1.0 с; handler делает
`psutil.cpu_percent(interval=0.5)` + Ollama timeout 2 с (`health.py:14,28`).
Здоровый, но занятый backend может не ответить за 1 с → launcher запускает
второй backend, который до bind успевает создать ChatStore/мигрировать live
stores. **Фикс:** 3-5 с probe или `/health/lite`; build id. **Тест:** throttled
health → один backend. **Статус:** CONFIRMED (code logic).

### AUDIT-024 — Backend child завершается только `terminate()`

`launch_jarvis.py:213-219` не вызывает graceful shutdown endpoint; на Windows
`terminate()` — TerminateProcess, `shutdown_event` не гарантирован. Возможны
WAL-хвосты/незакрытые агенты. **Фикс:** shutdown endpoint + wait + kill
fallback. **Тест:** exit → нет child, БД integrity ok. **Статус:** CONFIRMED
(code), runtime **NOT TESTED**.

### AUDIT-025 — Нет schema version и pre-migration backup

`ChatStore._init_db` использует `CREATE IF NOT EXISTS` + `ALTER` для
`archived`/`source` (`chat_store.py:79-146`); `user_version=0`; backup перед
миграцией нет. Старая БД без `pinned/title/attachments_json` откроется, но
`ORDER BY pinned` упадёт. **Фикс:** schema version + required-column check +
pre-migration snapshot. **Тест:** fixture без колонки → явная ошибка, не 500.
**Статус:** CONFIRMED (code).

### AUDIT-026 — GUI-blocking и parentless timers

- `lifecycle.py:52` — `requests.post("/voice/stop", timeout=2)` в GUI thread.
- `tray_manager.py:95` — `waitForReadyRead(100)` в GUI slot.
- `jarvis_ui.py:307` и `jarvis_hud.py:212-218` — `QTimer()` без parent.
- `app/diagnostics.py:27` — sync file append из resize/menu/network.
**Фикс:** worker/QTimer(parent)/buffered trace. **Тест:** timer parent/isActive,
exit latency. **Статус:** CONFIRMED (code); UI impact PARTIAL.

### AUDIT-027 — Empty/error/truncated stream выглядит успешным

OpenAI SSE loop игнорирует `{"error":...}` и non-choice объекты, не проверяет
`finish_reason`/`[DONE]`, EOF принимает как успех
(`provider_adapters.py:342-359`). `SocialAgent` подставляет «Я пока не знаю…» и
завершает turn (`social_agent.py:67-70`). **Фикс:** error/no-content/truncation
→ provider failure. **Тест:** error object/empty/truncated. **Статус:**
CONFIRMED (code + subagent probe).

### AUDIT-028 — 429 не ретраится, тело ошибки теряется

`_with_retries` считает любой status <500 permanent
(`llm_service.py:408-411`) → 429/408 не ретраятся, `Retry-After` игнорируется;
`ConnectionError` обёрнут в `ProviderRequestError` (`provider_adapters.py:123-126`),
поэтому fast-fail branch мёртв. `_post_json` сохраняет только status/reason,
без body/headers (`:120-138`). **Фикс:** retryable flag + Retry-After +
bounded redacted body. **Тест:** 408/429/500/ConnectError. **Статус:**
CONFIRMED (code + probe).

### AUDIT-029 — Google OAuth frozen не видит конфиг

`google_oauth.py`/`auth_client.py` читают `dev.env` через путь от `__file__`
(в frozen это `_internal/dev.env`, не поставляется) и `os.getenv`. В frozen
Google login/account API недоступны, ошибка тихая. **Фикс:** читать
`CONFIG_HOME/.env` до fallback. **Тест:** `sys.frozen` patch + env. **Статус:**
CONFIRMED (code); account server не развёрнут → low user impact.

### AUDIT-030 — New Chat time-guard

`navigation/controller.py:23-63`: `currentRowChanged` и `itemClicked` оба
создают чат; защита — `time.monotonic() - last < 0.5`. Если `create_new_chat`
блокирует >0.5 с, второй сигнал создаст второй чат; обратная сторона — быстрый
повторный клик подавляется. **Фикс:** per-click token, не время. **Тест:**
fake create 0.6 с → один чат. **Статус:** CONFIRMED (code), race **SUSPECTED**.

### AUDIT-031 — GAME tabs/Trainer не проверены live

Wiring есть: 4 quick-action кнопки (`game/controller.py:362-374`), send через
`chat-send` с отдельным `_game_chat_id` (`:772-824`). Исторически frozen
lifecycle 5/5 PASS, но tabs/query/ответ тренера — NOT TESTED. **Статус:**
PARTIAL (code), live **NOT TESTED**.

### AUDIT-032 — Voice turn не обновляет recents/unread

`send_command` обновляет `_recent_chat_activity` и `_unread_chat_ids`
(`controller.py:38-39,175-177`); voice path этого не делает. Активный voice-чат
может выпасть из 4 recents и не получить unread. **Фикс:** единый слой
activity. **Тест:** voice turn → recent/unread. **Статус:** CONFIRMED (code).

---

## P3

| ID | Проблема | Факт | Минимальное действие |
|---|---|---|---|
| AUDIT-033 | Мёртвые модули | `state_store.py` (0 импортов; default = chat DB), `ollama_task_contract.py` (0 ссылок) | Решение о владельце/удалении с тестом |
| AUDIT-034 | compileall FAIL | `knowledge3/generate_audio_cards.py:76`, `generate_programming_audio.py:34` — IndentationError; untracked vendor mediapipe test | Исправить/исключить генераторы из проверки |
| AUDIT-035 | Frontend tests не запускаются документированной командой | Без `PYTHONPATH='.;frontend' -t .` 11 модулей падают `No module named 'app'` | Зафиксировать команду в docs/CI |
| AUDIT-036 | Source-text тесты | `downloadAttachment` тест проверяет строку, не вызов; voice tests обходят routing | Заменить на behavioral |
| AUDIT-037 | Два message API | `/chat/history` и `/api/messages` — разные обёртки одного store | Один контракт или явная совместимость |
| AUDIT-038 | 4 `FileSystemService` на одной WAL DB | timeout=3; параллельный scan/query → lock | Один shared instance |
| AUDIT-039 | Docs drift | `DOCUMENTATION_REGISTER` от 2026-11-15 не содержит AR-DEV-01.3; `ARCHITECTURE.md` 93 routes vs 92 ops, 1805 vs 1806 строк | Обновить register/счётчики |
| AUDIT-040 | WS cursor ring | `app_server.py:33-40` использует `len(list_events(256))` при ring 256 → terminal event не доставляется | Монотонный event id/sequence |
| AUDIT-041 | Chat metrics/route отсутствуют | UI читает `metrics/route/last_turn_metrics` (`controller.py:169-172`), `/chat` их не возвращает | Добавить поля или убрать ветку |
| AUDIT-042 | ~~Пустые каталоги в install~~ | **WITHDRAWN**: `backend` (57.1 MB) и `frontend` (48.4 MB) содержат asset payload, не пусты | Ничего не делать |

---

## Что НЕ подтверждено

- `0xC0000005` в текущем run **не воспроизведён** (200 frontend tests OK).
- «Окно меняет цвет при размышлении» — статически не найдено; нужен
  screenshot/color trace. `_set_chat_status_override` меняет только 9×9 dot;
  HUD CPU-индикатор тинтуется accent, не CPU.
- «Ответ появляется сверху и уезжает вниз» — структурный race подтверждён,
  визуально не воспроизведён.
- «Голосовые сообщения вообще не пишутся» — неверно: `_persist_*` работают;
  проблема в ветках/сессии/UI polling.
- «Второй экземпляр не восстанавливает окно» — QLocalServer существует и
  покрыт `test_tray`; нужен отдельный live-тест.
- FreeLLMAPI `gemini-3.7-flash` 400/429 — upstream routing (historical evidence),
  не адаптер Jarvis; тело ошибки адаптер теряет (AUDIT-028).
