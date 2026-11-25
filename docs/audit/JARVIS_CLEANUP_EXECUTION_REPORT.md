# JARVIS — Cleanup Execution Report (Phase 2)

Дата: 2026-11-22, 03:08–03:20 MSK  
Статус: **PARTIAL — Groups 1–2 PASS; Groups 3–4 BLOCKED by safety/preservation ambiguity**  
Разрешённые действия выполнены только для точных путей; ничего сверх разрешения
не удалялось. Code/DB/QSettings не изменялись.

## 1. Итог

| Показатель | До Phase 2 | После Phase 2 |
|---|---:|---:|
| Свободно на C: | **34.59 GB** | **70.91 GB** |
| Освобождено | — | **≈ 36.32 GB** (фактический прирост free space) |
| PASS-backup | 7 165.1 MiB | 7 165.1 MiB, manifest unchanged |
| B1–B6 | все существуют | все существуют, размеры не уменьшились |
| Code/Git | 6 modified + untracked | без изменений |

## 2. Group 1 — две неудачные backup-копии (DELETED, PASS)

Точные пути:

- `C:\projects\Jarvis\backups\JARVIS_FULL_RECOVERY_20261122_024544`
  — 6 950.5 MiB, 13 873 files;
- `C:\projects\Jarvis\backups\JARVIS_FULL_RECOVERY_20261122_024834`
  — 6 925.2 MiB, 13 858 files.

Проверки перед удалением:

- exact path guard; оба пути не являются PASS-backup;
- PASS-backup `..._024943` существует; `MANIFEST.json` SHA-256
  `a0f7d7af...` совпадает с `MANIFEST.sha256`;
- B1–B6 существуют;
- Git state не изменён.

Результат:

- обе директории удалены; `Test-Path` = False;
- фактически освобождено **13 981.6 MiB**;
- PASS manifest после операции: **`A0F7D7AF...` (не изменился)**.

## 3. Group 2 — четыре временных Restore-каталога (DELETED, PASS)

Точные пути в `%TEMP%`:

| Каталог | Размер до удаления |
|---|---:|
| `JARVIS_FULL_RECOVERY_RESTORE_024943` | 1 510.5 MiB |
| `JARVIS_FULL_RECOVERY_RESTORE_024943_025608` | 7 165.1 MiB |
| `JARVIS_FULL_RECOVERY_RESTORE_024943_025922` | 7 165.1 MiB |
| `JARVIS_FULL_RECOVERY_RESTORE_024943_030135` (PASS restore evidence) | 7 165.1 MiB |

Проверки:

- path guard: каждый каталог находится внутри `%TEMP%` и соответствует
  `JARVIS_FULL_RECOVERY_RESTORE_024943(_\d{6})?`;
- restore result JSON `%TEMP%\jarvis_restore_test_024943.json` **сохранён**;
- PASS-backup не затрагивался;
- удаление выполнялось через Python `shutil.rmtree` с очисткой read-only
  атрибутов Git objects (PowerShell `Remove-Item` не справился с коротким
  `486B~1` temp path).

Результат:

- все четыре каталога удалены; `Test-Path` = False;
- фактически освобождено **22 378.9 MiB** (первый каталог был частично удалён
  при первой попытке, затем удалён полностью);
- PASS manifest не изменился.

**Итого Groups 1–2:** фактически **36 360.5 MiB ≈ 35.5 GiB** по измерениям
удалённых данных; free space +36.32 GB (разница — округление/аллокация).

## 4. Group 3 — два новых SQLite `-shm` (NOT DELETED, BLOCKED)

Проверены:

| Sidecar | DB | Размер | WAL | Владелец/риск |
|---|---|---:|---:|---|
| `backend\data\jarvis_state.sqlite3-shm` | chat state | 32 768 B | 0 B | backend PID **7776** работает; chat DB — основная live DB |
| `data\filesystem_index.db-shm` | filesystem index | 32 768 B | 0 B | index используется backend; live process |

Что проверено:

- `psutil.Process(7776).open_files()` вернул пустой список (нет доступа к
  полному handle list; это **не** доказательство отсутствия соединения);
- `JarvisAssistant.exe` PID 48424: `AccessDenied`;
- `handle.exe`/`handle64.exe` отсутствуют;
- WAL обоих DB — 0 B, но `-shm` — shared-memory index; backend может открыть
  DB в любой следующий запрос.

**Решение: sidecars не удалены.** Не подтверждено, что DB не используются;
удаление SHM у live WAL DB небезопасно и может привести к гонке. Это
**BLOCKED**, а не FAIL: для удаления нужно либо остановить backend/UI с
разрешением, либо установить handle-inspection tool и доказать отсутствие
соединений.

Примечание: 247 старых audit-sidecars в каталогах бэкапов не входили в это
разрешение и не трогались.

## 5. Group 4 — дубликаты установщиков/архивов (NOT DELETED, AMBIGUOUS)

### Подтверждённые дубликаты installer I2

| Путь | Размер | SHA-256 |
|---|---:|---|
| B2 `backups/JARVIS_ARCH_02_FULL_20261121_150728/artifacts/Jarvis-Assistant-Setup.exe` | 839 335 051 | `3D9B3BCA...` |
| B5 `backups/_tools/Jarvis-Assistant-Setup-pre-regression.exe` | 839 335 051 | `3D9B3BCA...` |
| B5 `backups/_tools/restore_JARVIS_ARCH_02_FULL_20261121_150728/artifacts/Jarvis-Assistant-Setup.exe` | 839 335 051 | `3D9B3BCA...` |

Оригинал существует в B2; две лишние копии находятся внутри **B5 `_tools`**.

### Подтверждённые дубликаты архивов

Пример: `2026-11-14_12-32-05.zip` (165 343 557 B) с SHA-256
`D56219EF...` существует в `backend/backups` (B6) и в B1 source; такие же
копии есть в B3/B5. Все они находятся внутри защищённых B1/B3/B5/B6.

### Почему удаление не выполнено

Разрешение №4 допускает удаление лишних копий, но требование «обязательно
сохранить B1–B6» запрещает изменять содержимое этих backup-наборов. Все
найденные дубликаты installers/архивов находятся **только внутри B2/B5/B6**;
вне B1–B6 подтверждённых дубликатов нет.

Это неоднозначность; по правилу «остановиться и запросить разрешение» deletion
не выполнялся. Возможные варианты — в §8.

## 6. Что сохранено

| Объект | Статус |
|---|---|
| PASS-backup `JARVIS_FULL_RECOVERY_20261122_024943` | существует, 7 165.1 MiB, manifest `A0F7D7AF...` не изменён |
| **B1** `JARVIS_PRE_ARCH_20261121_001108` | существует, 11 969.4 MiB |
| **B2** `JARVIS_ARCH_02_FULL_20261121_150728` | существует, 5 962.2 MiB |
| **B3** `JARVIS_AR_DEV_01_3_USER_20261121_224225` | существует, 988.6 MiB |
| **B4** `jarvis-current-20261119-180724` | существует, 4 297.0 MiB |
| **B5** `backups/_tools` | существует, 7 919.2 MiB |
| **B6** `backend/backups` | существует, 988.5 MiB |
| Установки S1/S2 | не изменялись |
| Исходники / Git | 6 modified + untracked без изменений |
| Исторические чаты | B1–B6 не изменялись |
| Restore result JSON | `%TEMP%\jarvis_restore_test_024943.json` сохранён |

## 7. Проверки после очистки

- `Test-Path` для всех шести удалённых путей = **False**.
- PASS-backup manifest SHA-256 = `A0F7D7AF...` — **совпадает**.
- B1–B6 все существуют; размеры не уменьшились.
- Git: `master`, HEAD `a3608c8`, 6 modified, untracked без изменений;
  `git diff --stat` тот же (6 files / 107 insertions / 1 deletion).
- Free space: **34.59 → 70.91 GB**.
- Backend PID 7776 и UI PID 48424 не останавливались.
- Никакие DB main-файлы не изменялись.
- Ничего вне разрешённых путей не удалялось.

## 8. Требуется решение пользователя

### Group 3 — sidecars

Вариант A (рекомендуется): **оставить** оба `-shm` до остановки backend/UI;
sidecars безопасно удалить после control shutdown и проверки handles.

Вариант B: разрешить установить/использовать handle-inspection tool и удалить
только SHM без открытых handles, не останавливая backend (риск race).

Вариант C: разрешить кратковременную остановку backend/UI, удалить оба SHM,
затем перезапустить. Требуется отдельное разрешение.

### Group 4 — duplicate installers/archives

Вариант A (строгое сохранение B1–B6): **ничего не удалять**; дубликаты остаются
внутри B2/B5/B6.

Вариант B: разрешить удалить **две лишние копии I2 внутри B5**:
`_tools/Jarvis-Assistant-Setup-pre-regression.exe` и
`_tools/restore_JARVIS_ARCH.../artifacts/Jarvis-Assistant-Setup.exe`, сохранив
оригинал в B2. Освобождение ≈ **1.68 GB**; B5 изменится, но B2-оригинал и все
исторические данные сохранятся.

Вариант C: дополнительно разрешить удалить дубли zip-архивов внутри B6/B1/B3.
Не рекомендуется: уменьшает полноту защищённых B1/B3/B6.

**До решения Group 3/4 ничего больше не удаляется.**

## 9. Остаточные риски

- B1–B6 по-прежнему содержат дубликаты installer/архивов; потенциально
  ~2.15 GB (I2 ×2 + zip ×3) внутри защищённых наборов.
- Sidecars остаются; WAL=0, но live backend активен.
- Free 70.91 GB достаточно; cleanup можно продолжить позже.
- PASS-backup и restore evidence сохранены.
- Отчёт Phase 1/Phase 2 docs созданы после PASS-backup и не входят в него; код
  и пользовательские данные не менялись.

## 10. Статус Phase 2

**PARTIAL / BLOCKED:**

- Group 1: **PASS** (deleted).
- Group 2: **PASS** (deleted).
- Group 3: **BLOCKED** (no proof of no handles; not deleted).
- Group 4: **BLOCKED / AMBIGUOUS** (duplicates only inside protected B1–B6;
  awaiting decision).

**Control Point 2.** Phase 3 (code fixes) not started. Old build dirs, second
installation and unique archives untouched, as required.
