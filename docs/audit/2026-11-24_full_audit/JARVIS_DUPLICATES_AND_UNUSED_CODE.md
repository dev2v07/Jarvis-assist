# JARVIS — Duplicates and Unused Code (2026-11-24)

Режим read-only. Одинаковое имя файла не считалось доказательством дублирования: для каждого кандидата
проверялись импорты/вызовы (`git grep` по `import`/`from`, `.spec`, строковым импортам, HTML/JS).

## 1. Неподключённые модули (0 импортов из рабочего кода)

| Модуль | Назначение | Можно считать устаревшим? | Комментарий |
|---|---|---|---|
| `backend/voice_engine/wakeword_engine.py` | openwakeword wake-word | Нет, решение владельца | Wake реализован фразой в `VoiceRuntime._is_wake_phrase`; движок не подключён |
| `backend/account/application/mode_coordinator.py` | режимы аккаунта | Вероятно | Нет вызовов; часть незавершённой sync-архитектуры |
| `backend/account/application/import_preview_service.py` | предпросмотр импорта | Вероятно | Нет вызовов |
| `backend/account/ports/{credential_store,mapping_store,outbox_store}.py` | протоколы (ports) | Нет | Интерфейсы без реализаций-потребителей; sync не реализован |
| `backend/core/modes.py` | режимы ассистента | Вероятно | Дублирует понятие `session mode` в ChatStore |
| `backend/services/state_store.py` | хранилище состояния | Да (после теста) | По умолчанию указывает на ту же chat-БД |
| `backend/services/ollama_task_contract.py` | контракт задач Ollama | Да (после теста) | 0 ссылок |
| `backend/tools.py` | легаси-инструменты | Вероятно | 0 ссылок |
| `backend/module/{authenticator,models_server,project_manager,token_utils,awesome_chat}.py` | легаси HuggingGPT/лицо | Да | Зависимости `mediapipe/diffusers/tiktoken` не установлены; `vision_agent` импортирует несуществующий `services.awesome_chat` |
| `core/jarvis_api.py` | легаси FastAPI `/command` | Да | Второй app на порту 8000 |
| `backend/knowledge3/generate_audio_cards.py`, `generate_programming_audio.py` | генераторы | Сломаны | SyntaxError; не импортируются |

CLI-утилиты `voice_engine/build_voice_library.py`, `generate_*`, `repair_voice_library_paths.py`, `seed_semantic_variation_queue.py`,
`voice_variation_audit.py`, `utils/benchmark.py` — запускаются вручную, это не мёртвый код.

## 2. Неподключённые функции и маршруты

- **58 маршрутов локального backend без потребителя во frontend**: 49 в `api/routers/knowledge.py`
  (knowledge/music/audio/DAW/mixing/mastering/guitars/psychology/literature/mentor/coding), `/voice/library`, `/voice/knowledge`,
  `/commands/catalog|index|applications`, `/runtime/providers`, `POST /runtime/context`, `POST /app-server/rpc`, `WS /app-server/ws`.
  Вызываются только тестами.
- **Account server** (`backend/account_server/api.py`, 17 маршрутов `/auth/*`, `/account/*`) — отдельный сервис; клиент `account/application/auth_client.py` обращается к нему по URL. Развёрнутого сервера не обнаружено → вход/устройства/сессии работают только если сервер поднят отдельно.
- `MemoryAgent.extract_facts` — сообщение `extract_facts` никто не отправляет; к тому же `store_fact` получает dict вместо str.
- `ExecutorAgent` ветка `requires_permission` → несуществующий `_build_permission`; планировщик флаг не выставляет.
- `VisionAgent` AI-режим — недостижим (импорт падает).

## 3. Дублирующиеся реализации

| Что | Где | Вывод |
|---|---|---|
| Два API истории чата | `GET /chat/history` (Python UI) и `GET /api/messages` (HTML-чат) | Две обёртки одного ChatStore с разными форматами |
| Два механизма «живых» обновлений | Python `RuntimeDeltaWorker` (`/runtime/events`) и JS polling `/api/messages?after_id=` | Два независимых опроса одного хода |
| Два FastAPI-приложения | `backend/main.py` и `core/jarvis_api.py` | Второе — мёртвое |
| Две реализации диктовки/микрофона | Composer dictation (`features/voice/dictation.py`, Vosk в UI-процессе) и Voice Chat (`VoiceRuntime` в backend) | Нет общего владельца микрофона |
| `open_settings` / `open_system_settings` | `backend/computer_control.py:233/240` | Идентичные тела (AST-хеш) |
| `_animate_panel_state` ×2 | `frontend/features/hud/buttons.py:26` и `:160` | Второе определение перекрывает первое |
| 4 PyInstaller spec в корне | `JarvisAssistant.spec`, `JarvisAssistantFinal.spec`, `JarvisBackend.spec`, `JarvisTrayTest.spec` + `packaging/` | Неясно, какая спецификация — production |
| Несколько виртуальных окружений | `backend/jarvis_env`, `backend/device_env`, `backend/voice_engine/venv`, `external/gpt_sovits_win_env` + системные Python 3.11/3.14 | Дубли пакетов (torch и др.), риск запуска не тем интерпретатором (см. A24-004) |
| Резервирование `.env` | `backend/config/env.pre-freellmapi-20261119.bak` (в дереве проекта, игнорируется git) | Секреты в открытом файле внутри проекта |

## 4. Устаревшие/временные артефакты в корне проекта (не код, но шум)

`.docx_qa_phase4_20261115`, `.tmp_docx_render_ui_20261116`, `.tmp_project_map_render*`, `_docx_render_overlay`,
`1793364137.5631628.pth`, `1793371020.0343733.pth`, `1` (лог launcher), `rocm-installer`, `tech-a`, `hey_jarvis.md`,
`espeak-ng-1.52.0.tar.gz` (tracked, 16.9 MiB). Размеры — в `JARVIS_DISK_INVENTORY.md`.

## 5. Статистика статанализа

- Неиспользуемые импорты: 387 (топ: `frontend/jarvis_ui.py` 35, `backend/main.py` 6, `features/voice/controller.py` 5, settings sections по 3–5).
  Часть в `jarvis_ui.py` может быть ре-экспортом для тестов — удалять только после проверки.
- `from PySide6.* import *`: 78 (основная причина ~815 «ложных» ошибок pyright и того, что регрессии вида A24-001 не видны в IDE).
- `except …: pass`: 61; bare `except`: 3.
