# JAR-ARCH-02. Этап 0 — аудит текущей архитектуры Jarvis

**Дата:** 2026-11-21, 00:05–00:25 MSK  
**Репозиторий:** `C:\projects\Jarvis`  
**Ветка:** `master` → `origin/master`  
**Git HEAD:** `c0e24e865a97b599c34ca1330469b96be737fca8`  
**Рабочее дерево:** 23 modified, 39 untracked, 0 staged, stash отсутствует; `git diff --stat` = 23 файла, `+4217 / −653`.  
**Режим:** только чтение исходников и runtime-проб; сборка, `git commit/push`, изменение настроек, БД и файлов проекта не выполнялись.  
**Артефакты этапа:** резервная копия `backups/JARVIS_PRE_ARCH_20261121_001108/`, этот отчёт, read-only инструменты `backups/_tools/`.

> Отчёт фиксирует **фактическое текущее состояние**, а не целевое. Все выводы, помеченные «подтверждено», имеют ссылку на файл/строку или на живой ответ API. Неподтверждённые места помечены явно.

---

## 1. Резюме

Jarvis сегодня — это **два процесса и три UI-поверхности**:

1. `JarvisBackend.exe` / `backend/main.py` — FastAPI на `127.0.0.1:8000`, 93 маршрута, сервисы, агенты, VoiceRuntime, SQLite.
2. `JarvisAssistant.exe` / `frontend/jarvis_ui.py` — PySide6-окно на 10 602 строки, 31 класс, HUD, настройки, диалоги, трей.
3. `frontend/assets/CHAT/chat.html` — отдельный WebEngine-рендерер на 3 002 строки, 122 JS-функции, связанный с PySide через `QWebChannel` и HTTP.

Главные выводы этапа:

- **Резервная копия создана и проверена:** 58 752 файла, 12 550 190 280 байт (11,69 GiB), SHA-256 полного прохода 58 748/58 748, 24 SQLite `integrity_check = ok`, 0 расхождений.
- **Статических циклических импортов среди 184 first-party модулей не найдено** (220 рёбер, 0 SCC). Проблема не в import-циклах, а в **дублировании источников истины, god object и runtime-связях**.
- **`frontend/jarvis_ui.py` — фактический монолит:** класс `JarvisUI` — 7 413 строк, 220 методов, 183 атрибута; `build_ui` — 1 777 строк; `apply_styles` — 748 строк; 45 методов смешивают UI и HTTP/JS.
- **`chat.html` — второй монолит:** 2 440 строк JS в одном scope, 0 ES-модулей/IIFE, 20 глобальных `window.*`, 122 функции.
- **UI обходит API-границу:** `jarvis_ui.py` напрямую импортирует `backend.account.*` и `backend.services.storage_registry`, читает `commands.yaml` и `backend/config/.env`, добавляет `backend/` в `sys.path`.
- **Подтверждён корневой дефект Voice Runtime в frozen-сборке:** `computer_control.py:28-37` открывает `_internal/voice_engine/commands.yaml` при импорте, а сборка кладёт файл в `_internal/backend/voice_engine/commands.yaml`. Живой `/voice/status` вернул `confirmation: [Errno 2] ... commands.yaml`; из-за этого первая реплика после wake («Да, сэр») проходит, а следующий вопрос обрывается.
- **FreeLLMAPI не «потерян» физически:** ключ (59 символов) и `base_url` есть в `backend/config/.env`, но frozen-приложение читает другой файл — `_internal/config/.env`, где ключа и URL нет. Плюс `save_llm_settings` схлопывает `enabled_providers` до `[provider]` и позволяет пустому `base_url` затереть сохранённый.
- **Packaging не воспроизводим и расщепляет данные:** сборка идёт системным Python 3.14 (артефакты `cp314`), тогда как проект — 3.11.9; конфиг, БД, `commands.yaml` и ассеты лежат в разных местах для source- и frozen-запуска; `--clean` стирает runtime-конфиг при пересборке.
- **Целевая структура и поэтапный план миграции** предложены в разделах 13–14. Ничего из этого не внедрялось.

---

## 2. Этап 0.1 — резервная копия

### 2.1. Расположение и объём

| Параметр | Значение |
|---|---|
| Путь | `C:\projects\Jarvis\backups\JARVIS_PRE_ARCH_20261121_001108` |
| Начало / конец | 2026-11-21 00:11:08 / 00:15:29 MSK |
| Файлов всего | **58 752** (58 748 content + 4 manifest) |
| Байт всего | **12 550 190 280** (11,69 GiB) |
| Content-файлов | 58 748 |
| Content-байт | 12 541 089 471 |
| Manifest | `manifests/MANIFEST.json`, `SHA256SUMS.txt`, `EXCLUSIONS.md`, `BACKUP_README.md` |

Состав:

```
JARVIS_PRE_ARCH_20261121_001108/
  source/{backend,frontend,core,docs,packaging}/   исходники без venv/__pycache__
  user_data/data/                                  knowledge, WAV, индексы
  runtime/dist/                                    текущая frozen-сборка + installer
  repo_metadata/{.git,.serena,git_*}               история и Serena-конфиг
  root/                                            корневые файлы проекта
  config/                                          QSettings + HKCU\Environment (.reg)
  databases/                                       24 SQLite-копии (backup API)
  manifests/                                       MANIFEST, SHA256, exclusions, README
```

### 2.2. Проверка

| Проверка | Результат |
|---|---|
| Полный SHA-256 по `SHA256SUMS.txt` | **58 748 / 58 748**, mismatches **0**, unreadable **0** |
| Независимая выборочная перепроверка | **204 / 204** файла, 0 mismatches |
| Количество строк `SHA256SUMS.txt` | 58 748 |
| SQLite `PRAGMA integrity_check` | **24 / 24 = ok**, failures **0** |
| Активные SQLite | копировались через SQLite Backup API, не обычным copy |
| Нулевые SQLite | `data/jarvis_state.sqlite3` (0 байт) скопирован как файл |
| Читаемость | все файлы хэшированы; EXE — заголовок `MZ`; `.reg` — валидный `Windows Registry Editor`; JSON/README читаются |
| Обязательные каталоги | 13/13 присутствуют |
| Ключевые файлы | `backend/main.py`, `config/.env`, `commands.yaml`, `jarvis_ui.py`, `chat.html`, `JarvisAssistant.exe`, `.git/HEAD`, QSettings `.reg` — все на месте |
| Целостность manifest | `MANIFEST.json` sha256 `5ae92d40791f4d891002491269f47859c9def50a9b34da94e8a38f68eb060424`; `SHA256SUMS.txt` sha256 `979cb34316a23fdfaff40af23c4f38b470417541e6253a4715edc43fb658d590` |

Примечание: после копирования БД в `databases/` оставались служебные `-shm`/`-wal` (36 файлов, WAL нулевые). Они удалены как транзитные; основные БД самодостаточны и проверены `integrity_check`. `-wal` с ненулевым размером не удалялся (таких не было).

Побочный эффект read-only-открытия SQLite: в исходных каталогах появились транзитные `-shm`/`-wal` (8 файлов, mtime 00:12:10). Они удалены; **mtime самих БД не изменились** (`backend/data/jarvis_state.sqlite3` — 2026-11-20 03:32:06, `data/filesystem_index.db` — 2026-11-20 04:09:26), повторный `integrity_check (immutable=1)` — `ok` для всех. Служебные файлы работающего frozen-приложения в `dist/.../data` не трогались.

### 2.3. Исключения

| Путь | Размер | Файлов | Причина |
|---|---:|---:|---|
| `external/` | 18 722 280 492 B | 40 602 | сторонний GPT-SoVITS/тулчейн, восстанавливается отдельно; не входит в runtime Voice |
| `build/` | 647 828 004 B | 69 | промежуточные артефакты PyInstaller |
| `backups/` (старые) | 4 505 764 326 B | 7 | уже являются резервными копиями, не дублируются рекурсивно |
| `backend/jarvis_env/` | 4 649 029 014 B | 49 492 | virtualenv, воспроизводится из requirements |
| `backend/voice_engine/venv/` | 621 615 873 B | 18 075 | virtualenv, воспроизводится из requirements |

**Не включено в копию и это важно для восстановления:**

- медиатека `E:\Музыка` (внешний каталог, на который ссылается knowledge index);
- модели Ollama вне проекта (`%USERPROFILE%\.ollama`) — скачиваются заново;
- облачные голосовые профили Fish Audio — восстанавливаются ключом/ID из `HKCU\Environment`;
- `external/GPT-SoVITS` — исключён по причине выше.

Следовательно, это **резервная копия проекта и его runtime-состояния**, а не образ всей машины.

### 2.4. Секреты

Копия **локальная и не предназначена для передачи третьим лицам**. В ней есть:

- `config/qsettings_HKCU_Software_Jarvis.reg` — настройки QSettings, включая `weather_api_key`;
- `config/user_environment_HKCU.reg` — `FISH_AUDIO_API_KEY`, `FISH_AUDIO_REFERENCE_ID`, dean-профиль и др.;
- `source/backend/config/.env` — `HEL_DEEPSEEK_API_KEY`, `HEL_FREELLMAPI_API_KEY`;
- `source/backend/dev.env` — `GOOGLE_CLIENT_ID`, `OPENWEATHER_API_KEY`.

Значения ключей в отчёт и логи не выводились; фиксировались только наличие и длина.

---

## 3. Исходное состояние

### 3.1. Git

- HEAD: `c0e24e865a97b599c34ca1330469b96be737fca8`; сообщение: `chore(data): remove runtime rotation state from version control`.
- `git status --short --branch`: `## master...origin/master`, 23 modified + 39 untracked, 0 staged.
- Изменённые файлы: `backend/agents/{executor_agent,file_agent,game_coach_agent,performance_agent,planner_agent,policy_manager}.py`, `backend/{computer_control,main}.py`, `backend/services/{chat_store,config_service,filesystem_service,runtime_service,voice_runtime}.py`, `backend/tests/test_chat_store.py`, `frontend/assets/CHAT/chat.html`, `frontend/assets/jarvis.ico`, `frontend/{jarvis_hud,jarvis_ui,launch_jarvis,tech_a_animation,toggle_switch}.py`, `frontend/tests/test_ui_shell_contract.py`, `packaging/build_windows.ps1`.
- Untracked: 8 новых backend-сервисов (`app_control_service`, `file_operation_service`, `path_security`, `sysadmin_service`, `telegram_service`, `text_input_service`, `uia_service`, `window_control_service`), 7 backend-тестов, 12 frontend-тестов, `frontend/api_errors.py`, `frontend/instance_activation.py`, `frontend/tray_manager.py`, иконки/ассеты.
- `backups/` и `backend/config/.env` — в `.gitignore`; резервная копия не изменила `git status`.

### 3.2. Окружение

| Параметр | Значение |
|---|---|
| Проектный интерпретатор | `backend\jarvis_env\Scripts\python.exe` — Python 3.11.9 |
| `python` в PATH | Python 3.14.2 |
| Frozen-артефакты | `cp314` расширения (`*mypyc.cp314-win_amd64.pyd`), т.е. сборка шла не проектным 3.11 |
| Живой backend | `JarvisBackend.exe`, PID 30440, `127.0.0.1:8000`, `/health` 200 |
| Живой UI | `JarvisAssistant.exe`, PID 24352, окно `Jarvis Assist`, запущен из `dist\JarvisAssistant` |
| Установленная копия | в `%LOCALAPPDATA%\Programs\Jarvis Assistant` отсутствует |
| Ollama | 127.0.0.1:11434 доступен; модели: `qwen3:8b`, `qwen3` GGUF, `qwen2.5-coder`, `ornith-1.5:9b`, DeepSeek-R1-distill |
| FreeLLMAPI | 127.0.0.1:31415 доступен; `/v1/models` с сохранённым ключом → 200 |

---

## 4. Текущая архитектура

### 4.1. Runtime-топология

```mermaid
flowchart LR
  L["launch_jarvis.py"] -->|"start / reuse"| B["JarvisBackend.exe / backend.main:FastAPI :8000"]
  L -->|"same interpreter"| U["JarvisAssistant.exe / JarvisUI"]
  U -->|"HTTP + QWebChannel"| W["chat.html (QWebEngine)"]
  W -->|"HTTP"| B
  U -->|"HTTP"| B
  B --> S["services / agents"]
  S --> DB[("SQLite")]
  S --> LLM["Ollama / OpenAI / FreeLLMAPI"]
  S --> V["VoiceRuntime -> STT/VAD/TTS(Fish)"]
  U -.->|"direct import"| ACC["backend.account"]
  U -.->|"direct YAML"| Y["commands.yaml"]
  U -.->|"QSettings"| R[("HKCU\\Software\\Jarvis")]
```

Нормальный путь: `UI → local HTTP → services/agents → storage/provider/voice`. Фактически есть три обхода: `UI → backend.account` (in-process), `UI → commands.yaml` (in-process), `UI → внешние погодные API` (напрямую).

### 4.2. Состав кода

| Зона | Файлов | Строк (ключевое) |
|---|---:|---|
| `frontend/` | 14 `.py` + `chat.html` | `jarvis_ui.py` 10 602; `jarvis_hud.py` 1 012; `chat.html` 3 002; `chat_composer.py` 931; `voice_mode_overlay.py` 755; `account_ui.py` 412; `profile_dialog.py` 273 |
| `backend/` | 184 first-party модуля (backend/frontend/core) | `main.py` 1 509; `voice_runtime.py` 1 368; `computer_control.py` 743; `knowledge_search_service.py` 618; `chat_store.py` 584; `llm_service.py` 546; `provider_adapters.py` 510 |
| `core/` | 2 модуля | legacy/simple API (`core/api.py`, `core/jarvis_api.py`) |
| `data/` | 4,2 ГБ | voice_responses, offline_knowledge, knowledge3, SQLite |
| `packaging/` | 5 файлов | `build_windows.ps1`, `.iss`, runtime hook |

---

## 5. Карта страниц, окон и функций

### 5.1. Главное окно

`JarvisUI` (`frontend/jarvis_ui.py:3166-10578`) — одно окно 1280×850 с левым sidebar и `QStackedWidget`.

Sidebar (`6450-6455`):

| Пункт | Индекс страницы | Что открывает |
|---|---:|---|
| АССИСТЕНТ | 0 | HUD 710×710, START, статус, TECH-A кнопки |
| НОВЫЙ ЧАТ | 1 | `chat_frame`: `QWebEngineView` + `ChatComposer` + `VoiceModeOverlay` |
| ВОЗМОЖНОСТИ | 3 | устройства/камеры/`CapabilityCard` |
| НАСТРОЙКИ | 2 | хаб из 13 секций |

Страницы `self.pages` (`6899`, `6907`, `8123`, `8124`, `8131`): `0 assistant`, `1 chat`, `2 settings`, `3 devices`, `4 commands`.

Дефекты навигации:

- страница `commands_page` (`8128-8131`) содержит только `QLabel("НАСТРОЙКИ")` и **никогда не выбирается** (`setCurrentIndex` вызывается только с 0,1,2,3);
- `history_page` (`6910-6947`) построена, но **не добавлена** в `self.pages`; история доступна только как секция настроек «ИСТОРИЯ ЧАТОВ» (`7974`);
- `activate_assistant` (`3666`) больше нигде не вызывается — мёртвый дубль переключения ассистента.

### 5.2. Окна и диалоги

| Компонент | Класс/файл | Роль |
|---|---|---|
| IRON расширенный редактор | `WidgetSettingsDialog` (`jarvis_ui.py:1970-2405`) | слои, метрики, анимации, время, метки, **CPU dots**, погода, панели |
| AI-провайдеры (диалог) | `AIProviderDialog` (`1749-1967`) | профили провайдеров, ключи, модели |
| Настройки чата | `JarvisChatSettingsDialog` (`1211-1264`) | префы чата |
| Профиль чата | `JarvisChatProfileDialog` (`1267-1291`) | имя/аватар в чате |
| Стекло/прозрачность | `GlassPreferencesDialog` (`1664-1710`) | glass tint/opacity |
| Погода | `WeatherSettingsDialog` (`1713-1746`), `WeatherLayoutEditorDialog` (`1536-1661`) | API/город и визуальный редактор |
| Видео | `NativeVideoDialog` (`922-943`) | просмотр вложения |
| GAME Coach | `GameCoachWindow` (`3087-3163`) | отдельное окно игрового коуча |
| Плавающий статус | `FloatingVoiceStatusWidget` (`946-1019`) | `Qt.Tool`-оверлей состояния |
| Плавающая погода | `FloatingWeatherWidget` (`1058-1208`) | откреплённая карточка |
| Профиль | `UserProfileDialog` (`profile_dialog.py`) | локальный профиль |
| Account Center | `AccountCenterDialog` (`account_ui.py:322`) | аккаунт/синхронизация |
| Voice overlay | `VoiceModeOverlay` (`voice_mode_overlay.py:191`) | дочерний оверлей, не top-level |
| Системные уведомления | `show_chat_notice` (`5634-5649`) | `QMessageBox` для ошибок сессий |
| Трей | `TrayManager` (`tray_manager.py:15`) | иконка, меню, single-instance |

### 5.3. Настройки

13 секций (`6982-6996`):

`ОБЩИЕ`, `УЧЁТНАЯ ЗАПИСЬ`, `УВЕДОМЛЕНИЯ`, `IRON`, `ПОГОДА`, `AI`, `ГОЛОС AI`, `КОМАНДЫ`, `ПЕРСОНАЛИЗАЦИЯ`, `ПРИВАТНОСТЬ`, `ДАННЫЕ`, `ЧАТ`, `ИСТОРИЯ ЧАТОВ`.

QSettings (`QSettings("Jarvis","Jarvis Assist")`, `3179`) — 38 литеральных ключей:

- внешний вид: `accent_color`, `font_color`, `font_family`, `glass_enabled`, `glass_tint`, `transparent_background`, `window_opacity`;
- профиль: `profile_avatar_path`, `profile_display_name`, `profile_email`, `profile_username`, `preferred_address`;
- чат: `chat_compact_mode`, `chat_history_page_size`, `chat_incoming_acrylic`, `chat_media_autoplay`, `chat_outgoing_acrylic`, `chat_picker_usage`, `chat_reactions`, `chat_show_avatars`, `chat_show_timestamps`, `chat_system_prompt`, `custom_instructions`;
- GAME: `game_chat_id`, `game_name`, `game_session_games`, `game_window_geometry`, `game_window_maximized`, `game_window_rect`;
- устройства: `audio_input_device`, `video_input_device`, `data_path`;
- голос: `voice_model_id`;
- старт: `startup_diagnostic_enabled`, `startup_widget_mode`;
- погода: `weather_api_key`, `weather_city`;
- HUD/IRON: один JSON-blob `widget_settings` (слои, метрики, панели, motion, datetime, weather, `scale_labels`, `cpu_dots`, `panel_positions`, `panel_positions_by_mode`).

Часть полей секций сохраняется динамически (не литералами), поэтому 38 — нижняя граница, а не полный перечень.

### 5.4. Backend API (93 маршрута)

| Домен | Кол-во | Ключевые маршруты |
|---|---:|---|
| Chat | 10 | `POST /chat`, `POST /chat/cancel/{turn_id}`, `/chat/sessions*`, `/chat/history`, `/chat/messages/{id}/{pin,reaction}`, `/api/messages*`, `/api/media/{id}` |
| Voice | 10 | `/voice/start|stop|status`, `/voice/microphone`, `/voice/model(s)`, `/voice/session/start|stop`, `/voice/library`, `/voice/knowledge` |
| Settings/LLM | 5 | `/settings/llm`, `/settings/llm/test`, `/settings/llm/models`, `/hardware/settings` |
| Devices | 2 | `/devices/capabilities`, `/devices/camera/snapshot` |
| Backups | 2 | `/backups/status`, `/backups/run` |
| Runtime | 3 | `/runtime/events`, `/runtime/providers`, `/runtime/context` |
| App server | 2 | `/app-server/rpc`, `/app-server/ws` |
| Health | 1 | `/health` |
| Knowledge/music/DAW/guitars/literature/psychology/voice mentor/programming/mixing/mastering | ~54 | `/knowledge/*`, `/mentor/*` |
| Commands/coding | 7 | `/commands/*`, `/coding/*` |

Статически только **31 литерал** маршрута встречается в `jarvis_ui.py`/`chat.html`; остальные ~62 (knowledge/mentor/DAW/mixing/mastering) не имеют desktop-потребителя в текущем коде.

### 5.5. Компонентная матрица (17 компонентов)

| # | Компонент | UI | Logic | Service | API | Data | State | Deps | Tests | Isolation |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Chat | `chat.html:561-2999`; `ChatComposer:270`; `JarvisChatBridge:1294` | `send_command:10038`, `_chat_request_finished:10179`, `_apply_runtime_delta:10120`; Planner/Executor | `ChatStore:41`, Planner | `/chat*`, `/api/messages*`, `/runtime/events` | `jarvis_state.sqlite3`, `uploads/chat-media` | `current_chat_id`, JS `currentChatId`, DOM snapshots, QSettings | composer, bridge, ChatStore, bus/LLM | backend 3, frontend 3 | частично |
| 2 | Voice Mode | `VoiceModeOverlay:191`, `VoiceStatusClient:806`, `FloatingVoiceStatusWidget:946` | `_toggle_voice_runtime:3804`, `_apply_voice_status:4236`; `VoiceRuntime:27` | `VoiceRuntime`, `VoiceSessionManager:14` | `/voice/*` | ChatStore, WAV, RAM | `jarvis_state`, `_voice_toggle_pending`, `_active` | STT/VAD/TTS, ChatStore, knowledge | backend 7, frontend 2 | частично |
| 3 | IRON widget | секция `7349-7392` + `WidgetSettingsDialog:1970` | closures, `open_widget_settings:3477` | нет | нет | QSettings `widget_settings` | `self.widget_settings` | JarvisHUD, panel buttons | `test_hud_label_calibration`, `test_ui_shell_contract` | сильно связан / общий файл |
| 4 | Виджеты из IRON | статус, погода, панели, видео (`946-1208`, `1536-1746`) | `open_detached_weather:9115`, `apply_status_widget_settings:3440` | нет | внешняя погода | QSettings + внешние API | `widget_settings`, `detached_weather` | owner-JarvisUI, HUD, сеть | калибровка HUD | сильно связан |
| 5 | Assistant | sidebar toggles, START, label (`6591-6897`) | `_assistant_toggle:3734`, `_set_assistant_ui:3697` | своего нет | `/voice/*` | QSettings визуал | `jarvis_state` | voice, overlay, status | `test_assistant_toggle_contract` | общий файл |
| 6 | Settings | 13 секций `6950-8125`; `AIProviderDialog` | closures пишут QSettings (`7105`), `config_service` | частично `config_service` | `/settings/llm*`, `/hardware/settings` | QSettings + `backend/config/.env` + `os.environ` | `ui_settings`, `visual_settings`, `hardware_settings` | provider adapters, backup, YAML | 6 frontend | сильно связан |
| 7 | Capabilities/Functions | devices page `7977-8124`; `CapabilityCard:2573` | `refresh_capabilities:8030`, `activate_capability` | `DeviceCapabilityService:54` | `/devices/*` | runtime snapshot + `commands.yaml` | closures | devices, settings nav | профильных нет | частично |
| 8 | Profile | `UserProfileDialog`, sidebar `6544-6571`, `AccountCenterDialog` | `_refresh_user_profile_card:8957` | нет своего | нет | QSettings `profile_*`, `account_state.sqlite3` | QSettings + `_account_coordinator` | `backend.account` (direct import) | account tests | сильно связан |
| 9 | Profile settings | секция `7347` | generic `save_section:7105` | нет | нет | QSettings | QSettings | profile, account | нет | общий файл |
| 10 | History | `history_page` `6910-6947`, `ChatItemWidget:2652`, секция `7974` | `load_history_sessions:6131`, `open_history_chat:6194` | `ChatStore` | `/chat/sessions`, `/chat/history` | SQLite | `history_list`, generation | ChatStore, chat page | `test_chat_store`, `test_chat_session_integrity` | частично |
| 11 | Agents | только статический диалог `4676` | `MessageBus`, 15 агентов (`main.py:160-196`) | `backend/agents/*` | `/chat`, `/app-server` | RAM-очереди, runtime events | process globals | `core.agent_base`, LLM | `test_agent_lifecycle` и др. | backend изолирован, UI-заглушка |
| 12 | System Tray | `TrayManager:15` | там же | нет | нет | нет | Qt + `QLocalServer` | QSystemTrayIcon, JarvisUI | `test_tray` | хорошо изолирован |
| 13 | HUD | `JarvisHUD:39`, 1 012 строк, 37 методов | paint + `update_stats:220`, `read_max_temperature:269` | нет | нет | RAM-сэмплы psutil/GPUtil | поля+таймеры | psutil/GPUtil, JarvisUI | `test_hud_label_calibration` | сильно связан |
| 14 | GAME | `GameCoachWindow:3087`; builder `8351` | `_game_library:8230`, `_ensure_game_session:8765`, `_send_game_message:8901` | `GameCoachAgent` | `/chat`, `/chat/sessions` | SQLite mode + QSettings `game_*` | `_game_mode_active`, geometry | OS registry, ChatStore, агент | `test_game_mode`, `test_game_mode_ui` | частично |
| 15 | SYSADMIN | только текст чата | `SysadminService:58`, ветка `/chat:1084-1126` | `SysadminService` | `/chat` | RAM pending, ОС | pending per-chat, TTL 120 с | action_executor, app/filesystem | `test_sysadmin` | сервис изолирован, UI нет |
| 16 | FILE | вложения + текст чата | `FileOperationService:39`, `FileSystemService`, `PathSecurity`, `FileAgent` | да | `/chat`, `/api/media/*` | ФС, uploads, SQLite | pending dict, TTL 120 с | filesystem/path_security | `test_file_system` | сервис изолирован |
| 17 | BACKUP | секция «ДАННЫЕ» `7908-7961` | `BackupAgent:22`, `backup_data` | да | `/backups/*` | `backend/backups` | RAM `_last_backup` | utils.tooling, config | профильных нет | частично |

---

## 6. Фактические зависимости

### 6.1. Граф импортов

AST-скан 184 first-party модулей (`backend/`, `frontend/`, `core/`, без tests/venv/account_server):

- **220 рёбер импорта**;
- **0 статических циклов** (нет SCC размером >1);
- 2 pre-existing `SyntaxError` в генераторах Knowledge 3.0 (`backend/knowledge3/generate_audio_cards.py:76`, `generate_programming_audio.py:34`) — не связаны с runtime и не влияют на импорт приложения.

Центры связности:

| Fan-out (импортирует) | Кол-во | Fan-in (импортируют его) | Кол-во |
|---|---:|---|---:|
| `backend.main` | 51 | `backend.core.agent_base` | 16 |
| `backend.services.voice_runtime` | 15 | `backend.config` | 15 |
| `frontend.jarvis_ui` | 12 | `backend.services.bible_paths` | 13 |
| `backend.account.application.account_coordinator` | 8 | `backend.voice_engine.voice_models` | 11 |
| `backend.computer_control` | 6 | `backend.services.llm_service` | 7 |

`backend.main` — композиционный корень, а не библиотека; его fan-out 51 ожидаем. `backend.voice_engine.voice_models` с fan-in 11 — фактически общий реестр для генераторов аудио и runtime TTS.

### 6.2. Реальные цепочки (только существующие)

```mermaid
flowchart LR
  JS["chat.html"] -->|"POST /chat"| API["FastAPI main.py"]
  UI["JarvisUI"] -->|"chat-send worker"| API
  API --> CS["ChatStore"] --> DB[("jarvis_state.sqlite3")]
  API --> BUS["MessageBus"] --> PL["Planner"] --> EX["Executor/agents"] --> LLM["Provider adapter"]
  API --> RR["RuntimeRegistry (RAM, 256 events)"]
  RR -->|"GET /runtime/events"| DW["RuntimeDeltaWorker"] -->|"runJavaScript"| JS
  JS -->|"poll /api/messages"| API
  UI -->|"/voice/*"| VR["VoiceRuntime"] --> VSM["VoiceSessionManager"]
  VR --> STT["Silero VAD + Vosk / faster-whisper"] --> TTS["Fish Audio / XTTS fallback"] --> PLAY["sounddevice playback"]
  VR --> CS
  UI -->|"/settings/llm*"| CFG["config_service"] --> ENV[("backend/config/.env")]
  UI -->|"/backups/*"| BA["BackupAgent"] --> BK[("backend/backups")]
  UI -->|"/devices/*"| DC["DeviceCapabilityService"]
  UI -.->|"direct import"| ACC["backend.account"] --> ACCDB[("account_state.sqlite3")]
  UI -.->|"direct YAML"| YAML["commands.yaml"]
  UI -.->|"direct HTTP"| WX["OpenWeather / Open-Meteo / ip-api"]
```

Цепей **нет**: IRON и плавающие виджеты (только QSettings), Profile (QSettings + in-process import), Agents UI (хардкод-список), HUD-телеметрия (внутри QWidget), погода (UI → внешний API), команды (UI читает YAML напрямую, хотя есть `/commands/catalog`).

### 6.3. Нарушения границ

1. `frontend/jarvis_ui.py:54-57` добавляет `backend/` в `sys.path`; `77-79` импортирует `account.application.account_coordinator`, `account.infrastructure.persistent_store`, `services.storage_registry` напрямую. Это второй in-process экземпляр backend-кода и обход HTTP-контракта.
2. `jarvis_ui.py:9040-9051` читает `backend/dev.env`/`.env` для профиля; `7872-7898` читает `commands.yaml`; `resolve_commands_path` (`34-53`) дублирует логику пути, которая уже есть в `backend/computer_control.py:28-29`.
3. `jarvis_ui.py` напрямую ходит в OpenWeather/Open-Meteo/ip-api (`436-566`, `9200-9245`), т.е. бизнес-логика погоды живёт в UI.
4. `jarvis_ui.py:3649-3663` (`open_custom_target`) и `4843-4911` (`handle_tech_action`) выполняют ОС-действия (`subprocess.Popen(..., shell=True)`, `shell:`, `ms-settings:`) в обход `SysadminService`/`WindowsActionExecutor`, у которых есть confirmation-граница.
5. Account split-brain: UI открывает `StoragePaths.from_backend_root(BACKEND_DIR).account_state` (`3196-3197`) → `JarvisAssistant/backend/data/account_system/account_state.sqlite3`; backend использует `_internal/data/account_system/account_state.sqlite3`. Это **два разных файла** для одной доменной сущности.

### 6.4. Дублирование состояния

| Состояние | Где живёт | Риск |
|---|---|---|
| Текущий чат | SQLite `chat_sessions`; Python `current_chat_id` (`3294`); JS `currentChatId` (`chat.html:566`); QSettings/localStorage (реакции, picker usage) | рассинхрон при удалении/архивации, «воскрешение» чата |
| Voice | `_phase` (20+ русских строк); `_mode` (`ACTIVE/SLEEP/WAKING`); `VoiceSession.state` (`starting/listening/stopping/sleeping/stopped`); `jarvis_state` (bool UI) | четыре оси без единого enum; ошибка оставляет `enabled=false`, но сессию активной |
| Runtime events | `RuntimeRegistry` в RAM (256 событий); UI-поллинг 80 мс; альтернативный `/api/messages` поллинг 2 000/300 мс | потеря событий при рестарте; два транспорта на один ход |
| Настройки | QSettings (38 ключей + blob); `backend/config/.env`; `HKCU\Environment` (Fish); `os.environ` | три хранилища, разные приоритеты; source/frozen расходятся |
| HUD/IRON | `widget_settings` JSON; `JarvisHUD` поля; `data/cpu_calibration.json` (частично мёртв) | один blob без версии/валидации; конфликтующие редакторы |

### 6.5. Циклы

**Статических циклических импортов нет.** Потенциальные/фактические runtime-циклы:

1. `VoiceRuntime` ↔ `ChatStore`/`VoiceSessionManager`: voice пишет чат, сессия ссылается на `chat_id`, а UI одновременно управляет сессией через HTTP.
2. `RuntimeDeltaWorker` ↔ `/runtime/events` ↔ агенты: UI опрашивает процессную память, агенты публикуют события; при рестарте события теряются.
3. `computer_control` ↔ сервисы: модуль импортирует `APP_CONTROL`, `TELEGRAM`, `WINDOW_CONTROL`, `FileSystemService`; `sysadmin` импортирует `computer_control`; voice лениво импортирует `computer_control`. Статического кольца нет, но **импорт `computer_control` имеет побочный эффект** — чтение YAML, из-за чего падает весь диалог.
4. QSettings-blob `widget_settings` ↔ IRON/HUD/weather/status: владельца нет, каждый редактор пишет целиком.
5. UI ↔ `backend.account`: прямой импорт, при котором UI и backend могут писать разные account-БД.

---

## 7. Монолитные участки и технический долг

| # | Участок | Метрика | Проблема |
|---|---|---:|---|
| 1 | `JarvisUI` (`jarvis_ui.py:3166-10578`) | 7 413 строк, 220 методов, 183 атрибута | UI + HTTP + состояние + ОС-действия + тема + навигация в одном классе; 45 методов смешивают UI и сеть/JS |
| 2 | `build_ui` (`6370-8146`) | 1 777 строк | создаёт 5 страниц, 13 секций, HUD, composer, bridge, tray-зависимости; 131 `addWidget`, 78 `self.*` |
| 3 | `apply_styles` (`9287-10034`) | 748 строк | весь QSS/тема в одном методе |
| 4 | `NetworkOperationWorker` (`369-702`) | 334 строки, 34 операции | `if/elif`-роутер HTTP без typed client |
| 5 | `chat.html` | 2 440 строк JS, 122 функции, 0 модулей | рендер/реакции/эмодзи/скролл/поллинг в одном scope; нет JS-тестов |
| 6 | `voice_runtime.py` | 1 368 строк, 1 класс, ~60 методов | аудио, VAD/STT, команды, диалог, TTS, state, persistence в одном классе |
| 7 | `backend/main.py` | 1 509 строк, 93 маршрута | composition root + все маршруты + lifecycle + chat-оркестрация |
| 8 | `computer_control.py` | 743 строки, побочный импорт | YAML читается при импорте; один отсутствующий файл ломает voice |
| 9 | `settings` | 13 секций, 38+ ключей, 2 хранилища | нет `SettingsStore`, нет схемы/версии/валидации |
| 10 | HUD | 1 012 строк, телеметрия внутри QWidget | представление и сбор psutil/GPUtil не разделены |
| 11 | GAME | `_build_game_page` 190 строк, `_game_library` 120 | сканирование Steam/Epic/registry и сессия — в UI |
| 12 | мёртвые поверхности | `commands_page`, `activate_assistant`, `history_page`, 62 маршрута | код существует, но недостижим/не используется |

---

## 8. Deep dive A — Voice Runtime

### 8.1. Фактическая цепочка одной реплики

| Этап | Файл / метод | Вход | Выход | Поток | Ошибка | Состояние |
|---|---|---|---|---|---|---|
| Capture | `voice_runtime._run_vad_vosk` (499-593) | `sounddevice.RawInputStream` 16 kHz, 512 | блоки в `audio_queue` (max 32) | `jarvis-voice` | `_last_error`, phase «ошибка» | `_phase=слушаю` |
| VAD | `_run_vad_vosk` + `voice_engine.vad.SileroVAD` | 512 samples | `is_speech` | voice | fallback на Vosk-only | phase «слышу/распознаю» |
| STT | `transcribe` (537-545) | накопленные блоки | `text.lower()` | voice | исключение → `_run` кроме | — |
| Transcript routing | `_handle_transcript` (934-1080) | text | команда/диалог | voice | **широкий try/except** `confirmation` | `_last_error` |
| Command | `_handle_dictation`, `_handle_telegram_contact`, `_handle_close_application`, `_handle_windows_tool`, `_handle_open_application`, `computer_control.run_command` | command | WAV/TTS feedback | voice | `command: ...` | `_last_response` |
| Wake | `_is_wake_phrase` (722), `_wake_from_sleep` (741), `_extract_command` (677) | text | `""` / command / None | voice | — | `_mode`, `_follow_up_until` |
| Conversation queue | `_handle_transcript:1064-1075` | command | `_conversation_queue` (max 1) | voice | `queue.Full` → superseded | phase «уточняю» |
| Conversation | `_conversation_loop` (1082), `_respond_conversationally` (1178) | text | response | `jarvis-conversation` | `conversation request/work` | `_last_error` |
| Knowledge | `KnowledgeSearchService.answer/context_bundle` | text+history | local answer | conversation | исключение → conversation | `_phase` |
| LLM | `LocalLLMService.chat_stream` + `asyncio.run` (1309) | messages | text | conversation | провайдерская ошибка | `_tts_available=False` |
| TTS | `TTSQueue` (`tts_queue.py:10`) → `_speak_tts` (1130) → `voice_engine.tts.speak` → Fish `/v1/tts` or XTTS | text | PCM | `jarvis-tts-queue` | `_on_tts_error` → `TTS: ...` | `_speaking` |
| Playback | `voice_engine.tts._play_audio` / `voice_player.play_voice` | PCM/WAV | sound | TTS/voice | OSError | `_speaking.clear()`, phase «слушаю» |
| Follow-up | `_handle_transcript:982`, `1227-1228`, `1351` | — | окно 30–45 с | voice | — | `_follow_up_until` |

### 8.2. Состояния

Сейчас три независимые оси:

- `_phase`: `запускается`, `слушаю`, `слушаю (Silero VAD + Vosk)`, `слушаю (Silero VAD)`, `слышу (Silero VAD)`, `распознаю (Vosk/faster-whisper)`, `уточняю информацию`, `проверяю команду`, `выполняю команду`, `говорю WAV`, `говорю подтверждение`, `говорю Knowledge 3.0…`, `говорю AI по предложениям`, `ошибка`, `ошибка ответа`, `ошибка озвучки`, `микрофон выключен`, `выключен`, `диктую`, `ожидаю пробуждения`, `пробуждаюсь`;
- `_mode`: `ACTIVE`, `SLEEP`, `WAKING`;
- `VoiceSession.state`: `starting`, `listening`, `stopping`, `sleeping`, `stopped` (`voice_session_manager.py:29-51`).

Переходы не централизованы: `_phase` меняется в 20+ местах, `_mode` — в wake/sleep, session state — в HTTP-маршрутах. После исключения в `_run` (`493-497`) ставится `_last_error`, `_phase=ошибка`, `finally: _enabled=False`, но `VoiceSession` остаётся `listening`, а UI видит `voice_state=unavailable`. Это подтверждает требование о безопасном восстановлении: текущая реализация его не обеспечивает.

### 8.3. Подтверждённый дефект: `commands.yaml` в frozen-сборке

**Симптом пользователя:** «Jarvis» → «Да, сэр» → вопрос → «ошибка Voice Runtime».

**Причина (подтверждено живым `/voice/status`):**

```
last_error = "confirmation: [Errno 2] No such file or directory:
 'C:\\projects\\Jarvis\\dist\\JarvisAssistant\\backend_runtime\\_internal\\voice_engine\\commands.yaml'"
enabled=false, conversation_worker=false, phase=ошибка, voice_state=unavailable
```

Механика:

1. `backend/computer_control.py:28-29`:
   `BASE_DIR = os.path.dirname(__file__)`, `COMMANDS_FILE = BASE_DIR/voice_engine/commands.yaml`.
2. `computer_control.py:36-37` открывает файл **при импорте модуля**, не в функции.
3. В frozen backend `computer_control` лежит в `_internal`, значит ищет `_internal/voice_engine/commands.yaml`.
4. `packaging/build_windows.ps1` добавляет `commands.yaml` только в GUI-сборку (`:25`, dest `backend/voice_engine`) и **не добавляет** в backend-сборку (`:9-15`). Фактически файл есть в `_internal/backend/voice_engine/commands.yaml`, а `_internal/voice_engine/commands.yaml` отсутствует.
5. `voice_runtime._handle_transcript:983-995` импортирует `computer_control` внутри `try`; любое исключение ловится как `confirmation: ...`, ставится `_last_error`, `_phase=ошибка`, и функция делает `return` — **диалог не доходит до Knowledge/LLM**.
6. Путь wake-only (`command == ""`) возвращается раньше (`975-982`), поэтому «Да, сэр» работает; следующий вопрос неизбежно попадает в сломанный блок.

Это не «ошибка модели» и не «ошибка Fish Audio». Это ошибка упаковки/резолвинга пути, замаскированная широким `except`. Тот же класс ошибки может возникнуть при любом другом отсутствующем ресурсе `computer_control`.

### 8.4. TTS / Fish Audio

- Выбранный профиль: `fish_jarvis` (`voice_models.MODEL_SPECS`, default).
- Ключи: `FISH_AUDIO_API_KEY`, `FISH_AUDIO_REFERENCE_ID` в `HKCU\Environment` (не в репозитории); dean-профиль — отдельные `FISH_AUDIO_DEAN_*`.
- Запрос: `https://api.fish.audio/v1/tts`, timeout connect 8 с / read 20 с (`JARVIS_FISH_TTS_TIMEOUT`, clamp 5–90).
- Воспроизведение: `soundfile.read` → `_play_audio`; на время `_speaking` callback микрофона отбрасывает вход, чтобы не слушать себя.
- Очередь `TTSQueue` сериализует речь, `put_latest` выбрасывает устаревшие фразы.
- Живой статус: `tts_available=true`, `voice_model.available=true`, но `ready=false` / `inference_verified=false` — Fish ещё не проверялся в этом процессе. Аудиогенерация и слышимость **не проверялись** (нет живого микрофона/аудиовыхода в этом этапе).

### 8.5. Обработка ошибок и наблюдаемость

- Нет структурированных turn/session-логов: `_last_turn_metrics` содержит только тайминги (`route`, `knowledge_ms`, `model_ms`), без `turn_id`, `session_id`, stage, traceback.
- Ошибки этапов частично маскируются: `confirmation: ...` вместо «не удалось загрузить команды»; `conversation request: <Type>` без причины; UI показывает обобщённое «Голосовой runtime: ошибка» (`jarvis_ui.py:4266-4277`).
- `_run` при любом исключении выключает runtime, но не сбрасывает сессию и не выполняет безопасное восстановление.
- `stop()` закрывает TTS-очередь и join-ит потоки с timeout 3 с; при зависшем PortAudio возможен «висящий» поток.

---

## 9. Deep dive B — Ollama и Qwen

- Провайдер по умолчанию: `ollama` (`backend/config.py:194`, `.env`).
- Модель по умолчанию: `qwen3:8b` (`config.py:33`), переопределяется `HEL_OLLAMA_MODEL`.
- OllamaAdapter (`provider_adapters.py:141-253`):
  - `/api/chat`, `stream: false` для обычного `chat`, `stream: true` для `stream_chat`;
  - `think=false` по умолчанию (Qwen3 «thinking» выключен);
  - `keep_alive` 15m или `-1`;
  - `num_predict` clamp 16–512 (голос: 48/96);
  - timeout 45 с, retries по умолчанию 2, в voice — 0.
- Warmup: `backend/main.py:218-227` один bounded-запрос `warmup_ollama()` с `keep_alive=-1`; при недоступности backend продолжает работу.
- Фактически загружено в Ollama сейчас: `ornith-1.5:9b` (не `qwen3:8b`). Это наблюдение, не доказательство причины задержек; `qwen3:8b` присутствует в `/api/tags`.
- Логи содержат исторический `ReadTimeout` 45 с к `127.0.0.1:11434` и `LLM provider failed` — это состояние провайдера на момент прошлого запуска, не текущий вывод.
- **Стриминг:** `message.delta` публикует только `backend/agents/social_agent.py:54-66`; planner/executor и обычный `/chat` дельт не публикуют. UI-«стриминг» для обычного чата фактически ждёт `item.completed`/HTTP-ответ, поэтому «медленный текст» — это не токенный стриминг, а финальная вставка + анимация/поллинг. Точные TTFT/токены не измерялись: `/chat` не возвращает `last_turn_metrics`, а runtime events не содержат времени первого токена.

---

## 10. Deep dive C — FreeLLMAPI

### 10.1. Два конфигурационных файла

| Файл | Ключ | BASE_URL | MODEL | PROVIDER / ENABLED |
|---|---|---|---|---|
| `backend/config/.env` (source) | **есть, 59 символов** | `http://127.0.0.1:31415/v1` | `gemini-3.7-flash` | `ollama` / `ollama` |
| `dist/.../backend_runtime/_internal/config/.env` (frozen) | **отсутствует** | пусто | `AUTO` | `ollama` / `ollama` |
| `backend/config/env.pre-freellmapi-20261119.bak` | есть, 59 | пусто | `AUTO` | `ollama` / `ollama` |

Живой `/settings/llm` возвращает `runtime_env_path = C:\...\dist\JarvisAssistant\backend_runtime\_internal\config\.env`; профиль `freellmapi`: `base=""`, `model="AUTO"`, ключ пуст, `missing=[HEL_FREELLMAPI_API_KEY, HEL_FREELLMAPI_BASE_URL]`. То есть **ключ физически не потерян**, но frozen-процесс его не видит.

### 10.2. Подтверждённые причины

1. **Расщепление пути конфигурации.** `backend/config.py:205-216` строит `CONFIG_HOME` от `__file__`; в frozen это `_internal/config`, в source — `backend/config`. Сборка `build_windows.ps1` использует `--clean`, поэтому `dist/JarvisAssistant` пересоздаётся и `_internal/config/.env` исчезает; `--add-data` для конфига нет. Пользователь настраивает source-копию, EXE читает другую.
2. **Пустой BASE_URL затирает сохранённый.** `config_service.py:297-301` (`persisted_value`) возвращает пустую строку, если ключ присутствует в payload; UI всегда отправляет `freellmapi_base_url` (`jarvis_ui.py:1904`/`7475-7478`), а дефолт для FreeLLMAPI — `""` (`7421`, `1882`). В отличие от ключей (`_secret_value:135-146`), защиты «пустое не затирает непустое» для URL нет. Результат: сохранение Ollama может обнулить `HEL_FREELLMAPI_BASE_URL`.
3. **Список enabled схлопывается.** `config_service.py:303-317` после валидации делает `enabled_providers = [provider]` — любой сохранённый провайдер выключает остальные. UI при сохранении всегда шлёт `enabled_providers: [provider]`.
4. **UI может молча активировать Ollama.** `AIProviderDialog` инициализируется `ollama` (`jarvis_ui.py:1770-1771`), `open_ai_settings` не передаёт `initial_provider` (`3630`); при неудачной загрузке профилей «СОХРАНИТЬ» сохранит Ollama.
5. **Startup не сбрасывает конфиг:** `main.py:212-231` только логирует, прогревает Ollama и стартует агентов; `update_runtime_config` вызывается из `save_llm_settings` и `/hardware/settings`, не из startup.

### 10.3. Живая проверка

- FreeLLMAPI-сервер на 31415 доступен; `/v1/models` **с сохранённым ключом** вернул 200 и каталог (`auto`, `fusion`, `claude-*` и др.); без авторизации — 401.
- `/runtime/providers?probe=false` помечает `freellmapi` как `not_configured` из-за отсутствия ключа/URL в frozen-конфиге.
- Смена провайдера в рамках этапа не выполнялась.

---

## 11. Deep dive D — production packaging

### 11.1. Пайплайн

`packaging/build_windows.ps1`:

1. `python -m PyInstaller` (bare `python` → 3.14.2).
2. `--onedir --name JarvisBackend` + `--paths backend`, `--hidden-import vosk`, `--collect-all vosk`, data: `model_small`, `sound`; **без `commands.yaml`**.
3. `--onedir --windowed --contents-directory . --name JarvisAssistant` + `--paths frontend/backend`, data: assets, fonts, `sound`, `commands.yaml` → `backend/voice_engine`.
4. Копирует `dist/JarvisBackend/*` в `dist/JarvisAssistant/backend_runtime`.
5. Удаляет конфликтующие ICU DLL.
6. Запускает Inno Setup, если `iscc` найден.

### 11.2. Артефакты

| Артефакт | Размер | Дата |
|---|---:|---|
| `dist/JarvisBackend` | 1 118,0 MB | сборка |
| `dist/JarvisAssistant` | 3 396,7 MB | EXE 2026-11-20 23:04 |
| `dist/Jarvis-Assistant-Setup.exe` | 456,6 MB | 2026-11-14 |
| `build/` | 617,8 MB | промежуточное |

Установщик старше текущего EXE; версия в `.iss` — `0.1.0`, `DefaultDirName={autopf}\Jarvis Assistant`, `PrivilegesRequired=lowest` (per-user).

### 11.3. Матрица путей

| Данные | Source-запуск | Frozen-запуск | Замечание |
|---|---|---|---|
| Runtime config | `backend/config/.env` | `backend_runtime/_internal/config/.env` | **разные файлы**, миграции нет |
| Chat state | `backend/data/jarvis_state.sqlite3` | `_internal/data/jarvis_state.sqlite3` | OK, но путь зависит от `__file__` |
| Request history | `backend/data/jarvis.sqlite3` | `_internal/data/jarvis.sqlite3` | OK |
| Account state | `backend/data/account_system/account_state.sqlite3` | UI: `JarvisAssistant/backend/data/account_system/...`; backend: `_internal/data/account_system/...` | **split-brain** |
| Filesystem index | `data/filesystem_index.db` | `backend_runtime/data/filesystem_index.db` | разный корень |
| Commands | `backend/voice_engine/commands.yaml` | `_internal/backend/voice_engine/commands.yaml` | `computer_control` ищет `_internal/voice_engine/commands.yaml` → **ошибка** |
| Voice model | `backend/voice_engine/model_small` | `_internal/voice_engine/model_small` | работает |
| Sound | `backend/voice_engine/sound` | `_internal/voice_engine/sound` | работает |
| chat.html | `frontend/assets/CHAT/chat.html` | `JarvisAssistant/frontend/assets/CHAT/chat.html` (через `_MEIPASS`) | работает |
| Backups | `backend/backups` | `_internal/backups` | зависит от `__file__` |

### 11.4. Подтверждённые дефекты упаковки

1. **`commands.yaml` отсутствует там, где его ищет `computer_control`** (раздел 8.3). Это уже привело к отказу диалога в живом EXE.
2. **Расщепление runtime-конфига** (раздел 10): FreeLLMAPI настроен в source, но не в frozen.
3. **Split-brain account SQLite:** UI и backend пишут разные `account_state.sqlite3`.
4. **Дрейф интерпретатора:** артефакты `cp314`, проект — 3.11.9; зависимости и поведение расширений могут отличаться.
5. **`--clean` стирает пользовательские данные внутри `dist`:** конфиг, логи и `_internal/data` пересоздаются; переноса нет.
6. **Дублирование backend-копий:** `JarvisAssistant/backend` (только data + voice_engine) и `JarvisAssistant/backend_runtime` (полный backend); разные модули читают разные корни.
7. **Installer не соответствует EXE:** setup от 14.11, EXE от 20.11; версия `0.1.0`.
8. **Нет frozen-специфичных тестов:** `compileall`/unit-тесты проверяют source, но не раскладку `_internal`.

---

## 12. Что это значит для модульности

Компоненты делятся на четыре уровня:

| Уровень | Компоненты |
|---|---|
| **Хорошо изолированы** | System Tray (`tray_manager.py`), SYSADMIN-сервис, FILE-сервис, Agents-backend, Account-домен, launcher |
| **Частично изолированы** | Chat, Voice Mode, History, Capabilities, GAME, BACKUP |
| **Сильно связаны** | Settings, Profile, HUD, IRON, погода/статус-виджеты |
| **Фактически в общем файле** | IRON inline, Assistant page, Profile settings, навигация, тема, ОС-действия |

Ключевой вывод: **наличие отдельного класса не равно модульности**. `JarvisHUD`, `ChatComposer`, `VoiceModeOverlay`, `TrayManager` — отдельные файлы; но `IRON`, `Assistant`, `Settings`, `Profile` живут внутри `JarvisUI` как closures и методы. `VoiceRuntime` — отдельный класс, но объединяет 6 ответственностей. `ChatStore` — настоящий сервис с БД; `Settings` — не сервис, а набор UI-closures + `.env`.

---

## 13. Предлагаемая целевая структура (рекомендация, не внедрено)

```text
frontend/
  launch_jarvis.py                  # остаётся точкой входа
  app/
    main_window.py                  # окно, геометрия, tray attach
    navigation.py                   # sidebar -> pages
    theme.py                        # apply_styles, шрифты, QSS
    dialogs.py                      # фабрика диалогов
  pages/
    assistant/page.py
    chat/page.py
    settings/hub.py
    settings/sections/{general,account,notifications,iron,weather,ai,voice,commands,personalization,privacy,data,chat,history}.py
    capabilities/page.py
    history/page.py
  features/
    chat/{controller,bridge,streaming,web/chat.html,web/js/{render,polling,state,reactions}.js}
    voice/{controller,overlay,status_client,dictation}.py
    iron/{dialog,model}.py
    hud/{widget,telemetry,panel_buttons}.py
    weather/{widget,editor}.py
    profile/{dialog,account_center}.py
    game/{coach_window,library,controller}.py
  platform/{tray,activation,autostart,os_actions}.py
  services/{api_client,network_operations,settings_store}.py
  tests/...

backend/
  main.py                           # только composition root/lifecycle
  api/routers/{chat,voice,settings,devices,backups,runtime,commands,knowledge,mentor,coding,app_server}.py
  services/                         # существующие сервисы без механического слияния
  voice/{capture,stt_pipeline,command_router,conversation,tts_bridge,session}.py
  storage/paths.py                  # единый CONFIG_HOME/DATA_HOME + frozen-резолвинг
  agents/                           # без изменений
core/contracts/                     # только контракты, не legacy API
packaging/
  build_windows.ps1                 # pin interpreter, явные spec
  jarvis_backend.spec
  jarvis_assistant.spec
  Jarvis-Assistant.iss
```

Принципы:

- **Фасад сохраняется:** `window.loadMessages/updateMessage/...`, HTTP-маршруты, payload'ы, ключи QSettings, имена БД не меняются.
- **Один `SettingsStore`** с версией схемы и валидацией `widget_settings`; UI не читает `.env`/YAML напрямую.
- **Один `ApiClient`** (typed methods) вместо 34 `if/elif`; view не вызывает `requests`.
- **`HudTelemetry`** — отдельный QObject с сигналом; HUD только paint.
- **`OsActionService`** — ОС-действия через backend/guarded service, не `shell=True` из UI.
- **`CONFIG_HOME = %LOCALAPPDATA%\Jarvis Assistant\config`** для frozen и `backend/config` для source; однократная неразрушающая миграция.
- **VoiceRuntime** остаётся фасадом, внутренние этапы выносятся в `backend/voice/*` с сохранением поведения и API.

---

## 14. Поэтапный план миграции (strangler, без big-bang)

| Этап | Объём | Файлы | Критерий выхода | Риск/откат |
|---|---|---|---|---|
| 0 | Baseline + контрактные тесты | тесты, отчёт | все текущие тесты зелёные; зафиксированы API/QSettings/DB-контракты | нет изменений поведения |
| 1 | Низкорисковые сервисы | `tray` (уже), `api_errors`, `SettingsStore`, `HudTelemetry`, `IronModel` | IRON/HUD читают модель, а не dict; tray без изменений | QSettings-ключи сохранить; откат — вернуть старые чтения |
| 2 | Chat controller/streaming | `features/chat/*`, `chat.html` → ES-модули | thinking/assistant один контейнер; нет transient window; `window.*` фасад | визуальный контракт; скриншот-тесты |
| 3 | Voice façade | `VoiceController`, `VoiceRuntime` split behind facade | несколько последовательных реплик; stage-логи с turn_id | не менять Sleep/Wake/TTS; откат по фасаду |
| 4 | Settings pages | `pages/settings/*` | 13 секций без изменения ключей/порядка | навигация/тесты shell |
| 5 | Game/Profile/History/Capabilities | `features/game`, `profile`, `pages/history` | mode=GAME, account, история работают | SQLite/схемы не трогать |
| 6 | Backend routers | `main.py` → `api/routers/*` | 93 маршрута и OpenAPI совпадают | route-тесты; откат — вернуть include |
| 7 | Packaging/config | `storage/paths.py`, build specs, `.iss` | frozen-конфиг переживает rebuild; `commands.yaml` находится; account один | миграция копированием, не перемещением |

Правила каждого этапа: один компонент за раз; контрактные тесты до/после; никаких изменений БД без отдельного согласования; живой smoke после этапов 2, 3, 7.

---

## 15. Тесты и проверки

### 15.1. Существующая база

- backend: 39 файлов, 4 107 строк; frontend: 19 файлов (18 тестовых + `__init__`), 3 443 строки; всего ~435 тестовых методов, 1 427 assert (AST).
- Профильные: `test_voice_runtime_isolated`, `test_voice_sleep_wake`, `test_voice_control`, `test_tts_routing`, `test_provider_*`, `test_ui_shell_contract`, `test_chat_*`, `test_game_mode_ui`, `test_tray`.
- В этом этапе запускались только provider-тесты (в рамках независимого аудита): backend `test_provider_*` — 39 OK; frontend `test_provider_activation_contract` — 5 OK, `test_provider_ui_regressions` — 11 OK. Полный suite не запускался, чтобы не создавать побочных артефактов; это ограничение, а не «всё зелёное».

### 15.2. Чего не хватает

- нет JS-тестов для `chat.html`;
- нет теста на «thinking и assistant в одном контейнере»;
- нет теста на отсутствие transient window;
- нет теста на frozen-раскладку `commands.yaml`/config;
- нет теста, что пустой `freellmapi_base_url` не затирает сохранённый;
- нет теста на несколько последовательных голосовых реплик;
- нет теста на voice recording (в текущем коде её нет).

---

## 16. Риски

| Риск | Вероятность | Влияние | Митигация |
|---|---|---|---|
| Потеря/перезапись конфига при миграции пути | средняя | высокая | копировать, не перемещать; backup; проверить ключ/URL после рестарта |
| Split-brain account SQLite | высокая (уже есть) | средняя | один владелец account-БД; UI только через API |
| `commands.yaml` снова потеряется при сборке | высокая | высокая | `--add-data` + robust resolver + frozen smoke |
| Регресс QSettings-ключей/порядка настроек | средняя | средняя | контрактные тесты, версия схемы |
| Регресс chat.html `window.*` | средняя | высокая | сохранить фасад, скриншот/контрактные тесты |
| Voice: конкуренция mic/TTS, зависание состояния | средняя | высокая | единая state machine, timeout, recovery, логи turn_id |
| Build на 3.14 вместо 3.11 | высокая | средняя | pin interpreter в build script |
| Секреты в backup | высокая | высокая | не передавать каталог третьим лицам; отдельный encrypted archive при необходимости |
| Потеря событий runtime при рестарте | высокая | низкая | не делать события источником истины; persisted chat + polling |

---

## 17. Ограничения метода и что не проверено

- **Живой микрофон/STT/TTS не проверялись.** `/voice/status` — да; фактическая речь, слышимость Fish, пауза/перебивание — нет.
- **GUI-скриншоты и клики не выполнялись.** CUA/песочница в этом окружении падала на ACL; окна подтверждены только перечислением Win32-окон и QSettings. «Постороннее окно» при отправке не идентифицировано до конкретного класса окна; в отчёте приведены два кандидата (`chat_composer` inline emote `QWebEngineView` и tooltip), а не утверждение.
- **EXE не пересобирался.** Все выводы о frozen-поведении — из текущего `dist` и живого `/voice/status`/`/settings/llm`.
- **TTFT/токенная скорость не измерены.** Нет метрик в `/chat`; runtime events не содержат первого токена. Утверждение «медленно из-за фронтенда» не делается.
- **Полный test suite не запускался.** Запущены только provider-тесты.
- **`E:\Музыка` и Ollama-модели не входят в backup**; это ограничение восстановления, а не ошибка копии.
- **Статический граф импортов** не видит динамические `getattr`/signals/`runJavaScript`; вывод «0 циклов» относится к импортам, не к runtime-зависимостям.
- **Два pre-existing `SyntaxError`** в `backend/knowledge3/*.py` не исправлялись и не влияют на импорт main.

---

## 18. Приложение: ключевые точки

| Тема | Файл:строка |
|---|---|
| Frozen config path | `backend/config.py:205-216`, `backend/config.py:8` |
| `commands.yaml` import | `backend/computer_control.py:28-37` |
| Voice confirmation catch | `backend/services/voice_runtime.py:983-995` |
| Voice loop/error | `backend/services/voice_runtime.py:421-497` |
| Voice TTS | `backend/services/voice_runtime.py:1130-1150`; `backend/voice_engine/tts.py:61-93` |
| Voice API | `backend/main.py:507-569` |
| Provider save | `backend/services/config_service.py:292-407` |
| Ollama adapter | `backend/services/provider_adapters.py:141-253` |
| Chat route | `backend/main.py:1029-1332` |
| Chat DOM/thinking | `frontend/assets/CHAT/chat.html:1305-1475`, `2290-2337` |
| Chat send | `frontend/jarvis_ui.py:10038-10241` |
| Runtime delta | `frontend/jarvis_ui.py:289-366` |
| IRON inline | `frontend/jarvis_ui.py:7349-7392` |
| CPU dots dialog | `frontend/jarvis_ui.py:2147-2274` |
| HUD draw | `frontend/jarvis_hud.py:562-614` |
| Direct backend imports | `frontend/jarvis_ui.py:54-79`, `3196` |
| Build | `packaging/build_windows.ps1:9-31`; `packaging/Jarvis-Assistant.iss:16-21` |

---

**Итог этапа 0:** архитектура работоспособна, но имеет три системных источника нестабильности — **монолитный UI-слой**, **расщеплённые пути/состояния в frozen-сборке** и **отсутствие контрактных границ у Voice/Settings**. Ни один рефакторинг не выполнялся. Ожидается отдельное согласование целевой структуры и этапов 1–7.
