# JARVIS — Installer & Build Inventory

Дата: 2026-11-22  
Режим: **read-only**; установка/удаление/пересборка не выполнялись.  
Все хэши — SHA-256. Связанные документы:
[`JARVIS_DISK_INVENTORY.md`](JARVIS_DISK_INVENTORY.md),
[`JARVIS_BACKUP_INVENTORY.md`](JARVIS_BACKUP_INVENTORY.md),
[`JARVIS_CLEANUP_RECOMMENDATIONS.md`](JARVIS_CLEANUP_RECOMMENDATIONS.md).

## 1. Уникальные установщики

| # | Файл | Размер (B) | ProductVersion | Дата | SHA-256 |
|---|---|---:|---|---|---|
| I1 | `dist/Jarvis-Assistant-Setup.exe` (текущий) | **839 335 591** | 0.2.0 | 22.11 00:30:37 | `971bf1027c93a54145bb39ae5fd34bdb83950f263993539e42e73c1e754b2eb5` |
| I2 | `backups/JARVIS_ARCH_02_FULL_.../artifacts/Jarvis-Assistant-Setup.exe` | **839 335 051** | 0.2.0 | 21.11 13:23:42 | `3d9b3bca94eef96b874409f7ce3b7b4d0cc60277a5b09e9ae46742d60722718a` |
| I3 | `backups/JARVIS_PRE_ARCH_.../runtime/dist/Jarvis-Assistant-Setup.exe` | **478 727 770** | 0.1.0 | 14.11 03:15:30 | `1b0d3a3ce54194129ca2ec62b924aaa7d998a10e528d6ac82ba0f9a292e3d42c` |

## 2. Копии установщиков (дубликаты)

| SHA-256 | Копий | Пути | Waste |
|---|---:|---|---:|
| `3d9b3bca...` | **3** | (1) full backup `artifacts/`; (2) `_tools/Jarvis-Assistant-Setup-pre-regression.exe`; (3) `_tools/restore_JARVIS_ARCH_02_FULL.../artifacts/` | **1.56 GB** (2 лишние копии) |
| `971bf102...` | 1 | `dist/Jarvis-Assistant-Setup.exe` | — |
| `1b0d3a3c...` | 1 | pre-arch `runtime/dist/` | — |

Все три версии — разные файлы; I1 и I2 имеют одинаковый ProductVersion 0.2.0,
но разные байты (839 335 591 vs 839 335 051), т.е. это **разные сборки**.
I3 — 0.1.0.

## 3. Установленные приложения

| # | Каталог | Размер | Файлов | UI exe SHA-256 | Backend exe SHA-256 | Статус |
|---|---|---:|---:|---|---|---|
| S1 | `%LOCALAPPDATA%\Programs\Jarvis Assistant` | 2 510.3 MiB | 18 208 | `adf97b2ebf2f7148c006cc3650ea9a9f381a4a2487857db1969a3e62d519da9d` (6 127 631 B) | `fa74b4a84410c3691c36ec40ccd64281074549a5d2c988c6f57305c22f58e0d4` (92 768 041 B) | **текущая**, зарегистрирована в HKCU Uninstall как 0.2.0 |
| S2 | `%LOCALAPPDATA%\Programs\Jarvis` | 2 494.7 MiB | 18 207 | `d1c9e75e5880fff91f5ea8f958e81b12fca5dd0d79b2310feca5018c755e0482` (6 127 191 B) | `1cfef0174c6ef793cd96a70de7c01abac7e2e76c750a52e459612db02181928b` (92 768 041 B) | вторая install-копия; **не зарегистрирована** в HKCU/HKLM Uninstall |

Обе установки имеют `unins000.exe`/`unins000.dat`, но только S1 видна в
Uninstall. S2 — вероятно, тестовая/ручная копия, не удалять вручную.

В installed `backend/` и `frontend/` — **asset payload**, не исходники:
`backend` 57.1 MiB (voice WAV, commands.yaml), `frontend` 48.4 MiB
(icons/assets). `.env`, SQLite, `.db` в установленном каталоге **не найдены**.

## 4. Build outputs (unpacked)

| Каталог | Размер | UI exe | UI SHA-256 | Backend exe | Backend SHA-256 |
|---|---:|---|---|---|---|
| `dist/JarvisAssistant` | 3 397.1 MiB | 57 585 743 B (20.11 23:04) | `9d669789...` | — | — |
| `dist/JarvisBackend` | 1 787.5 MiB | — | — | 92 755 673 B | `9afc7ac3...` |
| `dist_final` | 4 283.5 MiB | 6 126 474 B | `e6501ae9...` | 92 768 017 B | `a7556aaa...` |
| `dist_install_final` | 2 488.1 MiB | 6 126 474 B | `f0e436e1...` | 92 765 845 B | `f34c7c71...` |
| `build` | 719.0 MiB | 7 679 818 / 57 585 743 / 57 568 538 B | — | 92 755 673 B | `9afc7ac3...` |
| `build_final` | 317.6 MiB | 6 126 474 B | `e6501ae9...` | 92 768 017 B | `a7556aaa...` |

### 4.1 Исторические build exe

| Файл | Размер (B) | Дата | Назначение |
|---|---:|---|---|
| `build/JarvisAssistant/JarvisAssistant.exe` | 7 679 818 | 14.11 | ранний UI build |
| `build/JarvisAssistantFinal/JarvisAssistantFinal.exe` | 57 585 743 | 20.11 | onefile UI build |
| `build/JarvisTrayTest/JarvisTrayTest.exe` | 57 568 538 | 20.11 | tray test build |
| `build/JarvisBackend/JarvisBackend.exe` | 92 755 673 | 21.11 02:01 | backend build |
| `build_final/JarvisAssistant/JarvisAssistant.exe` | 6 126 474 | 21.11 13:13 | final UI build |
| `build_final/JarvisBackend/JarvisBackend.exe` | 92 768 017 | 21.11 13:11 | final backend build |
| `build/icudt78.dll.conflict` | 33 126 192 | 14.11 | intermediate conflict |
| `build/icuuc.dll.conflict` | 2 744 112 | 14.11 | intermediate conflict |

Эти exe — исторические build-выходы, не установщики. Ни один не совпадает с
installed (см. ниже).

## 5. Ключевая проблема provenance

**Ни один build output не совпадает с установленными exe.**

| Артефакт | UI SHA-256 (начало) | Backend SHA-256 (начало) |
|---|---|---|
| S1 installed | `adf97b2e` | `fa74b4a8` |
| S2 installed | `d1c9e75e` | `1cfef017` |
| `dist` | `9d669789` (57.6 MB) | `9afc7ac3` |
| `dist_final` | `e6501ae9` | `a7556aaa` |
| `dist_install_final` | `f0e436e1` | `f34c7c71` |
| `build` | 57.6 MB / 7.6 MB | `9afc7ac3` |

Дополнительно:

- Build log `backups/_tools/ar_dev_01_3_build_nav.log` показывает сборку из
  `C:\projects\Jarvis\dist_regression\JarvisAssistant\...`.
- Каталог **`dist_regression` отсутствует**; восстановить точный build input
  нельзя.
- `dist/JarvisAssistant.exe` — 57.6 MB (похоже на onefile/старый формат),
  установленный UI — 6.1 MB; это разные типы сборки.
- В `/health` и exe **нет build id/commit**; ProductVersion только `0.2.0`.
- Installed содержит часть незакоммиченных фиксов (проверено по bytecode:
  `_dictation_model_path`, `on_menu_item_clicked`, `CONFIG_HOME`), но точный
  source state не зафиксирован.

**Следствие:** installer I1 нельзя воспроизвести из текущего `dist`; release
provenance отсутствует (AUDIT-012).

## 6. Что проверено

- Хэши I1/I2/I3 и всех build/installed exe (chunked SHA-256).
- ProductVersion установщиков: I1/I2 = 0.2.0, I3 = 0.1.0.
- Installed UI/backend bytecode: наличие/отсутствие конкретных фиксов
  (`_dictation_model_path`, `_last_new_chat_row_change`,
  `_media_download_pending`, `CONFIG_HOME`).
- Uninstall registry: только S1.
- Наличие `dist_regression`: отсутствует.
- Отсутствие `.env`/SQLite в installed каталоге.

Не проверялось: запуск S2, удаление/переустановка, содержимое I1 beyond
installed files, подпись exe.

## 7. Рекомендации (без выполнения)

1. **Сохранять I1** — единственный текущий установщик.
2. **Сохранять S1** — текущая установка; не удалять.
3. I2: оставить **одну** копию (например, в full backup artifacts); две
   лишние копии (`_tools/pre-regression` и restore) — кандидаты на удаление
   после подтверждения, что I2 не нужен для rollback.
4. I3: оставить внутри pre-arch backup как исторический 0.1.0; отдельно не
   дублировать.
5. S2: не удалять вручную; если не используется — удалить через
   `%LOCALAPPDATA%\Programs\Jarvis\unins000.exe` только с разрешения.
6. `dist_final`, `dist_install_final`, `build`, `build_final` — старые
   build-артефакты; кандидаты после пересборки и проверки.
7. `dist/JarvisAssistant` + `dist/JarvisBackend` (unpacked) — stale relative
   to installed; сохранять до восстановления provenance, затем заменить
   пересборкой.
8. В следующей сборке добавить build id/commit в exe и `/health`, собирать
   только из чистого commit, сохранять build log и input hash.
