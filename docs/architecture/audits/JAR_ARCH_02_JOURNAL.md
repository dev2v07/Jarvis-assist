# JAR-ARCH-02 — единый журнал

**Начало:** 2026-11-21 00:59 MSK  
**Исходный HEAD:** `c0e24e865a97b599c34ca1330469b96be737fca8`  
**Резервная копия (pre-arch):** `backups/JARVIS_PRE_ARCH_20261121_001108` (58 748 content-файлов; SHA-256 58 748/58 748; 24 SQLite `ok`).  
**Правило:** без `git commit/push`; чужие незакоммиченные изменения не откатываются.

> **Post-checkpoint 2026-11-21:** архитектурная миграция зафиксирована в Git
> `c79c214`; создана новая полная backup
> `backups/JARVIS_ARCH_02_FULL_20261121_150728` (13 866 файла, 6.24 GB,
> content SHA-256 `eaee6ef8387416124de2b1d8582245b9cd6b63b45ddc746fe6952f09850a9bb1`,
> restore 0 ошибок). Старый pre-arch backup сохранён. AR-DEV-01 открыт в режиме
> readiness/roadmap; реализация не начиналась. Подробности — в
> `docs/architecture/audits/AR_DEV_01_FEATURE_READINESS.md`.

## Baseline (до изменений)

| Проверка | Результат |
|---|---|
| Backend suite | `Ran 238 tests`, `OK (skipped=2)`, 53.5 s |
| Frontend suite | `Ran 186 tests`, `OK`, 6.9 s |
| Git | 23 modified, 39 untracked, 0 staged; `+4217/−653` |
| Python | проект `3.11.9`; системный `3.14.2` |

## Task 1 — контрактные тесты и baseline

**Создано:**

- `backend/tests/test_contract_snapshot.py` — 93 API-маршрута, 6 таблиц ChatStore, канонические StoragePaths.
- `frontend/tests/test_contract_snapshot.py` — 44 QSettings-ключа, 20 `window.*` API, слоты `JarvisChatBridge`, группы `widget_settings`.
- `backend/tests/contracts/{api_routes.json,chat_schema.json}`.
- `frontend/tests/contracts/{qsettings_keys.json,chat_window_api.json,bridge_slots.json}`.
- `backups/_tools/generate_contracts.py` — read-only генератор снимков.

**Контракты:** маршруты/таблицы/колонки/ключи/`window.*` могут добавляться, но не удаляться и не переименовываться.

**Проверки:** backend contract 5 OK; frontend contract 6 OK. Полный baseline зафиксирован.

## Task 2 — Voice Runtime и commands.yaml

**Изменено:**

- `backend/computer_control.py` — `_commands_candidates()`, `_resolve_commands_file()`, `_load_commands()`; `commands.yaml` больше не читается фатально при импорте; кандидаты покрывают source, `_internal/voice_engine`, `_internal/backend/voice_engine`, `_MEIPASS`.
- `backend/services/voice_runtime.py` — `_dispatch_transcript()` не убивает microphone thread; `_fail_runtime()` завершает активную сессию и сохраняет точную ошибку; `turn_id` в логах/метриках; импорт `computer_control` для диалоговой реплики больше не выполняется; `confirmation`-ошибка не маскирует диалог.
- `packaging/build_windows.ps1` — `commands.yaml` добавлен в backend `--add-data` (позже перенесено в spec).

**Создано:** `backend/tests/test_voice_sequence.py` (7 тестов: frozen-layout resolver, missing file, wake → question, missing command module, dispatch recovery, session failure, turn_id).

**Проверки:** `test_voice_sequence` + `test_voice_runtime_isolated` — 19 OK. Живой микрофон не проверялся в этом шаге.

## Task 3 — CONFIG_HOME и FreeLLMAPI

**Изменено:**

- `backend/config.py` — `resolve_config_home()`: `JARVIS_CONFIG_HOME` → frozen `%LOCALAPPDATA%\Jarvis Assistant\config` → source `backend/config`; миграция старых `.env` без перезаписи непустых значений.
- `backend/services/config_service.py` — пустой `base_url`/model больше не затирает сохранённое; `enabled_providers` сохраняет ранее включённые профили; `test_llm_settings` использует сохранённый FreeLLMAPI URL.
- `frontend/jarvis_ui.py` — `AIProviderDialog` не даёт сохранить провайдера до успешной загрузки конфига (защита от молчаливого Ollama).

**Создано:** `backend/tests/test_config_home.py` (7 тестов: override, source/frozen paths, merge без перезаписи, empty URL, enabled union, test connection).

**Проверки:** `test_config_home` — 7 OK; provider tests обновлены под union.

## Task 4 — Account SQLite / единый data root

**Изменено:**

- `backend/services/storage_registry.py` — `resolve_backend_root()` (GUI и backend находят один `_internal`), `resolve_data_home()`, `resolve_storage_paths()`, `StoragePaths.from_data_home()`, `copy_sqlite_safely()`, `migrate_runtime_data()`, `migrate_legacy_account_state()`.
- `backend/config.py` — frozen `DATA_HOME = %LOCALAPPDATA%\Jarvis Assistant\data`; source остаётся `backend/data`; chat/account/filesystem/uploads/backups/logs вынесены из `dist` в frozen; миграция старых данных.
- `frontend/jarvis_ui.py` — account coordinator использует `resolve_storage_paths()`; старый `JarvisAssistant/backend/data/account_system` копируется в канонический путь с timestamp-backup.

**Создано:** `backend/tests/test_storage_account_path.py` (7 тестов: GUI/backend root, data home, source layout, runtime data migration, account migration, UI static contract).

**Проверки:** `test_storage_account_path` + `test_config_home` + `test_contract_snapshot` — OK. Полные suites: см. ниже.

## Task 5 — production packaging

**Изменено:**

- `packaging/build_windows.ps1` — pinned `backend\jarvis_env\Scripts\python.exe`, проверка ровно `3.11.9`, pre-build сохранение `data/config` в `backups/prebuild-user-data-<stamp>`, сборка через spec, проверка `_internal/voice_engine/commands.yaml`, restore pre-build state.
- `packaging/specs/JarvisBackend.spec` — spec с `SPECPATH`, model/sound/commands, `collect_all(vosk)`.
- `packaging/specs/JarvisAssistant.spec` — spec с assets/fonts/sound/commands/runtime hook.
- `packaging/Jarvis-Assistant.iss` — версия `0.2.0`.

**Результаты:**

- PyInstaller 6.22.3 установлен в `backend/jarvis_env`; сборка идёт только на Python 3.11.9 (проверка в build-скрипте).
- Backend artifact: `dist/JarvisBackend` — 1,75 ГиБ, 14 546 файлов; `_internal/voice_engine/commands.yaml`, `model_small`, `sound` присутствуют.
- GUI artifact: `dist_staging/JarvisAssistant` — 0,67 ГиБ, 3 683 файла (исключён тяжёлый backend-стек: TTS/trainer/torch/spacy/sklearn/…).
- Installer: `dist/Jarvis-Assistant-Setup.exe` — **839 335 051 байт**, SHA-256 `3d9b3bca94eef96b874409f7ce3b7b4d0cc60277a5b09e9ae46742d60722718a`, Inno Setup 6.7.3; собран штатным `packaging/build_windows.ps1` E2E.
- `commands.yaml`/config/data исключены из installer (`Excludes`), проверено: в установленном каталоге нет `.env`/`*.sqlite3`.
- Установка в `dist_install_test` и запуск установленного EXE: `/health` 200, 39 команд, LocalAppData config, account DB, `voice_last_error=""`, `tts_available=true`; деинсталляция выполнена.
- Frozen backend restart: первый и второй запуск healthy; FreeLLMAPI `base_url=http://127.0.0.1:31415/v1`, `model=gemini-3.7-flash`, `key_present=true`; `/settings/llm/test` → `ok=true`; `/settings/llm/models` → 329 моделей.
- Account migration: legacy 40 960 B → canonical 40 960 B; совпадают 6 таблиц, `account_schema=1`, `device_identity=1`, `integrity=ok`.
- Полные suites: backend **264 OK (2 skipped)**, frontend **192 OK**.

**Ограничения:** живой микрофон/последовательные голосовые реплики и слышимый Fish Audio не проверялись (нет аудиовхода в этом окружении); GUI проверен в offscreen-режиме (скриншот/клики — нет). `build_windows.ps1` запущен end-to-end (exit 0) с изолированными `dist_final`/`build_final`; final installer собран им.

## Контрольная точка стабилизации

- Backend suite: **264 OK (2 skipped)**; frontend suite: **192 OK**; контрактные снимки входят в оба прогона.
- Frozen backend (два запуска): `/health` 200, 39 команд, `runtime_env_path=%LOCALAPPDATA%\Jarvis Assistant\config\.env`, FreeLLMAPI `key_present=true`, `base_url=http://127.0.0.1:31415/v1`, `model=gemini-3.7-flash`, `voice_last_error=""`, TTS доступен; данные/сессии переживают рестарт.
- FreeLLMAPI: `/settings/llm/test` → `ok=true`; `/settings/llm/models` → 329 моделей.
- Account: legacy/canonical 40 960 B, 6 таблиц, `account_schema=1`, `device_identity=1`, `integrity=ok`.
- Frozen GUI (staging и установленный EXE): healthy, account DB создана, 39 команд, voice/TTS без ошибки.
- Installer установлен в отдельный каталог, запущен и удалён; в установленном каталоге нет `.env`/SQLite (исключены из installer).
- Git checkpoint: **`c79c214`** (`chore(architecture): finalize JAR-ARCH-02 modularization`), 169 files, +23 457/−9 762; push не выполнялся. После commit в рабочем дереве остаётся только pre-existing untracked `1`.

## Часть II — первый модульный срез

**Создано:**

- `frontend/app/diagnostics.py` — `ui_trace` (вынесен из `jarvis_ui.py`).
- `frontend/features/voice/dictation.py` — `VoiceDictationWorker`.
- `frontend/features/voice/status_client.py` — `VoiceStatusClient`.
- `frontend/features/chat/runtime_delta.py` — `RuntimeDeltaWorker` с явным `api_root`.

**Изменено:** `frontend/jarvis_ui.py` — импортирует новые модули, реэкспортирует имена для совместимости тестов; удалены локальные определения и `_ui_trace`; `jarvis_ui.py` сократился с 10 627 до 10 338 строк (31 → 28 классов). `packaging/specs/JarvisAssistant.spec` — hiddenimports новых модулей.

**Проверки:** frontend 192 OK; frozen GUI staging healthy; installer пересобран из staging без пользовательских данных.

**Дополнительный срез:**

- `frontend/app/paths.py` — общий `BASE_DIR`.
- `frontend/features/hud/panels.py` — геометрия панелей, назначения, форматы времени/даты.
- `frontend/features/iron/dialog.py` — `WidgetSettingsDialog` (IRON/HUD, CPU dots, калибровка).
- `frontend/features/weather/{dialogs,widgets}.py` — редактор/настройки и плавающая карточка погоды.
- `frontend/features/game/window.py` — `GameCoachWindow`, `GameHeaderBar`.
- `frontend/features/chat/dialogs.py` — `NativeVideoDialog`, настройки/профиль чата.
- `frontend/features/settings/glass.py` — `GlassPreferencesDialog`.
- `frontend/app/api.py` — единые `API_ROOT`/`API_URL`.
- `frontend/app/navigation.py` — `CurrentPageStack`.
- `frontend/features/chat/bridge.py` — `JarvisChatBridge` (QWebChannel).
- `frontend/features/chat/controller.py` — `ChatControllerMixin`: `send_command`, runtime deltas, cancel, request finished/failed/done, history load, chat settings/profile entry points.
- `frontend/app/network.py` — worker/bridge/`start_network_operation`/`short_model_list`.
- `frontend/features/settings/provider_dialog.py` — `AIProviderDialog`.
- `frontend/features/settings/switch.py` — `ProviderSwitch`; после этого в `jarvis_ui.py` остался только `JarvisUI`.
- `frontend/app/theme.py` — весь accent/glass/QSS-слой (`apply_theme`); `JarvisUI.apply_styles` делегирует в него.
- `frontend/features/weather/controller.py` — `WeatherMixin` (карточка, detached widget, OpenWeather API).
- `frontend/features/hud/controller.py` — `HudMixin` (fallback hit-testing, панельные кнопки, анкоринг диалогов).
- `frontend/features/game/controller.py` — `GameMixin`: игровая панель, сессии, история, отправка сообщений, геометрия окна.
- `frontend/pages/assistant/page.py` — композиция Assistant/HUD-страницы (START, HUD, TECH-A, панели).
- `frontend/pages/devices/page.py` — страница устройств/возможностей (карточки, camera snapshot, обновление статусов).
- `frontend/pages/shell.py` — композиция оболочки: sidebar, composer, chat page, page stack.
- `frontend/features/window/controller.py` — application-wide `eventFilter` (HUD fallback, chat viewports, calibration).
- `backend/api/routers/chat.py` — core `/chat` router с фабрикой зависимостей; `main.py` — композиция, startup/shutdown, 93/93 маршрута.
- `backend/api/routers/settings.py`, `backend/api/routers/system.py` — settings/health APIRouter.
- `backend/api/routers/voice.py` — 10 voice-маршрутов через `create_voice_router(...)`.
- `backend/api/routers/chat_sessions.py` — 7 маршрутов CRUD сессий чата.
- `backend/api/routers/devices.py` — backups + devices (4 маршрута).
- `backend/api/routers/runtime.py` — commands, runtime events/context, `/chat/cancel` (8 маршрутов).
- `backend/api/routers/chat_messages.py` — history/messages/media/reactions/pin (6 маршрутов).
- `backend/api/routers/app_server.py` — JSON-RPC + WebSocket.
- `backend/api/routers/knowledge.py` — knowledge/mentor/music/DAW/mixing/coding (49 маршрутов).
- `backend/api/routers/hardware.py` — `/hardware/settings`.
- `main.py` подключает их через `include_router`; **93/93 API-маршрута** находятся в router-модулях (92 HTTP + WebSocket), `main.py` — только composition/startup/shutdown.
- `frontend/features/chat/widgets.py` — `MessageBubble`, `ChatItemWidget`, `OpaqueWebSurface`.
- `frontend/features/hud/buttons.py` — `RotatablePanelButton`, `TechActionButton`, `AnimatedPanelIconButton`.
- `frontend/features/capabilities/card.py` — `CapabilityCard`.
- `frontend/features/assistant/start_button.py` — `StartButton`.
- `frontend/pages/settings/page.py` — Settings hub (264 строки): навигация, scroll host, `section_page`, композиция секций; зависимости внедряются параметрами, без цикла с `jarvis_ui`.
- `frontend/pages/settings/sections/*.py` — **12 секционных модулей**: general, account, notifications, iron, weather, ai, voice, commands, personalization, privacy, data, chat. История чатов остаётся отдельной страницей, которую хаб добавляет в stack (13-я секция).

**Исправление lifecycle:** `NetworkOperationBridge` больше не parent-ится к диалогу-владельцу. Раньше уничтожение диалога во время in-flight запроса удаляло bridge, и queued-сигнал из Python-потока приводил к native access violation в полном frontend suite. После исправления suite стабилен.

**Финальные метрики:** `jarvis_ui.py` — **1 805 строк, один класс `JarvisUI`** (было 10 627/31 в начале Части II); Settings hub — **264 строки**, **13 секций** (12 модулей + history page); chat controller — 429 строк; chat sessions — 616 строк; game controller — 817 строк; voice controller — 597 строк; shell — 563 строки; navigation — 103 строки; window lifecycle/eventFilter — отдельные модули; network/theme/weather/HUD/game/voice/chat вынесены. Frontend: **192 OK в общем прогоне**; native Qt teardown crash устранён (thread-safe queue + GUI QTimer вместо сигналов из requests-потока). Backend: **264 OK (2 skipped)**; **93/93 маршрута** в 11 router-модулях, `main.py` — **374 строки**. OpenAPI baseline/current: 88 paths / 92 HTTP operations / 18 schemas, missing/extra 0. Frozen GUI/backend и установленный EXE healthy; installer собран штатным скриптом, установка + повторная установка проверены.

## AR-DEV-01.1 regression recovery 2026-11-21

- BUG-001: AI section used undefined `self` for `AIProviderDialog`; fixed to
  `owner`, added `time`.
- BUG-002: GAME controller lost `re`/`winreg`/`html`; fixed.
- BUG-003/004/005/006: chat sessions lost `json`/`os`/`uuid`; chat controller lost
  `time`/`threading`; voice controller lost `time`; fixed.
- Weather: detached widget lost `FloatingWeatherWidget` import; fixed.
- Source chat A–D PASS; frontend **197 OK**, backend **265 OK (2 skipped)**.
- Frozen installer **839 334 607 B**, SHA-256
  `f00444bcf5758147712f8506fdc6f8bec05cc96d902fd9851ff42092f61527a4`;
  install/upgrade data sentinel and chat history preserved; frozen chat/provider
  API, Settings/AI dialog, GAME-open, GAME close/reopen and detached weather
  widget PASS.
- Changes committed as **`b421d86`**; no push.

## Live acceptance 2026-11-21

- Voice: start/stop + три цикла — **PASS**, сессии закрываются, `last_error=""`.
  Команды 1/2/3 и recovery после речевой ошибки — **BLOCKED** (нет живого диктора).
- Fish Audio: реальный синтез — **PASS** (167 980 B, 1.9 s, RMS 0.09081), playback
  call — **PASS**, фактическая слышимость — **BLOCKED**.
- Chat: create/send/response/history/switch/delete/restart — **PASS**; runtime
  streaming events (`message.delta`, `turn.completed`) — **PASS**; visual chat — PASS.
- HUD/Settings: main, HUD, Desk/fullscreen и все 13 секций — **PASS** (visual
  screenshots); GAME/анимация/позиционирование/save-restore — **BLOCKED**.
- BACKUP: тестовый датасет — **PASS** (zip, 3/3 SHA-256, SQLite integrity, restore);
  реальный backup пользовательских данных не запускался.
- System tray: hide-to-tray и second-launch restore — **PASS**; Exit через tray —
  **BLOCKED**.
- Найден и исправлен packaging-дефект Silero VAD (`silero_vad.data`), после
  пересборки voice stop больше не оставляет ошибку.
