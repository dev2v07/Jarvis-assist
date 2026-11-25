# JARVIS — Installer & Build Inventory (2026-11-24)

Область: только `C:\projects\Jarvis` (по решению владельца). Искались `Jarvis-Assistant-Setup*.exe`, `JarvisAssistant*.exe`, `JarvisBackend.exe`, `*.msi`,
каталоги `dist*`, `build*`, `release`, `installer`, `publish`.
Установленной копии сейчас нет.

## 1. Установщики

| # | Путь | Размер | Дата | Версия | SHA-256 | Дубликат? | Статус |
|---|---|---|---|---|---|---|---|
| I-1 | `C:\projects\Jarvis\dist\Jarvis-Assistant-Setup.exe` | 839 335 591 | 2026-11-22 00:30 | 0.2.0 (`packaging/*.iss`) | `971bf1027c93a54145bb39ae5fd34bdb83950f263993539e42e73c1e754b2eb5` | = I-2 побайтно | Самый новый; **не содержит** правок worktree от 22.11 14:51; без build-id/commit |
| I-2 | `C:\projects\Jarvis\backups\JARVIS_FULL_RECOVERY_20261122_024943\release\installer\Jarvis-Assistant-Setup.exe` | 839 335 591 | 2026-11-22 00:30 | 0.2.0 | `971bf102…2eb5` | = I-1 | Внутри резервной копии |

Итого установщиков: **2 файла, 1 уникальный** (1.563 GiB, из них 0.782 GiB — полный дубликат).
Ранее (21.11) существовали ещё `backups/_tools/Jarvis-Assistant-Setup-pre-regression.exe`, копии в `ARCH_02_FULL` и `PRE_ARCH` — сейчас удалены.

## 2. Сборки (PyInstaller)

| # | Каталог | Файлов | Размер | Даты файлов | Ключевые EXE (SHA-256, первые 16) | Оценка |
|---|---|---|---|---|---|---|
| D-1 | `dist\JarvisAssistant` | 16 813 | 3.32 GiB | 20.11 22:55–23:04 | `JarvisAssistant.exe` 57.6 MB `9d669789…`; `backend_runtime\JarvisBackend.exe` 62.3 MB `830bb078…` | Старая сборка (onefile-UI 57 МБ); **источник по умолчанию в .iss** (`MySourceDir=..\dist\JarvisAssistant`) |
| D-2 | `dist\JarvisBackend` | 14 504 | 1.75 GiB | 21.11 02:01 | `JarvisBackend.exe` 92.8 MB `9afc7ac3…` (= `build\JarvisBackend`) | Промежуточная |
| D-3 | `dist_final\JarvisAssistant` | 18 204 | 2.43 GiB | 21.11 13:11–13:13 | `JarvisAssistant.exe` 6.1 MB `e6501ae9…`; backend `a7556aaa…` | Промежуточная |
| D-4 | `dist_final\JarvisBackend` | 14 521 | 1.76 GiB | 21.11 13:11 | `a7556aaa…` (= D-3 backend) | Полный дубль backend из D-3 |
| D-5 | `dist_install_final` | 18 190 | 2.43 GiB | 20.11 02:22–21.11 11:49 | `JarvisAssistant.exe` `f0e436e1…`, backend `f34c7c71…`, `unins000.exe` | Образ установленного приложения на 21.11 (с деинсталлятором) |
| D-6 | `build\JarvisAssistant`, `build\JarvisAssistantFinal`, `build\JarvisBackend`, `build\JarvisTrayTest` | 69 | 0.70 GiB | 14.11–21.11 | `JarvisTrayTest.exe` 57.6 MB; `JarvisAssistantFinal.exe` = D-1 UI | Промежуточные артефакты PyInstaller |

Итого сборок: **6 групп, 4 каталога верхнего уровня, 13.16 GiB** (dist 5.84 + dist_final 4.18 + dist_install_final 2.43 + build 0.70;
в `dist` входит и установщик I-1 0.78 GiB).

### Соответствие исходникам и установленной версии (проблема №13)
- По `release/release_index.json` в B-1 последняя установка (22.11 00:19) имела `JarvisAssistant.exe` `adf97b2e…` и `JarvisBackend.exe` `fa74b4a8…` —
  **ни один EXE в D-1…D-6 с ними не совпадает**. Т.е. каталоги `dist*`/`build` — более ранние сборки; файлы, из которых собран I-1, на диске не сохранились.
- I-1 собран из грязного дерева, commit/build-id не записан, а worktree менялся ещё 14 часов после сборки. Установленной версии сейчас нет.
- Вывод: сборки D-1…D-6 — категория **C (старые версии)**; уникальной пользовательской информации в них нет (инсталлятор исключает `*.env`, `*.sqlite3`, `data\*`).

## 3. Полные дубликаты внутри сборок (SHA-256)

Только по зоне Jarvis найдено **22.35 GiB лишних копий** (31 923 группы). Из них, относящиеся к сборкам:
- 6.72 GiB — файлы, повторяющиеся между `backend/jarvis_env` и `dist`, `dist_final`, `dist_install_final` (torch, PySide6 и т.д.);
- 0.96 GiB — `backend/voice_engine` ↔ `dist`;
- 0.78 GiB — I-1 ↔ I-2;
- 0.13 GiB — внутри `dist`/`dist_final`/`dist_install_final`;
- пример: `torch_cpu.dll` 227 MiB ×5 копий, `sudachidict system.dic` 207 MiB ×5.
Полный перечень — `JARVIS_DISK_INVENTORY.md`, раздел «Дубликаты».
