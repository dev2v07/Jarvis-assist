# JARVIS — Full Recovery Backup & Restore Test Report

Дата: 2026-11-22  
Фаза: **Phase 1 — Full Backup + Restore Test**  
Статус: **PASS**  
Код, конфигурация, БД и пользовательские файлы **не изменялись**; удаления не
выполнялись. Секреты сохранены только в DPAPI-зашифрованном payload.

## 1. Итог

| Параметр | Значение |
|---|---|
| Backup | `C:\projects\Jarvis\backups\JARVIS_FULL_RECOVERY_20261122_024943` |
| Создан | 2026-11-22, 02:49–02:56 MSK |
| Git HEAD | `a3608c818968a25aa9d25fd0d578ab6806db6e91` (`master`) |
| Файлов (manifest content) | **20 055** |
| Размер content | **7 503 954 624 B** (7.50 GB / 6.99 GiB) |
| Размер на диске (с manifests) | **7 513 100 217 B** |
| `MANIFEST.json` SHA-256 | `a0f7d7af7fd5210dbf96a3ba319d90eceae502ec3bef1338b8fb05b1ab5b1850` |
| `SHA256SUMS.txt` SHA-256 | `b033d821d48b4c35c060d2ee2c5b4d477470f3f588a8814896523149344dc8de` |
| Manifest verification | **PASS**, 0 mismatches, 0 extra |
| Restore Test | **PASS** |
| Restore dir | `%TEMP%\JARVIS_FULL_RECOVERY_RESTORE_024943_030135` |

Свободно на C: до Phase 1 — 75.3 GB; после backup + restore + сохранённых
неудачных попыток — **34.6 GB** (см. §8).

## 2. Что сохранено

| Категория | Файлов | Байт |
|---|---:|---:|
| `source` | 8 396 | 894 095 959 |
| `user_data` | 11 623 | 5 745 864 182 |
| `release` | 10 | 859 228 016 |
| `database` | 5 | 4 739 072 |
| `config` | 4 | 10 855 |
| `metadata` | 17 | 16 540 |
| **Итого** | **20 055** | **7 503 954 624** |

### A. Source Code

- Весь worktree: tracked + 6 modified + untracked, включая:
  - `backend/agents/backup_agent.py`
  - `frontend/features/navigation/controller.py`
  - `frontend/features/voice/controller.py`
  - `frontend/jarvis_ui.py`
  - `frontend/tests/test_chat_flow.py`
  - `frontend/tests/test_voice_input.py`
  - `1`
  - `backend/tests/test_backup_agent_config.py`
  - `docs/architecture/audits/AR_DEV_01_3_FINAL_ACCEPTANCE_REPORT.md`
  - `docs/audit/*` (11 документов)
- **`.git` включён** (HEAD, index, objects, refs), поэтому backup — standalone
  Git checkout.
- Все **1 293** tracked-файла присутствуют; проверено `git ls-files -z`.
- Git status backup = Git status оригинала (10 строк; 6 modified + 4
  untracked-path entries), HEAD и branch совпадают.
- Включены `docs`, `packaging`, тесты, specs, `.github`, `.serena` config,
  `backend/voice_engine/{dataset,model_small,sound}`, `tools`, `tech-a`,
  ignored `Jarvis Sound Pack`/`jarvis_voice` (в user_data) и `.git`.

### B. User Data

- `user_data/data/` — Knowledge Library (`Bible`, `archive`, snapshots) 5.75 GB
  категории user_data.
- `user_data/jarvis_voice/` — 1.27 GB voice assets.
- `user_data/backend_data/{chroma,facts}`, `backend_uploads` (если есть).
- `user_data/localappdata/` — LocalAppData data без активных DB/credentials
  (они в database/secrets).
- SQLite через **Online Backup API**, не raw copy:
  - `database/jarvis_state.sqlite3` — **42 sessions / 124 messages / 4 pinned**,
    `integrity_check=ok`; modes: GAME 12, SELF_LEARNING 1.
  - `database/jarvis.sqlite3` (legacy) — integrity ok.
  - `database/account_state.localappdata.sqlite3` — 6 tables, integrity ok.
  - `database/account_state.repo.sqlite3` — 6 tables, integrity ok.
  - `database/filesystem_index.db` — 1 table, integrity ok.
- Копия chat DB соответствует source на момент backup; SHA-256
  `bb1d2492...`; размер 155 648 B.
- SQLite Online Backup API открыл live chat DB и `data/filesystem_index.db`
  read-only и создал по одному `-shm` (32 768 B, 02:50:32). Основные DB не
  изменялись (`mtime` не изменился), данные не перезаписывались. Sidecars не
  входят в backup и не удалялись; это transient audit artifacts.

### C. Configuration / Secrets

- `config/secrets.dpapi` — **DPAPI CurrentUser** encrypted ZIP (8 126 B),
  7 entries, payload 7 852 B:
  - `backend_config.env` (`.env`)
  - `backend_dev.env`
  - `backend_config_env.bak`
  - `account_server.env`
  - `credentials_repo.dpapi`
  - `qsettings_HKCU_Software_Jarvis.reg`
  - `user_environment_HKCU.reg`
- `config/config_index.json` — source paths, sizes, SHA-256; **без значений**.
- `config/restore_secrets.ps1` — decrypt helper.
- `config/SECRETS_FORMAT.md` — формат/ограничение: только same Windows
  user/profile.
- В backup **нет plaintext** `.env`, `.reg`, `credentials.dpapi`; проверено.
- LocalAppData `credentials.dpapi` отсутствует в системе; это существующее
  состояние (account DB без token), зафиксировано в этом отчёте, не
  маскировалось.

### D. Release Information

- `release/installer/Jarvis-Assistant-Setup.exe` — текущий installer
  839 335 591 B, SHA-256 `971bf102...`.
- `release/release_index.json` — installed S1/S2 hashes, `dist_regression`
  отсутствует.
- `release/build_outputs.json` — SHA-256 известных build outputs.
- `release/python-3.11.txt`, `pip-freeze-3.11.txt`, `python-live-3.14.txt`.
- `release/build-logs/` — AR-DEV-01.3 build/install logs.
- Крупные unpacked `dist*`/`build*` **не дублировались** (documented exclusion).
  Это соответствует разрешению не дублировать воспроизводимые build artifacts.

## 3. Явные исключения

Полный список — `metadata/exclusions.md`:

- `backups/` — B1–B6 сохраняются отдельно.
- `backend/jarvis_env`, `backend/device_env`, `backend/voice_engine/venv` —
  reproducible venvs.
- `backend/backups/` — B6, сохраняется отдельно.
- `backend/logs/`, `backend/workspace/` — runtime.
- `external/`, `models/`, `rocm-installer/` — third-party/model payloads.
- `dist/`, `dist_final/`, `dist_install_final/`, `build/`, `build_final/` —
  build artifacts; installer и hashes включены, unpacked trees — нет.
- `*.pth`, root `*.tar.gz` (включая `espeak-ng` — **но tracked espeak включён
  отдельно**), `.tmp_*`, `_docx_render_overlay`, `.docx_qa_*`.
- `Jarvis Browser`, `Jarvis Landing` — отдельные проекты.
- `.serena/cache`, `.serena/logs`.

## 4. Manifest и проверка

- `manifests/MANIFEST.json` — 20 055 записей: relative path, size, SHA-256,
  mtime, category.
- `manifests/SHA256SUMS.txt` — 20 055 строк.
- `manifests/MANIFEST.sha256` — hashes самих manifest-файлов.
- Проверка: все 20 055 файлов повторно захэшированы; **0 mismatches,
  0 extra, 0 missing**.
- Manifest не включает `manifests/` (иначе циклическая зависимость); их
  собственные SHA-256 зафиксированы в `MANIFEST.sha256`.

## 5. Restore Test — PASS

Тестовое восстановление в отдельный каталог:
`%TEMP%\JARVIS_FULL_RECOVERY_RESTORE_024943_030135` (полная копия backup,
7 165.1 MiB). Рабочий проект/DB/QSettings не затрагивались; backend не
запускался.

| Проверка | Результат |
|---|---|
| Manifest в restore | **20 055/20 055 PASS**, 0 mismatch/extra |
| Source structure | PASS |
| `.git` + HEAD/branch | `a3608c8`, `master` — PASS |
| Git status | совпадает с оригиналом (10 строк) — PASS |
| Незакоммиченные/untracked файлы | 20/20 present + hash match — PASS |
| Tracked files | 1 293/1 293 present — PASS |
| Chat DB | integrity ok; 42/124/4 pinned — PASS |
| Account DB ×2 | integrity ok; 6 tables — PASS |
| Filesystem index | integrity ok; 1 table — PASS |
| Secrets DPAPI | decrypt PASS; 7/7 entries hash match — PASS |
| QSettings/env/dev/credentials | присутствуют в encrypted payload — PASS |
| No plaintext secrets in backup | PASS |
| Installer | present; size & SHA-256 match — PASS |
| No backend/live DB touched | PASS |

**Restore Test status: PASS.**

## 6. Что было исправлено в процессе создания backup

Backup создавался итеративно; первые две попытки **не приняты**. На момент
Phase 1 они были сохранены; в Phase 2 удалены с отдельного разрешения (см.
`JARVIS_CLEANUP_EXECUTION_REPORT.md`):

1. `JARVIS_FULL_RECOVERY_20261122_024544` — 6 950.5 MiB; manifest mismatch
   `metadata/backup.log` (лог дописан после хэширования). **FAIL, retained.**
2. `JARVIS_FULL_RECOVERY_20261122_024834` — 6 925.2 MiB; остановлен из-за
   неверного layout root-файлов (`source/root/`). **Incomplete, retained.**
3. `JARVIS_FULL_RECOVERY_20261122_024943` — **PASS**, 7 165.1 MiB; после
   добавления `.git` и всех tracked-файлов manifest пересобран и проверен.

Исправления касались **только backup-скрипта/структуры backup**, не исходного
кода и не пользовательских данных.

## 7. Что не проверено

- Полное восстановление поверх рабочего каталога не выполнялось (только
  изолированная копия).
- Запуск приложения из restored source не выполнялся (это не требуется для
  проверки сохранности; отдельный acceptance — Phase 3/4).
- QSettings import в реестр не выполнялся; проверено наличие/хэш `.reg` в
  encrypted payload.
- `credentials.dpapi` LocalAppData отсутствует; восстановление account token
  невозможно, потому что его нет в системе (не ошибка backup).
- Decrypt secrets на другом Windows user/profile не проверялся (DPAPI
  ограничение, документировано).

## 8. Диск и артефакты

- Free C: до Phase 1 — 75.3 GB; после — **34.6 GB**.
- Backup PASS: 7.5 GB content.
- Retained failed/incomplete backups: 6.95 + 6.93 GB.
- Restore test dirs: 1.51 + 7.17 + 7.17 + 7.17 GB (три неудачные/частичные
  попытки и финальная PASS).
- На момент Phase 1 все артефакты были сохранены; **в Phase 1 ничего не
  удалялось**.
- В Phase 2 с отдельного разрешения удалены две неудачные backup-копии и
  четыре restore-каталога; PASS-backup и B1–B6 сохранены.
- Sidecars/duplicates внутри B1–B6 в Phase 2 не удалялись; см.
  `JARVIS_CLEANUP_EXECUTION_REPORT.md`.

## 9. Итоговый статус

| Критерий | Статус |
|---|---|
| Full source + uncommitted + untracked | **PASS** |
| `.git` metadata | **PASS** |
| User data / DB via Online Backup API | **PASS** |
| Account DB | **PASS** |
| Config/secrets encrypted | **PASS** |
| Manifest all files | **PASS** |
| Restore Test | **PASS** |
| Data loss during backup | **NONE observed** |
| Cleanup performed | **NONE** |
| Code changed | **NONE** |

**Контрольная точка 1 достигнута. Backup принят как PASS.** Phase 2 выполнена
частично; текущий статус — в `JARVIS_CLEANUP_EXECUTION_REPORT.md`.
