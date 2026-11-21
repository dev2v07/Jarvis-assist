# JAR-ARCH-02 — FINAL ARCHITECTURE REPORT

Дата: 2026-11-21  
Исходный HEAD: `c0e24e865a97b599c34ca1330469b96be737fca8`  
Резервная копия: `backups/JARVIS_PRE_ARCH_20261121_001108`  
Коммиты: не выполнялись.

## Итог

Стабилизация JAR-REG-06/JAR-ARCH-01 и модульная миграция JAR-ARCH-02 завершены
настолько, насколько это проверяемо в текущем окружении. **JAR-ARCH-02 не
объявляется полностью принятым по live-сценариям**: живой микрофон, слышимый
Fish Audio и визуальная приёмка остаются ручными проверками.

## Frontend

- `frontend/jarvis_ui.py`: **1 805 строк**, один класс `JarvisUI`.
  Отвечает за: инициализацию, theme/accent/hardware настройки, `_run_network_operation`
  orchestration, chat model selection, account/profile, tray attach, оставшиеся
  window-события.
- `frontend/pages/`: `shell.py` (534), `assistant/page.py`, `devices/page.py`,
  `settings/page.py` (261) и **12 секционных модулей**; history page — 13-я
  секция.
- `frontend/features/`: chat (controller 430, sessions 601, bridge, dialogs,
  widgets, runtime_delta), voice (controller 576, dictation, status, widget),
  weather (controller/dialogs/widgets), IRON, HUD (panels/buttons/controller),
  GAME (window/controller 794), settings (provider dialog/switch/glass),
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
- Installer: **839 335 051 байт**, SHA-256
  `3d9b3bca94eef96b874409f7ce3b7b4d0cc60277a5b09e9ae46742d60722718a`.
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
| BACKUP | Тестовый датасет: zip/3 SHA-256/SQLite integrity/restore — **PASS**; реальные user data не копировались |
| System Tray | Hide-to-tray/second launch restore — **PASS**; Exit через tray — **BLOCKED** |
| Account | Автоматически: storage/account tests + frozen smoke |
| FreeLLMAPI | Final frozen provider test `ok=true`, 329 моделей — PASS |
| Ollama | Frozen health/warmup `ready` — PASS |
| Knowledge Library | Backend knowledge tests — PASS |
| Fish Audio | Реальный синтез/файл/playback call — **PASS**; слышимость — **BLOCKED** |
| Sleep/Wake | Backend voice sleep/wake tests — PASS |

## Git

- 33 modified, 58 untracked.
- `git diff --shortstat`: 33 files, `+3924/−9762`.
- Commit/push не выполнялись; исходная backup не перезаписывалась.

## Документы

- `docs/architecture/audits/JAR_ARCH_02_STAGE0_20261121.md`
- `docs/architecture/audits/JAR_ARCH_02_JOURNAL.md`
- `docs/architecture/audits/JAR_ARCH_02_STABILIZATION_REPORT.md`
- `docs/architecture/audits/JAR_ARCH_02_PACKAGE_DECISION.md`
- `docs/HANDOFF_ASSIST.md`
- этот отчёт.
