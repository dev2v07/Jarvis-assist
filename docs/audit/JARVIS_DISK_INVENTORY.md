# JARVIS — Disk Inventory

Дата: 2026-11-22  
Режим: **read-only инвентаризация**; ничего не удалялось, не перемещалось,
не переименовывалось.  
Метод: PowerShell/Python обход выбранных корней, SHA-256 (chunked), сверка
манифестов, read-only SQLite. Полный отчёт по бэкапам:
[`JARVIS_BACKUP_INVENTORY.md`](JARVIS_BACKUP_INVENTORY.md); установщики:
[`JARVIS_INSTALLER_INVENTORY.md`](JARVIS_INSTALLER_INVENTORY.md); рекомендации:
[`JARVIS_CLEANUP_RECOMMENDATIONS.md`](JARVIS_CLEANUP_RECOMMENDATIONS.md).

## 1. Диски и свободное место

| Диск | Занято | Свободно |
|---|---:|---:|
| C:\ (система, проект, установки) | 855.7 GB | **75.1 GB** |
| D:\ | 857.0 GB | 96.9 GB |
| E:\ | 930.8 GB | 0.7 GB |
| F:\ | 142.1 GB | 323.6 GB |
| G:\ | 845.2 GB | 86.3 GB |
| H:\ | 0 | 0 |

Jarvis-артефакты найдены на **C:\**; на D/E/F/G в просмотренных каталогах
(Downloads/Загрузки/Дистрибутив/YandexDisk/игры/музыка, глубина до 4) архивов,
установщиков или backup-каталогов Jarvis не обнаружено. Исключение — медиа и
документы Jarvis в Downloads (не бэкапы).

## 2. Проект `C:\projects\Jarvis` — крупнейшие каталоги

| Каталог | Размер | Файлов | Что это |
|---|---:|---:|---|
| `backups/` | **30.41 GB** | 88 447 | все локальные бэкапы, restore-копии, тестовые env |
| `external/` | 17.84 GB | 62 995 | внешние toolchain/модели, не бэкап |
| `backend/` | 8.47 GB | 164 760 | venv, voice engine, данные, **backend/backups 0.99 GB** |
| `dist/` | 5.84 GB | 31 318 | текущий unpacked build + installer |
| `dist_final/` | 4.18 GB | 32 725 | старый build 21.11 13:13 |
| `data/` | 4.12 GB | 11 597 | Bible/archive (knowledge), backups |
| `dist_install_final/` | 2.43 GB | 18 190 | тестовая install-копия 21.11 11:45 |
| `jarvis_voice/` | 1.24 GB | 17 | голосовые ассеты/модели |
| `build/` | 0.70 GB | 69 | PyInstaller intermediate |
| `build_final/` | 0.31 GB | 33 | PyInstaller intermediate |
| `.git/` | 0.16 GB | 6 116 | история |
| `frontend/` | 0.05 GB | 977 | UI source |
| `docs/` | 0.03 GB | 212 | документация |

Суммарно проект (без внешних дисков) — около **76 GB**; крупнейшая часть —
бэкапы (30.4 GB), external (17.8 GB), venv/backend (8.5 GB), build-артефакты
(13.5 GB), две установки (5.0 GB).

## 3. Бэкапы Jarvis (сводка)

| Путь | Размер | Файлов | Тип |
|---|---:|---:|---|
| `backups/JARVIS_PRE_ARCH_20261121_001108` | 11 809 MiB | 58 788 (manifest 58 748) | полный pre-arch backup |
| `backups/JARVIS_ARCH_02_FULL_20261121_150728` | 5 962.2 MiB | 13 899 (manifest 13 866) | verified full checkpoint |
| `backups/jarvis-current-20261119-180724` | 4 297.0 MiB | 6 | старый tar.gz snapshot |
| `backups/JARVIS_AR_DEV_01_3_USER_20261121_224225` | 988.6 MiB | 326 (manifest 320) | user-data backup |
| `backups/_tools` | 7 919.2 MiB | 15 425 | restore-копии, test env, логи |
| `backups/_tools/restore_JARVIS_ARCH_02_FULL_...` | 5 962.2 MiB | 13 897 | restore full checkpoint |
| `backups/_tools/restore_AR_DEV_01_3_USER_...` | 988.6 MiB | 326 | restore user backup |
| `backend/backups` | 988.5 MiB | 317 | старые/новые app backups, staging |
| `backups/prebuild-user-data-*` (9 шт.) | 0 MiB | 0 | пустые placeholder-каталоги |
| `data/backups` | 0.2 MiB | 2 | DB snapshots 20.11 |

Подробности, целостность и уникальные данные — в
[`JARVIS_BACKUP_INVENTORY.md`](JARVIS_BACKUP_INVENTORY.md).

## 4. Установки и сборки

| Путь | Размер | Файлов | Версия/дата |
|---|---:|---:|---|
| `%LOCALAPPDATA%\Programs\Jarvis Assistant` (текущая) | 2 510.3 MiB | 18 208 | installed exe 22.11 00:19, SHA `adf97b2e...` |
| `%LOCALAPPDATA%\Programs\Jarvis` (старая) | 2 494.7 MiB | 18 207 | exe 21.11 23:36, SHA `d1c9e75e...` |
| `dist/JarvisAssistant` | 3 397.1 MiB | 16 813 | unpacked UI 20.11 23:04 |
| `dist/JarvisBackend` | 1 787.5 MiB | 14 504 | backend 21.11 02:01 |
| `dist_final` | 4 283.5 MiB | 32 725 | build 21.11 13:13 |
| `dist_install_final` | 2 488.1 MiB | 18 190 | test install 21.11 11:45 |
| `build` | 719.0 MiB | 69 | intermediate |
| `build_final` | 317.6 MiB | 33 | intermediate |

Текущий `dist/Jarvis-Assistant-Setup.exe` — 839 335 591 B,
SHA-256 `971bf102...`; installed exe **не совпадает** ни с `dist`, ни с
`dist_final`, ни с `dist_install_final`. Подробно:
[`JARVIS_INSTALLER_INVENTORY.md`](JARVIS_INSTALLER_INVENTORY.md).

## 5. Крупнейшие файлы

| Размер | SHA-256 (начало) | Путь |
|---:|---|---|
| 4 294.0 MiB | `af0b7473...` | `backups/jarvis-current-.../Jarvis-current-...tar.gz` |
| 800.5 MiB | `971bf102...` | `dist/Jarvis-Assistant-Setup.exe` (текущий) |
| 800.5 MiB | `3d9b3bca...` | full backup artifact installer |
| 800.5 MiB | `3d9b3bca...` | `_tools/Jarvis-Assistant-Setup-pre-regression.exe` |
| 800.5 MiB | `3d9b3bca...` | `_tools/restore_full/artifacts/...Setup.exe` |
| 456.6 MiB | `1b0d3a3c...` | pre-arch `runtime/dist/Jarvis-Assistant-Setup.exe` |
| 252.7 MiB | `c9f58b44...` | `torch_cpu.dll` ×7 в dist/backups |
| 227.0 MiB | `5f68539e...` | `torch_cpu.dll` ×5 в dist_final/install |
| 207.1 MiB | `a4c0cfea...` | `sudachidict_core/system.dic` ×5 |

## 6. Дубликаты по SHA-256

Просканировано **180 888** файлов (48.72 GB) в `backups/`, `backend/backups/`,
`dist*`, `build*`, установленных приложениях. Хэшированы все файлы с
совпадающим размером + все `.exe/.zip/.sqlite3/.db/.dpapi/.reg/.tar.gz`.

| Метрика | Значение |
|---|---:|
| Хэшировано файлов | 180 888 |
| Уникальных SHA-256 | 37 708 |
| Групп дубликатов | 26 292 |
| Лишних файлов (копий) | 143 180 |
| Суммарный «waste» | **32.86 GB** |
| Крупнейшая группа | `torch_cpu.dll` ×7, 1.48 GB waste |
| Installer-дубликаты | `3d9b3bca...` ×3, 1.56 GB waste |

Важно: 32.86 GB — это **не всё можно удалить**. Значительная часть — внутренние
копии PyInstaller-деревьев (`torch`, `PySide6`, `playwright`, `scikit`) и
одинаковые WAV/модели внутри бэкапов. Удаление таких файлов может сломать
backup/build. Реально освобождаемые целые копии перечислены ниже.

### 6.1 Крупнейшие группы дубликатов

| Waste | Копий | Файл/тип |
|---:|---:|---|
| 1.56 GB | 3 | старый installer `3d9b3bca...` (839 335 051 B) |
| 1.48 GB | 7 | `torch_cpu.dll` (264 942 080 B) |
| 0.89 GB | 5 | `torch_cpu.dll` (237 988 864 B) |
| 0.81 GB | 5 | `sudachidict_core/system.dic` (217 203 456 B) |
| 0.75 GB | 10 | `playwright/driver/node.exe` |
| 0.75 GB | 5 | `PySide6/Qt6WebEngineCore.dll` |
| 0.62 GB | 21 | greeting WAV 33 352 870 B |
| 0.58 GB | 11 | Vosk `model_small/ru_v3.pt` 61 896 251 B |
| 0.46 GB ×3 | 4 каждый | старые `backend/backups/*.zip` |
| 0.40 GB | 5 | `llvmlite.dll` |

### 6.2 Явно избыточные целые копии

| Копия | Размер | Статус |
|---|---:|---|
| `_tools/restore_JARVIS_ARCH_02_FULL_...` | 5 962.2 MiB | restore-копия полного бэкапа |
| `_tools/restore_AR_DEV_01_3_USER_...` | 988.6 MiB | restore-копия user backup |
| `_tools/Jarvis-Assistant-Setup-pre-regression.exe` | 800.5 MiB | дубль старого installer |
| `full_backup/artifacts/Jarvis-Assistant-Setup.exe` | 800.5 MiB | дубль старого installer |
| `backend/backups/*.zip` (3 старых) | 157.7 MiB ×3 | zip-копии рядом с dir |
| `dist_final/` | 4 283.5 MiB | старый build |
| `dist_install_final/` | 2 488.1 MiB | тестовая install-копия |
| `build/` + `build_final/` | 1 036.6 MiB | intermediate |
| `%LOCALAPPDATA%\Programs\Jarvis` | 2 494.7 MiB | вторая installed-копия |
| `jarvis-current-...tar.gz` | 4 294.0 MiB | старый snapshot 19.11 |

## 7. Потенциально освобождаемое место

Оценка **без выполнения удаления**:

| Сценарий | Что освобождается | Итог |
|---|---|---:|
| A. Только точные дубли-копии | restore_full + restore_user + 2 старых installer + backend zip-дубли | **≈ 8.8 GiB** |
| B. A + старые build-артефакты | `dist_final`, `dist_install_final`, `build`, `build_final` | **≈ 16.4 GiB** |
| C. B + старый snapshot/install | `jarvis-current` (после diff), вторая install (через uninstall) | **≈ 23.1 GiB** |
| D. C + unpacked `dist` (после rebuild) | `dist/JarvisAssistant` + `dist/JarvisBackend`, оставить installer | **≈ 28.1 GiB** |

Свободно на C: **75.1 GB**; cleanup не является срочным, но 30.4 GB бэкапов и
13.5 GB build-артефактов — основной резерв.

**Ничего не удалено.** Перед любым удалением — см.
[`JARVIS_CLEANUP_RECOMMENDATIONS.md`](JARVIS_CLEANUP_RECOMMENDATIONS.md).

## 7.1 Phase 2 update (2026-11-22)

- Создан PASS-backup `backups/JARVIS_FULL_RECOVERY_20261122_024943`:
  7.50 GB content / 7.51 GB on disk, 20 055 files.
- Phase 2 удалил две неудачные попытки `..._024544` и `..._024834`
  (13.98 GB) и четыре restore-каталога (22.38 GB).
- Свободно на C: **70.91 GB** (было 34.59 GB после Phase 1; +36.32 GB).
- PASS-backup, B1–B6, установки и исходники сохранены.
- Sidecars и дубликаты внутри B1–B6 не удалялись (см.
  `JARVIS_CLEANUP_EXECUTION_REPORT.md`).

## 8. Ограничения инвентаризации

- Полный рекурсивный обход всех 4 дисков не выполнялся; сканировались
  `C:\projects`, профиль пользователя, `Program Files`, `C:\temp`, `C:\work`,
  `C:\AI`, а также верхние каталоги D/E/F/G и их Downloads/Загрузки.
- 8 349 из 189 237 файлов не хэшировались: у них уникальный размер и
  расширение вне списка ALWAYS; точных дубликатов у таких файлов быть не может.
  Ошибок доступа при обходе не зафиксировано.
- `jarvis-current-...tar.gz` не распаковывался; его уникальность относительно
  полного бэкапа 21.11 не доказана.
- Внутренние дубликаты PyInstaller-деревьев не являются безопасными
  кандидатами на удаление без пересборки.
