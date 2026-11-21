# JAR-ARCH-02 — FINAL ARCHITECTURE REPORT

Дата: 2026-11-21  
Исходный HEAD: `c0e24e865a97b599c34ca1330469b96be737fca8`  
Checkpoint commit: `c79c214` (`chore(architecture): finalize JAR-ARCH-02 modularization`)  
Полная backup: `backups/JARVIS_ARCH_02_FULL_20261121_150728`  
Backup content SHA-256: `eaee6ef8387416124de2b1d8582245b9cd6b63b45ddc746fe6952f09850a9bb1`  
Production installer: `dist/Jarvis-Assistant-Setup.exe`, 839 334 607 bytes, SHA-256 `f00444bcf5758147712f8506fdc6f8bec05cc96d902fd9851ff42092f61527a4`

## Итог

Стабилизация JAR-REG-06/JAR-ARCH-01 и модульная миграция JAR-ARCH-02 завершены
и зафиксированы в Git checkpoint `c79c214`. Новая полная backup проверена
restore-тестом. **Live-сценарии, требующие живого диктора, слышимого TTS, Game UI
и tray Exit, остаются BLOCKED**; AR-DEV-01 открыт только для readiness/roadmap,
реализация функций не начиналась.

## Frontend

- `frontend/jarvis_ui.py`: **1 805 строк**, один класс `JarvisUI`.
  Отвечает за: инициализацию, theme/accent/hardware настройки, `_run_network_operation`
  orchestration, chat model selection, account/profile, tray attach, оставшиеся
  window-события.
- `frontend/pages/`: `shell.py` (563), `assistant/page.py` (107),
  `devices/page.py` (162), `settings/page.py` (264) и **12 секционных модулей**;
  history page — 13-я секция.
- `frontend/features/`: chat (controller 429, sessions 616, bridge, dialogs,
  widgets, runtime_delta), voice (controller 597, dictation, status, widget),
  weather (controller/dialogs/widgets), IRON, HUD (panels/buttons/controller 415),
  GAME (window/controller 817), settings (provider dialog/switch/glass),
  capabilities, assistant, window (eventFilter/lifecycle), navigation.
- `frontend/app/`: paths, api, network, diagnostics, theme, navigation.
- `frontend/platform` и `frontend/services` **не созданы как top-level пакеты**:
  это архитектурно задокументировано в
  `docs/architecture/audits/JAR_ARCH_02_PACKAGE_DECISION.md`. Их ответственности
  реализованы в `features/window` и `app/network`; буквальный перенос требует
  перевода всех импортов на `frontend.*`.

## Backend

- `backend/main.py`: **374 строки** — FastAPI, CORS, регистрация 11 routers,
  startup/shutdown, `app_server` composition. Классов и route handlers нет.
- **93/93 API-маршрута**: 92 HTTP + 1 WebSocket `/app-server/ws`.
- 11 router-модулей: settings, system, voice, chat_sessions, devices, runtime,
  chat_messages, app_server, knowledge, hardware, chat.
- OpenAPI до/после: baseline из `git show HEAD:backend/main.py` дал **88 paths /
  92 HTTP operation / 18 schemas**; текущее приложение — те же **88/92/18**,
  missing/extra = 0. WebSocket `/app-server/ws` не входит в OpenAPI и даёт
  суммарно **93** маршрута.
- Planner/Executor и остальные агенты не переписывались; backend suite проходит.

## Тесты

| Проверка | Результат |
|---|---|
| Backend full suite | **264 OK (2 skipped)** |
| Frontend full suite, один процесс | **192 OK** |
| Frontend по модулям | 192 OK (исторически; общий прогон теперь тоже проходит) |
| compileall изменённых каталогов | OK |
| `git diff --check` | OK |

**Причина прежнего native Qt teardown crash:** `NetworkOperationWorker` эмитил
Qt-сигналы непосредственно из Python `requests`-потока; при массовом teardown
QWebEngine/owner-диалогов это приводило к аварийному завершению. Исправлено:
worker складывает результат в `queue.Queue` через direct-соединения, GUI-side
`QTimer` забирает его и вызывает bridge только в GUI-потоке. Пользовательское
поведение не менялось.

`compileall backend frontend core` всё ещё сообщает 3 **несвязанных старых**
дефекта: vendor test `backend/device_env/.../text_embedder_test.py` (недопустимый
Unicode) и два генератора `backend/knowledge3/generate_*` (IndentationError).
Изменённые каталоги компилируются без ошибок.

## Packaging

- Штатный `packaging/build_windows.ps1` запущен end-to-end с изолированными
  `JARVIS_DIST_DIR=dist_final`, `JARVIS_BUILD_DIR=build_final`; exit code **0**.
  Использован Python **3.11.9**.
- В скрипт добавлены env-overrides и корректная обработка native stderr
  PyInstaller (иначе PowerShell `$ErrorActionPreference=Stop` прерывал сборку).
- Frozen backend: два запуска healthy, 39 команд, LocalAppData config,
  FreeLLMAPI key/base/model сохранены, account DB, voice error пуст.
- Отдельный FreeLLMAPI test: `/settings/llm/test` → `ok=true`, `/settings/llm/models`
  → **329 моделей**.
- Frozen GUI: healthy, 39 команд, account DB, TTS доступен.
- Installer: **839 334 607 байт**, SHA-256
  `f00444bcf5758147712f8506fdc6f8bec05cc96d902fd9851ff42092f61527a4`.
- Установка в `dist_install_final3`, запуск, **повторная установка поверх** и
  удаление проверены. Sentinel в LocalAppData сохранился после upgrade; сессия и
  Account DB сохранились. `.env`/SQLite/пользовательские данные в установленном
  каталоге отсутствуют.
- Live voice test выявил и подтвердил дефект упаковки: после stop frozen backend
  падал с `ModuleNotFoundError: silero_vad.data`. В `JarvisBackend.spec` добавлен
  `collect_all("silero_vad")`; после пересборки три цикла start/stop проходят,
  `last_error=""`, сессия закрывается.

## Acceptance matrix

| Сценарий | Статус |
|---|---|
| Все top-level pages / shell | Визуально: main/chat/fullscreen — **PASS**; остальные pages — smoke |
| 13 Settings sections | Визуально открыты все 13 — **PASS** (contact sheet) |
| Chat и история | Create/send/response/history/switch/delete/restart — **PASS**; streaming events — **PASS**; визуально — **PASS** |
| Voice runtime и диктовка | Start/stop и 3 цикла — **PASS**; живые команды/живой микрофон — **BLOCKED** |
| IRON Widget / HUD | Визуально HUD/Desk — **PASS**; GAME/анимация/позиционирование — **BLOCKED** |
| GAME | Автоматически: UI/unit; визуально — **BLOCKED** |
| SYSADMIN | Автоматически: backend tests — PASS |
| FILE | Автоматически: backend tests — PASS |
| BACKUP | Полная backup с user data/secrets: 13 866 файла, restore 0 ошибок, SQLite `ok` — **PASS**; старый pre-arch backup сохранён (BLOCKED удаление) |
| System Tray | Hide-to-tray/second launch restore — **PASS**; Exit через tray — **BLOCKED** |
| Account | Автоматически: storage/account tests + frozen smoke |
| FreeLLMAPI | Final frozen provider test `ok=true`, 329 моделей — PASS |
| Ollama | Frozen health/warmup `ready` — PASS |
| Knowledge Library | Backend knowledge tests — PASS |
| Fish Audio | Реальный синтез/файл/playback call — **PASS**; слышимость — **BLOCKED** |
| Sleep/Wake | Backend voice sleep/wake tests — PASS |

## Checkpoint backup

- Path: `backups/JARVIS_ARCH_02_FULL_20261121_150728`
- 13 866 content files; 6 240 242 464 bytes (6.24 GB); includes `.env`,
  `backend/config/.env`, `backend/dev.env`, QSettings export, user data,
  SQLite stores and the production installer.
- Content SHA-256: `eaee6ef8387416124de2b1d8582245b9cd6b63b45ddc746fe6952f09850a9bb1`
- Restore test: full copy to
  `backups/_tools/restore_JARVIS_ARCH_02_FULL_20261121_150728`; 13 866/13 866
  SHA-256 checked, 0 errors; three SQLite stores `integrity_check=ok`.
- Excluded: `.git`, venvs, caches, `dist*`, `build*`, external/models. This is a
  full project/user-data checkpoint, not a Git clone.

## Git

- Branch: `master`; architecture commit: `c79c214`
  (`chore(architecture): finalize JAR-ARCH-02 modularization`).
- Follow-up documentation commits: `b86f2c8`, `663dc3d`, `53b5e86`; not pushed.
- Regression recovery commit: `b421d86`
  (`fix: restore post-migration chat, providers, GAME and weather`); not pushed.
- Staged/committed: 169 files, 23 457 insertions, 9 762 deletions.
- Working tree: only pre-existing untracked `1` (not committed); build/staging
  directories are ignored. Push not performed.
- Old backup `backups/JARVIS_PRE_ARCH_20261121_001108` retained; it contains
  pre-arch `runtime/dist`, historical databases and registry state not equivalent
  to the new source/user-data checkpoint. Deletion is **BLOCKED pending owner
  confirmation**.

## AR-DEV-01.1 regression recovery

После checkpoint обнаружены и исправлены incomplete-import регрессии в
вынесенных UI-модулях: AI section (`owner`/`time`), GAME (`re`/`winreg`/`html`),
chat sessions (`json`/`os`/`uuid`), chat controller (`time`/`threading`), voice
status (`time`) и weather widget (`FloatingWeatherWidget`). Chat-сценарии
new/send/response/stream/switch/restart проверены в source; frozen chat/provider
API, Settings/AI dialog, GAME window и detached weather widget проверены;
frozen GAME close/reopen также PASS. Подробный отчёт и доказательства:
`docs/architecture/audits/AR_DEV_01_1_REGRESSION_AUDIT.md`.
Изменения закоммичены как **`b421d86`**; push не выполнялся.

## AR-DEV-01

Stage is **open for Feature Development**, with implementation deliberately not
started. Current module map, verified reuse, technical debt and the prioritized
5-task roadmap are in
`docs/architecture/audits/AR_DEV_01_FEATURE_READINESS.md`.

## Документы

- `docs/architecture/audits/AR_DEV_01_FEATURE_READINESS.md`
- `ARCHITECTURE.md`
- `docs/architecture/audits/JAR_ARCH_02_JOURNAL.md`
- `docs/architecture/audits/JAR_ARCH_02_STABILIZATION_REPORT.md`
- `docs/architecture/audits/JAR_ARCH_02_PACKAGE_DECISION.md`
- `docs/HANDOFF_ASSIST.md`
- этот отчёт.
