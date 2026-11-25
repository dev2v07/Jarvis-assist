# JARVIS — Disk Inventory (2026-11-24)

**Область: только `C:\projects\Jarvis\`** (уточнение владельца 24.11). Данные о других папках и дисках из отчёта исключены
и не используются в рекомендациях. Ничего не удалялось и не перемещалось.

Метод: рекурсивный обход только для чтения, SHA-256 для всех файлов с совпадающим размером (кроме `.git`).

## 1. Свободное место

| Диск | Объём | Свободно (24.11) |
|---|---|---|
| C: (где лежит Jarvis) | 930.88 GiB | 102.54 GiB |

## 2. Структура `C:\projects\Jarvis` — 56.80 GiB, 349 242 файла

| Папка | Размер | Комментарий |
|---|---|---|
| `external\` | 17.84 GiB | GPT-SoVITS-russian 14.42 + gpt_sovits_win_env 3.52 — инструменты обучения голоса |
| `backups\` | 11.19 GiB | полная копия 22.11 (7.00) + архив 19.11 (4.20) |
| `backend\` | 8.48 GiB | jarvis_env 5.33, voice_engine 1.30 (в т.ч. venv 0.94), device_env 1.17, backups 0.97 |
| `dist\` | 5.84 GiB | старые сборки + установщик 0.78 |
| `dist_final\` | 4.18 GiB | промежуточная сборка 21.11 |
| `data\` | 4.12 GiB | `Bible` (Knowledge Library, 2.1 GiB), archive, индексы |
| `dist_install_final\` | 2.43 GiB | образ установки 21.11 |
| `jarvis_voice\` | 1.24 GiB | чекпоинт голосовой модели |
| `build\` | 0.70 GiB | промежуточные файлы PyInstaller |
| `.git` 0.16, `models` 0.11, `Jarvis Sound Pack…` 0.06, `tools` 0.05, `frontend` 0.05, `docs` 0.03, прочее | ~0.5 GiB | |

## 3. Крупнейшие файлы проекта

| Размер | Файл |
|---|---|
| 4.19 GiB | `backups\jarvis-current-20261119-180724\Jarvis-current-20261119-180724.tar.gz` |
| 951.7 MiB ×2 | `jarvis_voice\run-March-12-2026_01+16AM-0000000\checkpoint_1.pth` и его копия в полной резервной копии |
| 800.5 MiB ×2 | `dist\Jarvis-Assistant-Setup.exe` и его копия в полной резервной копии |
| 561.6 MiB | `external\GPT-SoVITS-russian\GPT_SoVITS\text\G2PWModel_1.1.zip` |
| 252.7 MiB ×4 / 227.0 MiB ×5 | `torch_cpu.dll` в venv и сборках |
| 207.1 MiB ×5 | `sudachidict_core\resources\system.dic` в сборках |
| 157.7 MiB ×3 | `backend\backups\2026-11-1x_*.zip` |

## 4. Итоги по категориям

| Категория | Объём |
|---|---|
| Резервные копии Jarvis | **12.16 GiB** (вкл. `backend\backups` 0.97) |
| Установщики | 1.56 GiB (2 файла, 1 уникальный) |
| Сборки (`dist`, `dist_final`, `dist_install_final`, `build`) | 13.16 GiB (вкл. установщик в `dist`) |
| Полные дубликаты (SHA-256) | 22.35 GiB лишних копий в 31 923 группах |

## 5. Дубликаты внутри проекта

### Категория A — полные дубликаты (одинаковые SHA-256 и размер)
| Лишних копий | Где | Комментарий |
|---|---|---|
| 6.72 GiB | `backend\jarvis_env` ↔ `dist`, `dist_final`, `dist_install_final` | Библиотеки (torch, PySide6…), упакованные в сборки |
| ≈ 7.4 GiB | `data`, `jarvis_voice`, `backend\voice_engine`, `frontend` ↔ полная копия 22.11 | Это нормальная резервная копия, не мусор |
| 0.96 GiB | `backend\voice_engine` ↔ `dist` | Голосовые ассеты в сборке |
| 0.78 GiB | установщик ×2 | `dist` и полная копия |
| 0.73 + 0.60 + 0.56 GiB | `jarvis_env` ↔ `external\gpt_sovits_win_env` ↔ `device_env` | Одинаковые пакеты в разных venv (каждый venv используется) |
| 0.41 GiB | внутри `backend\backups` | Три идентичных снимка 14–15.11 |
| остальное | мелкие группы | |

### Категория B — вероятные дубликаты (одно имя, разное содержимое)
`dnnl.lib` в `jarvis_env` и `gpt_sovits_win_env` (617/623 MiB), `torch_cpu.dll` разных версий (227 и 253 MiB), разные `JarvisAssistant.exe`/`JarvisBackend.exe` в `dist`, `dist_final`, `dist_install_final`, `build`.

### Категория C — старые версии
`dist*`, `build`, архив `jarvis-current-20261119-180724` (полностью перекрыт текущим проектом, git и полной копией).

### Категория D — временные данные
Пустые/служебные каталоги в корне: `.docx_qa_phase4_20261115`, `.tmp_docx_render_ui_20261116`, `.tmp_project_map_render*`, `_docx_render_overlay`, `*.pth` в корне, файл `1`; `backend\logs`, `logs` — меньше 0.01 GiB.

### Категория E — уникальные резервные копии
Полная копия 22.11, снимок 15.11 и `phase4_baseline` в `backend\backups` (см. `JARVIS_BACKUP_INVENTORY.md`).
