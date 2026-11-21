# JAR-ARCH-02 — отчёт о стабилизации

**Дата:** 2026-11-21  
**Исходный HEAD:** `c0e24e865a97b599c34ca1330469b96be737fca8`  
**Подробный журнал:** `docs/architecture/audits/JAR_ARCH_02_JOURNAL.md`  
**Checkpoint commit:** `c79c214`  
**Полная backup:** `backups/JARVIS_ARCH_02_FULL_20261121_150728`  
**Коммиты:** локальный checkpoint создан; push не выполнялся.

## Итог пяти задач

| Задача | Результат |
|---|---|
| 1. Контракты/baseline | 93 API-маршрута, 6 таблиц ChatStore, 44 QSettings-ключа, 20 `window.*`, слоты bridge зафиксированы JSON-снимками и тестами. Baseline: backend 238 OK, frontend 186 OK. |
| 2. Voice Runtime / commands.yaml | Надёжный resolver для source/`_internal`/`_MEIPASS`; загрузка YAML не фатальна; диалог не зависит от импорта `computer_control`; ошибка больше не маскируется; `turn_id`; recovery завершает сессию. 7 regression-тестов + 12 существующих voice. |
| 3. CONFIG_HOME / FreeLLMAPI | Единый `CONFIG_HOME` (`%LOCALAPPDATA%\Jarvis Assistant\config` frozen), merge старых `.env` без перезаписи; пустой URL не затирает сохранённый; enabled-провайдеры не отключаются; UI не сохраняет до загрузки конфига. 7 тестов. |
| 4. Account split-brain | `resolve_backend_root`/`resolve_storage_paths`/`resolve_data_home`; GUI и backend используют один `_internal`/LocalAppData; account DB мигрирует с timestamp-копией; chat/account/uploads/backups/logs вынесены из `dist`. 7 тестов. |
| 5. Packaging | Python 3.11.9 pinned; PyInstaller 6.22.3 в проектном venv; spec-файлы; `commands.yaml`, model, sound, assets; TTS/trainer исключены как необязательный fallback; pre-build backup данных; installer 0.2.0 с исключением пользовательских данных. |

## Проверки

- Backend: **264 OK (2 skipped)**.
- Frontend: **192 OK**.
- Контрактные снимки: 5 backend + 6 frontend OK.
- Frozen backend: два запуска healthy; 39 команд; `runtime_env_path` в LocalAppData; FreeLLMAPI key/base/model сохранены; `/settings/llm/test` → `ok=true`; `/settings/llm/models` → 329; `voice_last_error=""`; TTS доступен.
- Frozen GUI: staging и установленный EXE healthy; account DB есть; 39 команд; voice/TTS без ошибки.
- Account: legacy/canonical по 40 960 B, 6 таблиц, schema=1, device_identity=1, integrity=ok.
- Installer: `dist/Jarvis-Assistant-Setup.exe`, **839 334 607 байт**, SHA-256 `f00444bcf5758147712f8506fdc6f8bec05cc96d902fd9851ff42092f61527a4`; собран штатным `build_windows.ps1` E2E (включая `silero_vad.data` и AR-DEV-01.1 import fixes); установка, запуск, повторная установка поверх и удаление в `dist_install_regression` проверены; sentinel LocalAppData и chat history сохранились; `.env`/SQLite в установленном каталоге отсутствуют.

## Изменённые/созданные файлы (основное)

**Backend:** `config.py`, `computer_control.py`, `main.py`, `services/config_service.py`, `services/storage_registry.py`, `services/voice_runtime.py`, `services/filesystem_service.py`, `services/file_operation_service.py`, `services/sysadmin_service.py`, `voice_engine/tts.py`.

**Frontend:** `jarvis_ui.py`, новые `app/diagnostics.py`, `features/chat/runtime_delta.py`, `features/voice/{dictation,status_client}.py`.

**Packaging:** `build_windows.ps1`, `specs/JarvisBackend.spec`, `specs/JarvisAssistant.spec`, `Jarvis-Assistant.iss`.

**Tests:** `backend/tests/{test_contract_snapshot,test_voice_sequence,test_config_home,test_storage_account_path}.py`, `frontend/tests/test_contract_snapshot.py`, обновлены provider/worker/silent-error тесты.

**Docs:** `JAR_ARCH_02_STAGE0_20261121.md`, `JAR_ARCH_02_JOURNAL.md`, этот отчёт.

## Сохранённые контракты

- HTTP-маршруты и `/chat` semantics не менялись; API-снимок проходит.
- SQLite-схемы ChatStore/Account не менялись; данные мигрируются копированием.
- QSettings-ключи не переименованы; добавлены только внутренние поля миграции.
- Fish Audio, Voice Engine, Sleep/Wake, LLM fallback, Planner/Executor, Knowledge Library не переписывались.
- `window.*` API `chat.html` сохранён.

## Ограничения

- Живой микрофон и последовательные голосовые реплики не проверялись: в окружении нет аудиовхода; проверены unit-сценарии и frozen `/voice/status`.
- Слышимый Fish Audio не проверялся; проверены `tts_available=true` и `/settings/llm/test` для FreeLLMAPI.
- GUI проверен в offscreen-режиме; визуальные скриншоты/клики не выполнялись.
- `build_windows.ps1` проверен синтаксически; артефакты собраны прямыми вызовами spec. Полный end-to-end build-скрипт требует закрытого работающего `dist` (текущий Jarvis не останавливался).
- TTS/trainer (XTTS fallback) исключены из frozen backend; Fish Audio остаётся основным путём.

## Git

- 29 modified, 51 untracked (включая ранее существовавшие изменения и новые модули/тесты/документы).
- `git diff --shortstat`: 29 files changed, +4387/−2045.
- `git diff --check`: OK.
- `git commit/push` не выполнялись; исходная резервная копия не перезаписывалась.

## Следующая часть

Часть II начата: `diagnostics`, voice dictation/status и runtime-delta worker вынесены. Остаются HUD/IRON, 13 секций Settings, chat controller/bridge, weather/game/profile/account, навигация и тема; backend-роутеры пока в `main.py`. Перенос продолжается по strangler-плану без изменения внешнего вида.
