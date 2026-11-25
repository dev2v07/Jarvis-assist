# JARVIS — Backup Inventory

Дата: 2026-11-22  
Режим: **read-only**; файлы не удалялись и не перемещались.  
Цель: перечислить все локальные бэкапы Jarvis, проверить целостность,
дубликаты, состав и уникальные данные. Связанные документы:
[`JARVIS_DISK_INVENTORY.md`](JARVIS_DISK_INVENTORY.md),
[`JARVIS_INSTALLER_INVENTORY.md`](JARVIS_INSTALLER_INVENTORY.md),
[`JARVIS_CLEANUP_RECOMMENDATIONS.md`](JARVIS_CLEANUP_RECOMMENDATIONS.md).

## 1. Сводка

| # | Путь | Дата | Размер | Файлов | Тип | Проверка |
|---|---|---|---:|---:|---|---|
| B1 | `backups/JARVIS_PRE_ARCH_20261121_001108` | 21.11 00:12 | 11 809.0 MiB | 58 788 (manifest 58 748) | полный pre-arch, directory | **58 748/58 748 SHA-256 OK**, 24 DB integrity ok |
| B2 | `backups/JARVIS_ARCH_02_FULL_20261121_150728` | 21.11 15:08 | 5 962.2 MiB | 13 899 (manifest 13 866) | full checkpoint | **13 866/13 866 SHA-256 OK**, 0 mismatch |
| B3 | `backups/JARVIS_AR_DEV_01_3_USER_20261121_224225` | 21.11 22:42 | 988.6 MiB | 326 (manifest 320) | user data | **320/320 SHA-256 OK**, 4 DB integrity ok |
| B4 | `backups/jarvis-current-20261119-180724` | 19.11 18:07 | 4 297.0 MiB | 6 | старый tar.gz snapshot | SHA-256 `af0b7473...`; tar -tzf PASS (historical) |
| B5 | `backups/_tools` | 22.11 00:51 | 7 919.2 MiB | 15 425 | restore-копии, test env, логи | 132 DB integrity ok; restore-копии B2/B3 |
| B6 | `backend/backups` | 14–22.11 | 988.5 MiB | 317 | app backups + staging | 58 DB integrity ok; 3 старых zip-дубля |
| B7 | `data/backups` | 20.11 | 0.2 MiB | 2 | DB snapshots | integrity не перепроверялся |
| B8 | `backups/prebuild-user-data-*` (9) | 21–22.11 | 0 | 0 | пустые placeholder | — |

## 2. B1 — `JARVIS_PRE_ARCH_20261121_001108`

- **Создан:** 21.11.2026 00:12; длительность 260.9 s; Git HEAD в манифесте
  `c0e24e86...` (не текущий `a3608c8`).
- **Размер:** 12 541 089 471 B (11.68 GiB) по манифесту; на диске 11 809.0 MiB.
- **Состав:** `source/` (2 285 MiB), `runtime/` (4 971 MiB, включая dist),
  `user_data/` (4 210 MiB), `root/` (313.5 MiB), `databases/` (8.8 MiB),
  `config/`, `manifests/`, `repo_metadata/`.
- **Проверка:** `hash_verification` = 58 748 expected / 58 748 verified /
  0 mismatches / 0 unreadable; `integrity_failures` = 0; 24 SQLite copies
  сделаны SQLite backup API, integrity ok.
- **Секреты/настройки:** `config/qsettings_HKCU_Software_Jarvis.reg`
  (10 046 B), `config/user_environment_HKCU.reg` (14 046 B, включает Fish
  Audio keys), `source/backend/config/.env` (852 B),
  `source/backend/account_system/credentials.dpapi` (390 B).
- **DB:** 23–24 файла; максимум **47 sessions / 92 messages**; **25 chat_id**,
  которых нет в live DB. Это старые диагностические/тестовые чаты
  (`draft_*`, `phase4_*`, `knowledge*`, `voice_diag`) за 28.10–15.11.
- **Дубликаты:** ~9.44 GB хэшированных байт совпадают с другими roots;
  `runtime/dist` содержит старый installer 478 727 770 B и копии torch/Qt/
  playwright/Vosk.
- **Оценка:** основной pre-arch safety net; **сохранять**.

## 3. B2 — `JARVIS_ARCH_02_FULL_20261121_150728`

- **Создан:** 21.11.2026 15:08; Git в манифесте: `c0e24e86...` (не текущий
  `a3608c8`), branch `master`, dirty status (много M/??); это checkpoint
  JAR-ARCH-02.
- **Размер:** 6 240 242 464 B (5.95 GiB); на диске 5 962.2 MiB; 13 866
  записей манифеста; content SHA-256 `eaee6ef8...`.
- **Состав:** `source/` (935.3 MiB), `user_data/` (4 214.7 MiB),
  `artifacts/` (800.5 MiB), `config/`, `manifests/`, `metadata/`.
- **Проверка:** SHA256SUMS — **13 866/13 866 OK, 0 mismatch, 0 missing**
  (перепроверено в этом run).
- **Секреты/настройки:** `config/qsettings_HKCU_Software_Jarvis.reg`
  (11 220 B), `source/backend/config/.env` (853 B),
  `source/backend/data/account_system/credentials.dpapi` (390 B);
  installer `artifacts/Jarvis-Assistant-Setup.exe` 839 335 051 B,
  SHA-256 `3d9b3bca...` (старый, не текущий).
- **DB:** 40/78 main; 18 chat_id не в live; max 40 sessions/86 messages
  в SQLite-копиях; integrity ok.
- **Оценка:** verified full checkpoint; **сохранять**.

## 4. B3 — `JARVIS_AR_DEV_01_3_USER_20261121_224225`

- **Создан:** 21.11.2026 22:42; Git HEAD `a3608c8` (совпадает с текущим).
- **Размер:** 1 036 419 347 B (988.4 MiB); 320 файлов в манифесте.
- **Состав:** `user_data/backend_data`, `backend_config`, `backend_uploads`
  (15 файлов, 0.1 MiB), `backend_backups`, `localappdata/`, `config/`,
  `manifests/`.
- **Проверка:** SHA256SUMS — **320/320 OK, 0 mismatch** (перепроверено);
  SQLite integrity: `jarvis_state`, `jarvis.sqlite3`, account DB ×2 — все ok.
- **Секреты/настройки:** QSettings `.reg` 11 498 B; `backend_config/.env`
  853 B; `credentials.dpapi` 390 B.
- **DB:** 40 sessions / **116 messages** (самый свежий снимок user DB в
  бэкапах); 18 chat_id не в live; max 40/116.
- **Оценка:** самый свежий user-data snapshot; **сохранять**.

## 5. B4 — `jarvis-current-20261119-180724`

- **Создан:** 19.11.2026 18:07; tar.gz 4 502 576 816 B; SHA-256
  `af0b7473...` (совпадает с `MANIFEST.txt`).
- **Состав:** tar.gz + `runtime-databases/filesystem_index.db` (3.1 MiB),
  `jarvis_state.sqlite3` (4 KiB, пустой).
- **Проверка:** `tar -tzf PASS` по историческому манифесту; содержимое
  tar не распаковывалось в этом run.
- **Уникальность:** не доказана; это более старый snapshot (19.11), который
  может содержать source state до checkpoint 21.11. Chat DB пустой;
  пользовательских чатов нет.
- **Оценка:** потенциальный кандидат на удаление **только после** сравнения
  содержимого с B1/B2 и подтверждения, что уникальных данных нет.

## 6. B5 — `backups/_tools`

- **Размер:** 7 919.2 MiB / 15 425 файлов.
- **Крупнейшее:**
  - `restore_JARVIS_ARCH_02_FULL...` — 5 962.2 MiB / 13 897 файлов
    (restore-копия B2);
  - `restore_AR_DEV_01_3_USER...` — 988.6 MiB / 326 файлов (restore B3);
  - `Jarvis-Assistant-Setup-pre-regression.exe` — 800.5 MiB
    (SHA `3d9b3bca...`, дубль installer из B2);
  - тестовые env (`AR_DEV_01_3_TEST_ENV`, `MOCK_ENV`, `PROVIDER_ENV`,
    `TIMEOUT_ENV`, `GAME_ENV`, `DUP_ENV`) — <1 MB каждый;
  - логи/скриншоты/скрипты AR-DEV-01.x.
- **DB:** 132 SQLite-файла; max 51 sessions / 154 messages;
  **58 chat_id** не в live. Это тестовые/acceptance-данные, не пользовательская
  история; но перед удалением нужен экспорт/ревью.
- **Оценка:** restore-копии — явные дубли; тестовые env/логи — evidence,
  не пользовательские данные.

## 7. B6 — `backend/backups`

- **Размер:** 988.5 MiB / 317 файлов.
- **Состав:**
  - 3 старых backup: `2026-11-14_12-32-05`, `2026-11-14_18-32-13`,
    `2026-11-15_00-32-21` — по ~170.2 MiB dir + 157.7 MiB zip;
  - `phase4_baseline_20261115_204813` 3.3 MiB;
  - `phase4_ui_probe2`, `phase4_human_voice_probe*`,
    `phase4_metrics_20261115`, `phase4_runtime_*` — небольшие;
  - `2026-11-21_16-55-24` и `2026-11-21_22-55-24` — по ~0.3 MiB dir +
    zip 157.7 KiB;
  - staging-каталоги и `-wal/-shm` sidecar.
- **Проверка:** 58 DB integrity ok; max 40/116; **18 chat_id** не в live.
- **Дубликаты:** 3 старых zip — копии рядом лежащих dir (157.7 MiB ×3);
  старые dirs частично дублируют B1/B2/B3. Staging-каталоги не удаляются
  (AUDIT-021).
- **Оценка:** содержит уникальные старые чаты; **не удалять целиком** без
  экспорта; zip-дубли — кандидаты после проверки.

## 8. B7/B8 — прочее

- `data/backups/jarvis_state-runtime-20261120-201157.sqlite3` (60 KiB) и
  `jarvis_state-source-20261120-201157.sqlite3` (152 KiB) — два snapshot
  20.11; могут содержать состояние между B1 и B3. Integrity не
  перепроверялся; сохранять до решения.
- `backups/data/filesystem_index.db` (12 KiB) — индекс; не пользовательские
  чаты.
- `backups/prebuild-user-data-*` — 9 пустых каталогов-заглушек (0 байт).

## 9. Уникальные данные старых бэкапов

| Метрика | Значение |
|---|---:|
| Live DB | 42 sessions / 124 messages, 4 pinned |
| Глобально уникальных chat_id в бэкапах (не в live) | **65** |
| B1 pre-arch | 25 |
| B2 full | 18 |
| B3 user | 18 |
| B4 jarvis-current | 0 (пустая DB) |
| B5 `_tools` | 58 |
| B6 `backend/backups` | 18 |
| Максимум sessions/messages в копии | 51 / 154 (`_tools` test env) |
| SQLite integrity errors | 0 среди 213 проверенных DB |

Уникальные чаты — преимущественно тестовые/диагностические:
`draft_*`, `phase4_*`, `knowledge3-*`, `knowledge-smoke-*`,
`voice_diag`, `f*` (UI acceptance). Это **не подтверждённые пользовательские
ценности**, но и не доказано обратное. Перед удалением любых старых DB:
экспортировать список chat_id/заголовков и проверить с владельцем.

## 9.1 Критический gap покрытия source

| Бэкап | Git head в манифесте | Что покрывает |
|---|---|---|
| B1 pre-arch (21.11 00:12) | `c0e24e86...` | source на 00:12 + user data |
| B2 full (21.11 15:08) | `c0e24e86...` | source на 15:08 (dirty tree) + user data + installer |
| B3 user (21.11 22:42) | `a3608c8...` | **только user data**, без source |
| B4 jarvis-current (19.11 18:07) | — | старый tar, source 19.11 |

Текущий HEAD `a3608c8` (21:33) и 6 незакоммиченных файлов **не входят ни в
один verified full backup**. B2 старше коммитов `b421d86`/`a3608c8`; B3 не
содержит source. Git хранит коммиты, но uncommitted worktree changes и точный
build state не забэкаплены.

**Следствие:** перед cleanup/release необходимо создать новый full backup
source+user_data+QSettings+config и проверить его SHA-256. До этого нельзя
удалять `dist`, `dist_final`, `dist_install_final` или текущий source как
«лишние»: это единственные копии позднего состояния.

## 10. Секреты и настройки

| Объект | B1 | B2 | B3 |
|---|---|---|---|
| QSettings `.reg` | 10 046 B | 11 220 B | 11 498 B |
| `backend/config/.env` | 852 B | 853 B | 853 B |
| `credentials.dpapi` | 390 B | 390 B | 390 B |
| `user_environment_HKCU.reg` | 14 046 B (Fish keys) | — | — |
| Installer | 478 727 770 B | 839 335 051 B | — |

Все три содержат **секреты и пользовательские данные**. Не передавать третьим
лицам, не коммитить, не загружать в облако.

## 11. Дубликаты и целостность

- Инсталлятор `3d9b3bca...` (839 335 051 B) в B2 + `_tools` + restore-копии:
  **3 копии**, 1.56 GB waste.
- B5 restore B2 — 5.96 GB копия; B5 restore B3 — 0.99 GB копия.
- B6 старые zip — 3 × 157.7 MiB рядом с dir; ~473 MiB waste.
- B1 `runtime/dist` содержит старые build/installer (478.7 MiB) и
  дублированные torch/Qt/playwright/Vosk; это не отдельный бэкап, а
  source/runtime copy.
- Полный SHA-256 отчёт: [`JARVIS_DISK_INVENTORY.md`](JARVIS_DISK_INVENTORY.md).
- **Важно:** 32.86 GB общего duplicate waste включает внутренние копии
  PyInstaller и не является безопасным объёмом к удалению.

## 12. Побочный эффект аудита (обязательно к сведению)

Read-only открытие SQLite через `mode=ro` создало в каталогах бэкапов
**247 новых sidecar-файлов** (`-shm` 32 768 B, `-wal` 0 B), суммарно
**4 784 128 B (4.78 MB)**. 45 старых sidecar существовали до аудита.
Основные `.sqlite3/.db` файлы не изменялись (mtime не изменился), данные не
перезаписывались. Удаление sidecar не выполнялось из-за запрета на удаление
файлов; это можно сделать только с отдельным разрешением.

## 13.1 B7 — `JARVIS_FULL_RECOVERY_20261122_024943` (Phase 1)

- Создан 22.11.2026 02:49–02:56; **20 055 content files**,
  **7 503 954 624 B**; на диске 7 513 100 217 B.
- Git `a3608c8`, `master`; `.git` включён; 1 293 tracked; 20 changed/
  untracked; manifest `a0f7d7af...`; verification **PASS**.
- SQLite Online Backup API: chat 42/124/4 pinned; account/local/repo,
  legacy, filesystem — integrity ok.
- Secrets: 7 entries, DPAPI CurrentUser, 8 126 B; plaintext secrets отсутствуют.
- **Restore Test: PASS** (manifest 20 055/20 055, Git status, SQLite, secrets,
  installer; isolated `%TEMP%` copy).
- Это новый **актуальный** full recovery backup; B1–B6 сохраняются отдельно.
- Неудачные/незавершённые попытки `..._024544` (6 950.5 MiB) и
  `..._024834` (6 925.2 MiB) **удалены в Phase 2** (2026-11-22) с разрешения;
  PASS-backup `..._024943` сохранён, manifest `A0F7D7AF...` не изменился.

## 13. Что не проверено

- Содержимое `jarvis-current-...tar.gz` не распаковано; уникальность не
  доказана.
- B7 snapshots не проверены на integrity в этом run (не открывались повторно).
- Уникальность загруженных медиа/голосовых WAV между бэкапами не считалась
  пофайлово; uploads малы (15 файлов, 0.1 MiB).
- Восстановление из B1/B2/B3 в изолированный каталог в этом run не
  выполнялось (исторические restore-записи есть).
