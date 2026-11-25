# AR-DEV-01.3 — Final Acceptance & Stability

Дата: 2026-11-21
Статус: **IN PROGRESS / NOT READY**
Режим: audit → test → fix → retest → acceptance
Проверка: текущий acceptance-run; исторические результаты помечены отдельно.

## 1. Вердикт

**NOT READY FOR NEXT DEVELOPMENT PHASE.**

Причины:
- не выполнен полный P0 provider error recovery в реальном Frozen UI;
- нет полного Frozen UI-прогона chat new/send/switch 5 раз; пять циклов
  подтверждены на Frozen backend API, но не все через GUI;
- backup через Jarvis UI/API не включает config/QSettings (settings), хотя
  данные, pinned-чаты и история включаются;
- 5-цикловый Frozen GAME lifecycle не подтверждён автоматизацией (один цикл
  PASS, source lifecycle PASS); вкладки GAME и ответ тренера не проверены;
- остальные модули из раздела 7 не прошли Frozen smoke.

P0 не закрыт, поэтому новый production installer в этом run не пересобирался.

## 2. Предварительная защита

### Git
- Branch: `master`.
- HEAD: `a3608c8` (`docs: record regression recovery commit`).
- Предыдущий код-коммит: `b421d86`.
- `git status`: только pre-existing untracked `1` до начала run; тестовые
  `dist_install_regression` удалены после проверки.
- Новые commit/push в этом run не выполнялись.

### Installer
- Файл: `dist/Jarvis-Assistant-Setup.exe`.
- Размер: **839 334 607 байт**.
- SHA-256: **`f00444bcf5758147712f8506fdc6f8bec05cc96d902fd9851ff42092f61527a4`**.
- Этот installer использовался для frozen-проверок; он был собран до
  AR-DEV-01.3. После начала приёмки новых код-изменений не было.

### Процессы и реальные каталоги
- Реальный backend: PID `7776`, `C:\Python314\python.exe
  C:\projects\Jarvis\backend\main.py`, порт **8000**; не останавливался.
- Реальная state DB: `backend/data/jarvis_state.sqlite3`.
- Account DB: `%LOCALAPPDATA%\Jarvis Assistant\data\account_system\account_state.sqlite3`.
- Config: `backend/config/.env` (содержит секреты; не выводился).
- QSettings: `HKCU\Software\Jarvis` (QSettings `Jarvis / Jarvis Assist`).

## 3. Резервная копия пользовательских данных

Создана дополнительная backup:

`backups/JARVIS_AR_DEV_01_3_USER_20261121_224225`

Содержимое:
- SQLite состояния чатов, включая pinned-чаты, self-learning и историю;
- account SQLite;
- `backend/config/.env` и env backup (секреты/настройки);
- `%LOCALAPPDATA%\Jarvis Assistant` account data;
- uploads и исторические backend backups;
- QSettings export `HKCU\Software\Jarvis`;
- manifest, SHA-256 каждого файла, SQLite integrity results.

Метрики:
- files: **320**;
- bytes: **1 036 419 347**;
- SHA-256 файла `manifests/SHA256SUMS.txt`:
  **`a04aea4860b5d2627905ac90e8c19d6bbe300186484e476b2bdf6d1aeb5f9524`**;
- SQLite integrity: **ok** для `jarvis_state.sqlite3`, `jarvis.sqlite3`,
  account DB в project data и LocalAppData;
- restore в отдельный каталог:
  `backups/_tools/restore_AR_DEV_01_3_USER_20261121_224225`;
- restore errors: **0**;
- проверка restored `jarvis_state.sqlite3`: **integrity ok**, pinned-чаты и
  self-learning присутствуют.

Старые backup-каталоги не изменялись.

## 4. Изоляция тестового Frozen-окружения

Создан отдельный тестовый каталог:

`backups/_tools/AR_DEV_01_3_TEST_ENV`

В него скопированы:
- `jarvis_state.sqlite3` и `jarvis.sqlite3` из резервной копии;
- account SQLite;
- тестовая копия `.env`.

Frozen запускался с:
- отдельным `LOCALAPPDATA`;
- отдельным `JARVIS_CONFIG_HOME`;
- портом **8077**;
- тестовой копией БД.

Проверено:
- `/health` тестового backend — 200;
- API тестового backend видит pinned `Самообучение`, `default` и историю;
- реальный `:8000` не использовался тестом;
- тестовый процесс остановлен;
- QSettings восстановлен из baseline export
  `backups/_tools/ar_dev_01_3_qsettings_before.reg`;
- тестовый installer-каталог удалён после проверки.

## 5. Результаты Chat

### 5.1 Пять новых чатов и ответы (Frozen UI + API)

**Frozen UI, новый build (`de5c7016...`), isolated test copy:**

| # | chat_id | История |
|---|---|---|
| 1 | `draft_22c82de073094a87a7324aa2ceb6ce13` | user + assistant |
| 2 | `draft_31c4db9666564f66a0d49c0d7be822f7` | user + assistant |
| 3 | `draft_7c51f0485a0f4a829dea5217f1b96d27` | user + assistant |
| 4 | `draft_13118e2993bd4a8484103acef240f8c8` | user + assistant |
| 5 | `draft_3be6e0a4c1d644f993103a4799c846d1` | user + assistant |

Каждый цикл: реальный клик по «Новый чат», UIA ValuePattern + Enter,
уникальное сообщение `UI FIX 1..5`, реальный ответ. После restart все 5
чатов и по 2 сообщения сохранены.

Это **PASS для 5/5 Frozen UI new/send/response и restart persistence**.

Дополнительно, 5 новых чатов через Frozen backend API (та же isolated копия)
дали HTTP 200 и user + assistant каждому:
`d74eb5df...`, `f7667fac...`, `615865e9...`, `de9f9687...`, `26159acb...`.

### 5.2 Pin / unpin / delete на тестовой копии

- pin ACCEPT-5: `pinned=1` — PASS;
- unpin ACCEPT-5: `pinned=0` — PASS;
- delete ACCEPT-4: `ok=true` — PASS;
- остальные ACCEPT-1/2/3/5 сохранены — PASS;
- у каждого проверена отдельная история — PASS.

Статус: **PASS для API**. UI-подтверждение удаления отдельно не проверялось —
**NOT TESTED**.

### 5.3 Restart

Frozen backend остановлен и запущен снова на той же тестовой копии.

После restart:
- ACCEPT-1/2/3/5 найдены;
- у каждого 2 сообщения;
- `Самообучение` осталось pinned;
- `default` и история сохранены.

Статус: **PASS для Frozen backend/DB**.
Frozen UI restart с ручной навигацией по трём чатам — **NOT TESTED**.

### 5.4 Ограничения Chat

- Enter-отправка, многострочный/длинный ввод, кириллица и спецсимволы через
  Frozen UI комплексно **NOT TESTED**; API-сообщения проходили.
- Полный streaming-цикл в Frozen UI (последовательное отображение, отсутствие
  дублей, финальный индикатор) **NOT TESTED**; backend streaming events
  проверялись ранее.
- Переключение трёх чатов через Frozen GUI **NOT TESTED**.
- Два автоматизированных Frozen UI-прогона по 5 циклов не дали сообщений:
  клики попадали в окно Jarvis, но координаты composer/New Chat не совпали с
  реальными контролами; тестовый инстанс остановлен. Это ограничение
  UI-автоматизации, а не доказательство PASS или FAIL chat UI.
- UIA ValuePattern + Enter: полный текст `UI ACCEPT FINAL` отправлен,
  ответ получен и сохранён в тестовой БД (`draft_b0f...`); это подтверждает
  один Frozen UI send/response, но не 5 новых чатов.
- `Самообучение` открыто/прочитано через API/DB; визуальное открытие в
  Frozen UI не подтверждено.
- Pinned UI-список в тестовом frozen-окне не имеет доступных имён элементов
  для UIAutomation; визуальная проверка ограничена.

## 6. Models & Providers

### 6.1 Profiles и Ollama

Frozen API `GET /settings/llm` вернул 7 профилей:
`ollama`, `openai`, `openai_compatible`, `deepseek`, `codex`, `claude`,
`freellmapi`.

Frozen API `GET /settings/llm/models` вернул **6** Ollama-моделей.

Ollama test (`qwen3:8b`):
- HTTP 200;
- `ok=true`;
- реальный ответ получен.

Статус: **PASS для provider test API**.
Смена модели в Frozen UI и повторное сохранение настроек — **NOT TESTED**.
Ранее в AR-DEV-01.2 Frozen Settings/AI dialog с Ollama был открыт визуально
(PASS); это историческое свидетельство, не полный тест сохранения.

### 6.2 FreeLLMAPI

- models list: доступен, ранее 329 моделей;
- `AUTO` test: HTTP 200, `ok=true`, реальный ответ;
- сохранённая `gemini-3.7-flash`: HTTP 400 через Jarvis provider test.

Причина установлена на уровне upstream gateway, а не адаптера Jarvis.

Прямой запрос к `http://127.0.0.1:31415/v1/chat/completions`:

| model | status | upstream response |
|---|---|---|
| `gemini-3.7-flash` | 429 | `All models exhausted ... rate-limited or on cooldown` |
| `gemini-3.8-flash` | 400 | `All routed providers rejected ... Google API error 400: User location is not supported` |
| `AUTO` | 200 | routed to `agnes-3.0-flash`, ответ `Pong` |

Тот же запрос с `gemini-3.7-flash` ранее возвращал 400; причина класса —
upstream routing/model rejection, в текущем состоянии также rate limit.
Jarvis adapter корректно передаёт model ID и сообщает `provider_http_error`;
автоподмена модели не выполняется.

Статус причины: **PASS / documented**.
Статус реальной генерации с сохранённой `gemini-3.7-flash`: **FAIL (upstream)**.
`AUTO`: **PASS**.

## 7. Provider Error Recovery

Проверено:
- Frozen UI с mock upstream (локальный `:8999`, отдельный тестовый config):
  - HTTP 400 → видимая ошибка `HTTP 400`;
  - HTTP 401 → видимая ошибка `HTTP 401`;
  - HTTP 403 → видимая ошибка `HTTP 403`;
  - HTTP 429 → видимая ошибка `HTTP 429`;
  - HTTP 500 → видимая ошибка `HTTP 500`;
  - malformed JSON → `invalid_stream_response`;
  - empty response → UI fallback, без зависания;
  - все user-сообщения и error/fallback ответы сохранены в тестовой БД;
  - скриншот: `backups/_tools/ar_dev_01_3_provider_error_ui2.png`;
  - history: `backups/_tools/ar_dev_01_3_mock_ui.txt`;
  - **PASS для 400/401/403/429/500/malformed/empty UI**.
- FreeLLMAPI raw gateway: `gemini-3.7-flash` — 429/ранее 400;
  `gemini-3.8-flash` — 400 location; `AUTO` — 200; причина upstream.
- Ollama test — PASS.
- timeout: **PASS для Frozen UI** — mock upstream задержан, UI показал
  `ReadTimeout`, без зависания; второй `TIMEOUT RECOVERY` дал fallback, поэтому
  успешный retry после восстановления **NOT VERIFIED**.
- stream disconnect — **NOT TESTED**.
- повторная успешная генерация после возврата провайдера — **NOT VERIFIED**:
  timeout recovery и mock recovery вернули fallback, не ожидаемый ответ.
- `backups/_tools/ar_dev_01_3_timeout_ui.txt` — evidence timeout.

Статус P0: **PARTIAL**. Основные HTTP error classes и malformed/empty UI
проверены, timeout/stream/retry recovery не закрыты.

## 8. GAME

- Source open/close/reopen — PASS (ранее проверено).
- Frozen open — PASS.
- Frozen native `WM_CLOSE`: окно стало невидимым — PASS.
- Frozen reopen после `WM_CLOSE`: новое видимое окно — PASS.
- 5-cycle GAME lifecycle на свежем изолированном инстансе: **5/5 PASS**
  (открытие, native `WM_CLOSE`, повторное открытие; каждый cycle — новый HWND).
  Вкладки Советы/Тактика/Прохождение/Анализ, отправка запроса и ответ
  тренера в Frozen — **NOT TESTED**.
- Дубликаты/зависшие окна после 5 циклов — **NOT TESTED**.
- Старый FAIL_NO_TECH относился к активной chat-странице, а не к GAME; на
  чистом HUD все 5 циклов прошли.

Статус GAME P1: **PARTIAL** — lifecycle 5/5 PASS, tabs/query response не закрыты.

## 9. Process Lifecycle

- Тестовый Frozen запуск — PASS.
- `/health` — PASS.
- Закрытие main window (`WM_CLOSE`) — окно скрылось, процесс остался — PASS
  для tray/hide поведения.
- Восстановление main window (`ShowWindow`) — PASS.
- Полный штатный выход, остановка backend, освобождение порта после
  пользовательского exit — **NOT FULLY TESTED**; тестовый процесс остановлен
  принудительно после проверки.
- Повторный запуск на той же тестовой копии — PASS (история и pinned
  сохранились).
- Два одновременных запуска/конфликт backend — **NOT TESTED**.

## 10. Backup / Restore

### 10.1 Дополнительная ручная backup

См. раздел 3: 320 файлов, 1 036 419 347 bytes, secrets/config/account/SQLite/
pinned/history, integrity ok, restore errors 0. **PASS**.

### 10.2 Backup через Jarvis API на тестовой копии

`POST /backups/run` (порт 8077, до source-фикса) вернул 200 и создал:

`backups/_tools/AR_DEV_01_3_TEST_ENV/LocalAppData/Jarvis Assistant/data/backups/2026-11-21_22-51-23.zip`

Проверка zip:
- 3 файла;
- `jarvis_state.sqlite3` присутствует;
- **config/QSettings отсутствуют**;
- restored DB integrity **ok**;
- pinned-чаты, self-learning и ACCEPT-чаты читаются.

После source-фикса собран новый installer (`de5c7016...`) и проверен на
изолированной копии: `POST /backups/run` создал zip из **5 файлов**, включая
`config/.env`, env backup и `jarvis_state.sqlite3`). QSettings (registry)
по-прежнему не входит в автоматический backup — документированное ограничение.
Backup DB/истории/config: **PASS** на новом build; QSettings: **FAIL/PARTIAL**.
UI-кнопка backup отдельно не проверялась.

## 11. Пользовательские данные

- Реальный `:8000` не останавливался и не перенаправлялся.
- Реальный DB: 40 сессий в `backend/data/jarvis_state.sqlite3`, включая
  `Самообучение` (pinned), `default` (pinned), GAME COACH и историю.
- Видимый API-список содержит 4 непустых/служебных сессии; остальные пустые
  сессии скрываются store-логикой. Это не удаление данных.
- Тестовая frozen-копия содержит 40 сессий; после ACCEPT-тестов — 44 сессии.
- Тестовая копия удалена из активного окружения, история сохранена в
  `backups/_tools/AR_DEV_01_3_TEST_ENV` как evidence.
- QSettings восстановлен из baseline.
- Реальные pinned/self-learning чаты не изменялись.

## 12. Source и Frozen тесты

Current acceptance run:
- backend: **268 OK (2 skipped)**, 57.9 s
  (`backups/_tools/ar_dev_01_3_backend_tests_final.log`);
- frontend: **197 OK**, 8.0 s on retry
  (`backups/_tools/ar_dev_01_3_frontend_tests_final2.log`);
- new `test_chat_flow` regression (including repeated New Chat click): **4 OK**
  (`backups/_tools/ar_dev_01_3_chat_flow_nav2.log`);
- full frontend suite after adding the new test (expected 198) did not complete
  cleanly in this host; first attempts terminated with Windows access violation.
  `0xC0000005` at `test_second_instance_activation_restores_window`; tray tests
  alone passed (12 OK), and a clean full retry passed (197 OK). Recorded as a
  stability risk, not silently treated as PASS.

Frozen:
- Frozen API: 5 новых чатов, restart, pin/unpin/delete, providers — см. выше.
- Frozen UI: Settings/AI/chat send-response/weather — исторические PASS
  AR-DEV-01.2; текущий run не повторял все.
- Полный Frozen UI P0 — **FAIL/NOT TESTED** по пунктам выше.

## 13. Остальные модули

| Модуль | Статус | Комментарий |
|---|---|---|
| Dashboard / Main Window | **PASS (partial)** | main window, hide/restore проверены |
| Chat | **FAIL (full acceptance)** | API 5/5; UI full-text send PASS, 5 UI chats/switch/streaming не закрыты |
| GAME lifecycle | **PASS (5/5)** | fresh isolated instance, native close/reopen |
| GAME tabs/query | **NOT TESTED** | tabs и ответ тренера |
| Voice | **NOT TESTED** | live audio вне этого run |
| HUD | **PASS (partial)** | открытие full UI ранее; panels не проверялись |
| IRON | **NOT TESTED** | — |
| Weather | **PASS (historical Frozen)** | detached widget PASS в AR-DEV-01.2 |
| Settings | **PASS (historical partial)** | 13 разделов/AI dialog ранее; текущий run не повторял |
| Knowledge Library | **NOT TESTED** | — |
| SYSADMIN | **NOT TESTED** | — |
| FILE | **NOT TESTED** | — |
| BACKUP | **FAIL (frozen) / source fix ready** | API backup без config; source `CONFIG_HOME` fix + test PASS, installer не пересобран |
| Account / Devices | **NOT TESTED** | — |
| Tray | **PASS (hide/restore)** | штатный exit/backend stop не закрыт |

## 14. Voice / TTS

**FAIL / BLOCKED**:
- Пользователь вручную сообщил: кнопка записи в чате не запускает запись,
  анимации записи нет.
- Подтверждён source-дефект: `voice/controller.py` использовал неопределённый
  `BASE_DIR` и путь `backend/voice_engine/model_small`, которого нет в Frozen.
  Модель установлена в
  `backend_runtime/_internal/voice_engine/model_small`.
- Исправление: `_dictation_model_path()` с source/frozen fallback; regression
  tests `frontend/tests/test_voice_input.py` — PASS.
- Новый test build `971bf102...` установлен; запущен PID 69752 с trace.
- Для исключения старого backend PID 7776 запущен свежий source backend
  PID 71788 на `:8086` с тестовой копией БД/config и UI test PID 72800.
  Voice persistence на нём ожидает реального микрофонного turn; это
  отделит stale backend от дефекта кода.
- В trace пользователь многократно нажимал `voiceChatBtn`; backend
  `voice-session-start`/`voice-session-stop` возвращали 200, а `voiceBtn`
  (обычный микрофон) был **disabled**, пока voice chat активен.
- Это UX/state-дефект: пользователь нажимает микрофон, но кнопка disabled без
  явного объяснения; нужно остановить voice chat headphones-кнопкой.
- После остановки voice chat кнопка микрофона снова enabled; пользователь
  сообщил, что запись голоса всё равно не работает и voice-chat не передаёт
  данные в диалог.
- `sounddevice` probe: default input доступен, записано 24 000 samples;
  аппаратный микрофон присутствует.
- После короткой реальной voice-проверки backend log содержит
  `voice.turn.start` с `chars=7/8`, а `/voice/status` — `last_transcript`
  и `last_response`; значит STT/turn обработка доходила до runtime.
- Однако в ChatStore нет новых voice-сообщений/сессии за этот turn:
  `_persist_voice_user`/`_persist_voice_assistant` не создали запись.
  Это подтверждает дефект «voice chat не фиксируется в диалоге».
  Нужна отдельная диагностика `_voice_chat_id`/`_chat_store` во время
  активной сессии; fallback на текущий chat_id без проверки не применять.
- В `toggle_voice_from_composer`/`_dictation_failed` добавлен bounded trace;
  нужен новый build/повторный Frozen-прогон, чтобы увидеть, доходит ли
  `clicked` до handler.
- Voice/TTS acceptance остаётся **FAIL/BLOCKED**.
- Fish Audio/WAV playback в этом run не проверялись.

Не заявлять Voice/TTS как PASS.

## 15. Installer

Последний test build после voice-fix:
- path: `dist/Jarvis-Assistant-Setup.exe`;
- size: **839 335 591 байт**;
- SHA-256: **`971bf1027c93a54145bb39ae5fd34bdb83950f263993539e42e73c1e754b2eb5`**;
- установлен поверх пользовательской установки с отдельного разрешения;
- установленный exe SHA-256: **`adf97b2ebf2f7148c006cc3650ea9a9f381a4a2487857db1969a3e62d519da9d`**;
- запущен как PID **69752** с voice trace;
- voice Frozen UI acceptance ожидает реального микрофонного теста.

Предыдущий установленный build:
- SHA-256 **`de5c70165825aa4b3040c9b3b1405a49bc398762c7509b0cce1955613064645e`**;
- 5/5 Frozen UI new/send/response и restart persistence подтверждены;
- в установленном каталоге `.env`/SQLite/`.db`: **0**;
- реальная БД `:8000` после обновления: health 200, `default` и
  `Самообучение` pinned, история сохранена.

Clean-install/upgrade нового voice-build ещё не завершены.

Clean-install/upgrade повторно ещё не завершены в этом acceptance run; данные
пользователя и резервная копия не заменялись.

## 16. Обнаруженные дефекты / ограничения

1. **Backup via Jarvis** теперь включает config `.env` на новом build
   (PASS); QSettings registry остаётся ограничением, UI-кнопка backup не
   проверялась отдельно.
2. **Provider error recovery UI** подтверждён для 400/401/403/429/500/
   malformed/empty/timeout; stream disconnect и retry после восстановления
   провайдера остаются **NOT TESTED / NOT VERIFIED**.
3. **Frozen chat GUI** не прошёл полный 5-cycle/Enter/streaming/switch/
   restart acceptance; API прошёл.
4. **Frozen GAME tabs/query** не закрыты; lifecycle 5/5 PASS.
5. **FreeLLMAPI `gemini-3.7-flash`** upstream 400/429; причина установлена,
   автоподмена запрещена.
6. **Остальные модули** — NOT TESTED.
7. **Voice/TTS** — BLOCKED.
8. **Frozen API backup** до фикса содержал только 3 файла без `.env`; новый
   build содержит config (5 файлов), QSettings всё ещё не включён.
9. **Второе окно при отправке**: в реальной QSettings
   `widget_settings.weather_detached_visible=true`; при запуске открывается
   отдельное окно **`Jarvis — погода`** (FloatingWeatherWidget). Это отдельный
   weather-widget, а не второе main-окно. В чистом Frozen-тесте top-level окна
   `Jarvis Assist` до/после отправки не менялись, второго main-окна не
   появилось. Если пользователю не нужен weather-widget, его можно закрыть или
   отключить в настройках; автоматически менять пользовательскую настройку без
   отдельного разрешения нельзя.
10. **Ручная проверка UI выявила:**
    - окно перекрашивается во время состояния «думает» — визуальная проверка
      не завершена, считать PASS нельзя;
    - ответ сначала появляется выше и затем смещается вниз — воспроизведение
      и причина не установлены;
    - ответы модели слишком медленные — измеренные ранее ответы ~7–8 s;
      оптимизация не выполнялась;
    - запись голоса не включается, анимации нет — source-фикс пути к модели
      внесён, но Frozen UI не подтверждён.
    Эти четыре пункта требуют отдельного UI/performance acceptance.

## 17. Git status

- HEAD: `a3608c8`.
- Branch: `master`.
- Новых commit/push в этом run нет.
- Рабочее дерево: untracked `1` (pre-existing), этот отчёт, а также
  незакоммиченные source-фиксы: `backend/agents/backup_agent.py`,
  `frontend/features/navigation/controller.py`, `frontend/jarvis_ui.py`,
  `frontend/features/voice/controller.py`, `frontend/tests/test_chat_flow.py`,
  `frontend/tests/test_voice_input.py`,
  `backend/tests/test_backup_agent_config.py`; staged файлов нет.
- Этот отчёт создан как рабочий документ; commit не выполнялся.

## 18. Следующие обязательные шаги

1. Закрыть P0 chat GUI: 5 новых чатов, Enter/кнопка, multiline/long/cyrillic/
   special, streaming UI, switch 3 чатов, restart 3 чатов.
2. Проверить self-learning UI: список, pinned, открытие, новое сообщение,
   restart.
3. Реализовать и проверить UI provider error recovery для 400/401/403/429/
   500/timeout/stream loss/malformed/empty response. Не заявлять PASS по API.
4. Закрыть GAME 5 циклов, вкладки, отправку запроса и ответ.
5. Проверить остальные модули matrix из раздела 7.
6. Решить, должен ли backup через Jarvis включать config/QSettings и секреты;
   если да — исправить backup agent и добавить regression test.
7. После закрытия P0/критических P1 собрать новый installer и повторить
   clean install/upgrade/data preservation.
8. Только после этого обновить вердикт; сейчас **NOT READY**.

## 19. Evidence paths

- User backup: `backups/JARVIS_AR_DEV_01_3_USER_20261121_224225/`
- User backup restore: `backups/_tools/restore_AR_DEV_01_3_USER_20261121_224225/`
- Test environment: `backups/_tools/AR_DEV_01_3_TEST_ENV/`
- Chat 5-cycle log: `backups/_tools/ar_dev_01_3_chat_accept.txt`
- Pin/delete log: `backups/_tools/ar_dev_01_3_chat_pin_delete.txt`
- Provider test log: `backups/_tools/ar_dev_01_3_provider_test.txt`
- FreeLLMAPI raw probe: `backups/_tools/ar_dev_01_3_freellm_raw.txt`
- GAME cycle attempt: `backups/_tools/ar_dev_01_3_game_cycles.json`
- Backup API/restore log: `backups/_tools/ar_dev_01_3_restore_api.txt`
- QSettings baseline: `backups/_tools/ar_dev_01_3_qsettings_before.reg`
