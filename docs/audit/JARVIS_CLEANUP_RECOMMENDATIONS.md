# JARVIS — Cleanup Recommendations

Дата: 2026-11-22  
Статус: **РЕКОМЕНДАЦИИ; НИЧЕГО НЕ УДАЛЕНО, НЕ ПЕРЕМЕЩЕНО, НЕ
ПЕРЕИМЕНОВАНО.**  
Любое действие — только после отдельного разрешения владельца. Этот документ
не является разрешением на удаление.

Связанные документы:
[`JARVIS_DISK_INVENTORY.md`](JARVIS_DISK_INVENTORY.md),
[`JARVIS_BACKUP_INVENTORY.md`](JARVIS_BACKUP_INVENTORY.md),
[`JARVIS_INSTALLER_INVENTORY.md`](JARVIS_INSTALLER_INVENTORY.md).

## 1. Главное правило

Не удалять ничего, пока не доказано, что существует **проверенная копия** тех
же данных и что удаляемое не является единственным экземпляром пользовательской
истории, настроек, ключей или build provenance.

**Не трогать:**

- `backups/JARVIS_PRE_ARCH_20261121_001108` — единственный полный pre-arch
  backup с проверенными 58 748 хэшами, QSettings и user env;
- `backups/JARVIS_ARCH_02_FULL_20261121_150728` — verified full checkpoint
  (13 866/13 866);
- `backups/JARVIS_AR_DEV_01_3_USER_20261121_224225` — самый свежий user-data
  snapshot (320/320);
- live `backend/data/jarvis_state.sqlite3`, `backend/config/.env`,
  `backend/dev.env`, QSettings `HKCU\Software\Jarvis\Jarvis Assist`;
- текущую установку `%LOCALAPPDATA%\Programs\Jarvis Assistant`;
- текущий installer `dist/Jarvis-Assistant-Setup.exe`;
- исходники, `.git`, `docs`, `packaging`, модели/голосовые ассеты.

## 1.1 Phase 1 temporary artifacts (первые кандидаты Phase 2)

После backup/restore остались **временные артефакты**, не являющиеся
пользовательскими данными:

**Уже удалено в Phase 2 (2026-11-22):**

- `backups/JARVIS_FULL_RECOVERY_20261122_024544` — 6 950.5 MiB;
- `backups/JARVIS_FULL_RECOVERY_20261122_024834` — 6 925.2 MiB;
- `%TEMP%\JARVIS_FULL_RECOVERY_RESTORE_024943*` — 4 каталога (≈22.38 GB).

PASS-backup `..._024943` и restore result JSON сохранены. Подробности:
`JARVIS_CLEANUP_EXECUTION_REPORT.md`. Остальные Tier A–D не выполнялись.

## 2. Тир A — точные дубликаты целых копий (наименьший риск)

| Кандидат | Размер | Почему дубль | Что сохранить |
|---|---:|---|---|
| `backups/_tools/restore_JARVIS_ARCH_02_FULL_...` | 5 962.2 MiB | restore-копия B2; hash-идентичные файлы | оригинал B2 |
| `backups/_tools/restore_AR_DEV_01_3_USER_...` | 988.6 MiB | restore-копия B3 | оригинал B3 |
| `backups/_tools/Jarvis-Assistant-Setup-pre-regression.exe` | 800.5 MiB | 2-я копия installer `3d9b3bca...` | одна копия в B2 |
| `_tools/restore_full/artifacts/Jarvis-Assistant-Setup.exe` | 800.5 MiB | 3-я копия installer `3d9b3bca...` | одна копия в B2 |
| `backend/backups/2026-11-14_*.zip`, `2026-11-15_*.zip` | 157.7 MiB ×3 = 473.1 MiB | zip рядом с распакованным dir | dir с SQLite API |
| **Итого A** | **≈ 9 025 MiB (8.8 GiB)** | | |

Перед удалением A:

1. Убедиться, что B2/B3 проходят `SHA256SUMS` (B2/B3 уже проверены в этом run).
2. Сравнить `restore` и оригинал по `SHA256SUMS`/hash (в этом run
   restore-копии хэш-идентичны, но полный файловый diff не делался).
3. Проверить, что installer `3d9b3bca...` не нужен для rollback на 0.2.0
   предыдущей сборки; если нужен — оставить **ровно одну** копию.
4. Не удалять `backend/backups` dirs: в них есть уникальные chat_id (18), пока
   не сделан экспорт.

## 3. Тир B — старые build-артефакты

| Кандидат | Размер | Комментарий |
|---|---:|---|
| `dist_final/` | 4 283.5 MiB | build 21.11 13:13; UI/backend hashes не совпадают с installed |
| `dist_install_final/` | 2 488.1 MiB | тестовая install-копия 21.11 11:45 |
| `build/` | 719.0 MiB | PyInstaller intermediate |
| `build_final/` | 317.6 MiB | PyInstaller intermediate |
| **Итого B** | **≈ 7 808 MiB (7.6 GiB)** | |

Условия:

- Сначала восстановить provenance: пересобрать из чистого commit, получить
  новый installer с build id, проверить clean install/upgrade.
- Сохранить **один** актуальный installer и **одну** распакованную сборку,
  если она нужна для диагностики.
- Не удалять `dist/Jarvis-Assistant-Setup.exe` (I1) и текущую install S1.

## 4. Тир C — старые snapshot/install

| Кандидат | Размер | Условие |
|---|---:|---|
| `backups/jarvis-current-20261119-180724` | 4 297.0 MiB | только после сравнения tar content с B1/B2; в нём пустая chat DB, но source state 19.11 |
| `%LOCALAPPDATA%\Programs\Jarvis` (S2) | 2 494.7 MiB | только если не используется; удалять через `unins000.exe`, не вручную |
| **Итого C** | **≈ 6 792 MiB (6.6 GiB)** | |

`jarvis-current` не распаковывался; его уникальность **не доказана**. Поэтому
это кандидат «после проверки», а не «удалить сейчас».

## 5. Тир D — текущий unpacked dist (после пересборки)

| Кандидат | Размер | Условие |
|---|---:|---|
| `dist/JarvisAssistant` | 3 397.1 MiB | после нового build/installer; текущий не совпадает с installed |
| `dist/JarvisBackend` | 1 787.5 MiB | то же |
| **Итого D** | **≈ 5 185 MiB (5.1 GiB)** | |

Не удалять до появления воспроизводимого build input: `dist_regression`
отсутствует, и текущий `dist` — единственный оставшийся распакованный
UI/backend набор (хотя и stale).

## 6. Итоговая оценка

| Сценарий | Освобождение |
|---|---:|
| A (только точные дубли) | **≈ 8.8 GiB** |
| A+B (дубли + старые build) | **≈ 16.4 GiB** |
| A+B+C (плюс старый snapshot/install) | **≈ 23.1 GiB** |
| A+B+C+D (плюс unpacked dist после rebuild) | **≈ 28.1 GiB** |

Свободно на C: **75.1 GB**. Cleanup не срочен; риск потери данных/истории
важнее экономии места.

## 7. Побочный эффект текущего аудита

Read-only SQLite inspection создал **247 sidecar-файлов** (`-shm` 32 768 B,
`-wal` 0 B) в каталогах бэкапов, суммарно **4 784 128 B (4.78 MB)**.
Основные DB не изменялись. Удаление этих файлов не выполнялось из-за запрета
на удаление. Если владелец разрешит, безопасно удалить **только** файлы с
mtime 22.11.2026 02:18–02:19, созданные этим аудитом, не трогая 45 старых
sidecar и не трогая live DB.

## 8. Порядок безопасной очистки (предложение)

0. **Новый full backup source+user_data+QSettings+config** после текущего HEAD
   и незакоммиченных изменений: ни B1, ни B2, ни B3 не покрывают текущий
   source (см. `JARVIS_BACKUP_INVENTORY.md` §9.1). Без этого Tier B/C/D
   запрещены.
1. **Стоп-проверка:** нет запущенных Jarvis/backend; live DB не открыта.
2. **Экспорт уникальных данных:** 65 chat_id из старых DB, QSettings `.reg`,
   список pinned/self-learning; сохранить в отдельный архив.
3. **Проверка бэкапов:** B1/B2/B3 hashes; restore B3 в temp; integrity.
4. **Тир A:** удалить только restore-копии и лишние installer-копии; после
   каждого шага — hash/размер.
5. **Тир B:** после нового build/installer — удалить старые build dirs.
6. **Тир C:** после diff tar — удалить старый snapshot; S2 — через uninstaller
   только с разрешения.
7. **Тир D:** после rebuild — удалить unpacked dist, оставить installer.
8. **Финал:** `git status`, `Get-PSDrive`, SHA-256 оставшихся бэкапов,
   обновить `JARVIS_DISK_INVENTORY.md`.

## 9. Чего делать нельзя

- Удалять `backups/JARVIS_PRE_ARCH`, `JARVIS_ARCH_02_FULL`,
  `JARVIS_AR_DEV_01_3_USER` целиком.
- Удалять `backend/backups` без экспорта 18 уникальных chat_id.
- Удалять live DB/config/QSettings/секреты.
- Удалять текущую установку или текущий installer.
- «Чистить» `dist`/`build` до восстановления provenance.
- Удалять `-shm/-wal` вслепую: часть принадлежит live DB; удалять только
  audit-created sidecars после остановки backend.
- Перемещать/переименовывать бэкапы без манифеста и проверки hash.
