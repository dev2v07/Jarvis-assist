# JARVIS — Audit Changelog

Формат: `YYYY-MM-DD — этап — изменения — проверки — следующий шаг`.

## 2026-11-22 — Phase 3.1: Voice Persistence & Chat Integrity (CP1)

**Статус:** реализовано; commit/push/rebuild/schema migration не выполнялись.

- **FIXED (7):** 001 voice persistence, 004 unified text/voice context,
  005 polling existing chats, 006 Voice Session binding on chat switch,
  014 single voice UI state, 018 dictation worker identity, 032 voice
  recents/unread.
- Deterministic `voice:<turn_id>:user/assistant` ids + idempotent ChatStore;
  no new columns/migration. Smalltalk canonical text verified from actual WAVs
  with Vosk + faster-whisper.
- Tests: backend **282 OK (2 skipped)**; new backend 14, new frontend 9;
  frontend **209 OK** ordered. Default frontend discovery still hits the
  pre-existing provider-dialog access violation (AUDIT-015/026).
- Existing user changes preserved (AUDIT-011 path fix, AUDIT-030 time guard,
  backup CONFIG_HOME, tests).
- Live data/config hashes unchanged; backend/UI were alive at start but exited
  during the session without an agent stop command (DB closed cleanly; no
  restart); no live mic/TTS/QWebEngine run.
- Report: `docs/audit/PHASE_3_1_REPORT.md`; CP1, Phase 3.2 not started.

## 2026-11-22 — Phase 3.0: Preflight & Change Map (COMPLETE, code unchanged)

**Статус:** preflight завершён; код не изменялся; commit/push не выполнялись;
пользовательские данные и процессы не затронуты.

- Git: `master`, HEAD `a3608c8`, 6 modified (107+/1-), staged=0, stash empty.
- Baseline: backend **268 OK (2 skipped)**, frontend **200 OK**;
  compileall FAIL на 2 tracked generator'ах (AUDIT-034) + vendor mediapipe.
- DB: 42/124/4 pinned, modes GAME 12/SELF_LEARNING 1, integrity ok; account
  DBs и filesystem index integrity ok.
- PASS-backup manifest `A0F7D7AF...`; B1–B6 существуют; free 70.67 GB.
- Strict status: **33 PRESENT, 3 PARTIAL (011/022/035), 5 POTENTIAL
  (015/016/017/030/031), 1 WITHDRAWN (042), 0 FIXED**.
- Preflight report: `docs/audit/PHASE_3_PREFLIGHT_REPORT.md`.
- Phase 3.1 needs decisions: schema/idempotency approach, smalltalk text,
  voice switch stop vs rebind.
- Next: **CP0**, ожидание подтверждения; Phase 3.1 не начата.

## 2026-11-22 — Phase 2: Safe Cleanup (PARTIAL / Control Point 2)

**Статус:** Groups 1–2 выполнены; Groups 3–4 остановлены по безопасности/
неоднозначности. Код не изменялся.

- Удалены две неудачные backup-копии `..._024544` (6 950.5 MiB) и
  `..._024834` (6 925.2 MiB); freed 13 981.6 MiB.
- Удалены четыре restore-каталога `%TEMP%\JARVIS_FULL_RECOVERY_RESTORE_024943*`
  (1 510.5 + 3 × 7 165.1 MiB); freed 22 378.9 MiB.
- Free C: **34.59 → 70.91 GB**.
- PASS-backup `..._024943` manifest `A0F7D7AF...` не изменился; B1–B6,
  установки, исходники и исторические чаты сохранены.
- Sidecars: не удалены — не доказано отсутствие handles у live backend;
  chat DB/filesystem index активны. BLOCKED.
- Duplicate installers/archives: все найденные копии находятся внутри
  защищённых B1–B6; удаление остановлено до решения пользователя. AMBIGUOUS.
- Отчёт: `docs/audit/JARVIS_CLEANUP_EXECUTION_REPORT.md`.
- Следующий шаг: **Control Point 2**, ожидание решения по sidecars и дублям.

## 2026-11-22 — Phase 1: Full Recovery Backup + Restore Test (PASS)

**Статус:** backup принят как PASS; restore test PASS. Код/конфигурация/БД/
QSettings/installer не изменялись; удаления не выполнялись.

- Backup: `backups/JARVIS_FULL_RECOVERY_20261122_024943`.
- Content: **20 055 files / 7 503 954 624 B**; manifest
  `a0f7d7af...`; на диске 7 513 100 217 B (с manifests).
- Git: `a3608c8`, `master`; `.git` включён; 1 293/1 293 tracked; 20
  changed/untracked files с совпадающими hash; Git status совпадает.
- SQLite Online Backup API: chat 42/124/4 pinned, modes GAME 12 +
  SELF_LEARNING 1; account local/repo, legacy, filesystem index — integrity ok.
- Secrets: 7 entries, DPAPI CurrentUser, 8 126 B; plaintext secrets в backup
  отсутствуют; QSettings/.env/dev.env/credentials в encrypted payload.
- Restore Test: `%TEMP%\JARVIS_FULL_RECOVERY_RESTORE_024943_030135` — PASS
  (manifest 20 055/20 055, Git, tracked, 20 changed files, SQLite, secrets,
  installer); backend/live DB не затрагивались.
- Первые две попытки не приняты и **сохранены**: `..._024544` (manifest log
  mismatch) и `..._024834` (неверный layout); не удалялись.
- Free C: 75.3 → **34.6 GB** из-за PASS backup + retained failed backups +
  restore dirs. Cleanup — только Phase 2 с разрешения.
- Отчёт: `docs/audit/JARVIS_FULL_RECOVERY_BACKUP_REPORT.md`.
- Следующий шаг: **Control Point 1**, ожидание согласования Phase 2.

## 2026-11-22 — Context Verification + Disk/Backup/Installer Inventory

**Статус:** read-only завершён; код/конфигурация/БД/QSettings/installer не
изменялись; удаления/перемещения не выполнялись.

### Проверка контекста worktree / HEAD / installed

- Установленный build проверен по bytecode PyInstaller PYZ:
  - **AUDIT-011 FIXED** в worktree и installed (`_dictation_model_path`,
    `BASE_DIR` отсутствует); **PRESENT только в HEAD**.
  - **AUDIT-005 PRESENT** в installed: `open_history_chat` не вызывает
    `startPolling`, `create_new_chat` вызывает.
  - **AUDIT-013 PRESENT** в installed: `JarvisChatBridge.__init__` не создаёт
    `_media_download_pending`.
  - **AUDIT-022 PARTIAL**: installed `backup_agent` содержит `CONFIG_HOME`;
    `dev.env`/QSettings по-прежнему не входят.
  - **AUDIT-030 PRESENT** в installed (itemClicked + time-guard); в HEAD ветки
    нет.
- **AUDIT-042 WITHDRAWN**: installed `backend/` 57.1 MiB и `frontend/`
  48.4 MiB — asset payload, не пустые; false positive.
- Итог: 42 ID = **41 valid + 1 withdrawn**; из valid **36 фактов + 5
  потенциальных**; P0 — 1, P1 — 14, P2 — 17, P3 — 9 valid.

### Диск/бэкапы/установщики

- `backups/` — 30.41 GB / 88 447 файлов; build+dist — 13.46 GB; две
  установки — 4.99 GB.
- SHA-256: 180 888 файлов, 26 292 группы дубликатов, **32.86 GB waste**
  (включая внутренние копии PyInstaller; не всё удаляемо).
- B1 pre-arch: 58 748/58 748 hash OK; B2 full: 13 866/13 866 OK;
  B3 user: 320/320 OK; 0 SQLite integrity errors среди 213 DB.
- 65 chat_id в старых бэкапах отсутствуют в live; 18–25 на корневой backup,
  58 в `_tools`; это тестовые/диагностические данные.
- 3 уникальных installer: `971bf102...` (current), `3d9b3bca...` (×3),
  `1b0d3a3c...` (0.1.0). Installed UI `adf97b2e...` не совпадает ни с одним
  build output; build input `dist_regression` отсутствует.
- Вторая install: `%LOCALAPPDATA%\Programs\Jarvis` (2 494.7 MiB,
  exe `d1c9e75e...`), не зарегистрирована в Uninstall.

### Побочный эффект

- 247 audit-created `-shm/-wal` sidecar (4 784 128 B) в каталогах бэкапов;
  основные DB не изменялись. Не удалялись из-за запрета на удаление.

### Созданные документы

- `docs/audit/JARVIS_DISK_INVENTORY.md`
- `docs/audit/JARVIS_BACKUP_INVENTORY.md`
- `docs/audit/JARVIS_INSTALLER_INVENTORY.md`
- `docs/audit/JARVIS_CLEANUP_RECOMMENDATIONS.md`

### Следующий шаг

Согласовать план Phase 4.0–4.5; cleanup и удаление sidecar — только с
отдельным разрешением.

## 2026-11-22 — Audit Baseline (Preflight + Discovery + Baseline Tests)

**Статус:** завершён audit-only этап. Код не изменялся; commit/push не
выполнялись.

### Исходное состояние

- Branch: `master`, ahead of `origin/master` by 6.
- HEAD: `a3608c8` (`docs: record regression recovery commit`).
- Staged: нет. Stash: нет.
- Modified (pre-existing, сохранены):
  - `backend/agents/backup_agent.py`
  - `frontend/features/navigation/controller.py`
  - `frontend/features/voice/controller.py`
  - `frontend/jarvis_ui.py`
  - `frontend/tests/test_chat_flow.py`
  - `frontend/tests/test_voice_input.py`
- Untracked (pre-existing + audit doc):
  - `1` (диагностический файл, 168 B)
  - `backend/tests/test_backup_agent_config.py`
  - `docs/architecture/audits/AR_DEV_01_3_FINAL_ACCEPTANCE_REPORT.md`
- Live backend: PID 7776, `C:\Python314\python.exe backend\main.py`, `:8000`,
  Python 3.14.2; не останавливался.
- Installed: Jarvis Assistant 0.2.0, exe SHA-256
  `adf97b2ebf2f7148c006cc3650ea9a9f381a4a2487857db1969a3e62d519da9d`.
- Installer: `dist/Jarvis-Assistant-Setup.exe`, 839 335 591 B, SHA-256
  `971bf1027c93a54145bb39ae5fd34bdb83950f263993539e42e73c1e754b2eb5`.

### Выполнено

1. Инвентаризация Git, процессов, портов, SQLite, backups, config, QSettings,
   installed/frozen layout.
2. Architecture discovery: backend composition/re routers/services/agents,
   frontend composition/mixins/network/chat/voice, data ownership.
3. Baseline tests:
   - backend: **268 OK (2 skipped)**, 61.6 s;
   - frontend: **200 OK**, 9.2 s (при `PYTHONPATH='.;frontend' -t .`);
   - frontend без корректного invocation: 11 import errors;
   - compileall: 2 tracked generator IndentationError + vendor test.
4. Live API: `/openapi.json` 88 paths / 92 operations; `/health` 200.
5. Static endpoint reconciliation: 26 frontend calls, 0 missing.
6. DB: 42 sessions / 124 messages, WAL, `integrity_check=ok`.
7. Verification of known issues #1–#13 (см. acceptance report).
8. Defect register: 42 ID (41 valid + 1 withdrawn — AUDIT-042 false positive);
   P0 — 1, P1 — 14, P2 — 17, P3 — 9 valid.
9. Independent read-only audits (chat/voice, providers, GUI, storage); ключевые
   выводы перепроверены по коду.

### Созданные документы

- `docs/audit/JARVIS_SYSTEM_ARCHITECTURE.md`
- `docs/audit/JARVIS_MODULE_INVENTORY.md`
- `docs/audit/JARVIS_DEFECT_REGISTER.md`
- `docs/audit/JARVIS_INTEGRATION_MAP.md`
- `docs/audit/JARVIS_REGRESSION_STRATEGY.md`
- `docs/audit/JARVIS_ACCEPTANCE_REPORT.md`
- `docs/audit/JARVIS_CHANGELOG.md` (этот файл)

### Ключевые новые факты (не из старых отчётов)

1. Провайдерская ошибка кэшируется как `_chat_stub` на 300 с
   (`llm_service.py:238-256`) — новый P1, объясняет «recovery → fallback».
2. `/chat` не публикует `turn.failed`; `Agent.run` глотает исключения
   (`agent_base.py:71-83`) — terminal-event gap.
3. Retry budget 141 с против клиентского timeout 60 с.
4. В `HEAD` dictation использует `Path(BASE_DIR)` без импортов — NameError,
   который Qt проглатывает.
5. Chat polling не запускается для открытого чата: voice rows не появляются в UI.
6. Voice context фильтруется `source="voice"`, text — `source="chat"`; смешанный
   чат теряет половину контекста.
7. Sidebar voice не останавливается при смене чата; `chat_id` фиксирован.
8. `downloadAttachment` bridge падает с `AttributeError`.
9. Backup копирует WAL-БД main-файлом без sidecar/integrity; restore отсутствует;
   staging занимает 988 MB.
10. Installed build старше текущего source; build id отсутствует.
11. Account DPAPI-файл не мигрирует в LocalAppData.
12. `CONFIG_HOME/.env` не загружается в `os.environ` при старте.

### Не подтверждено / не воспроизведено

- `0xC0000005` — 200 frontend tests OK, crash не воспроизведён.
- Цвет окна при «thinking» — статической причины нет, нужен visual trace.
- «Ответ сверху → снизу» — структурный race есть, визуально не снят.
- «Второй экземпляр не активирует окно» — QLocalServer существует, live не
  проверялся.
- FreeLLMAPI 400/429 — upstream routing, не адаптер.

### Проверки, которые НЕ выполнялись

- Live microphone/STT/TTS и аудируемый TTS.
- Полная GUI-автоматизация, tray exit, установка/обновление installer.
- Live provider outage/disconnect, WS disconnect.
- Clean install/upgrade и frozen GUI end-to-end.

### Следующий шаг

Согласовать план Phase 4.1–4.5 из
[`JARVIS_ACCEPTANCE_REPORT.md`](JARVIS_ACCEPTANCE_REPORT.md), затем начать с
Phase 4.1 (data safety) и Phase 4.2 (voice/chat integration) с regression test
после каждого исправления. Требуется отдельное разрешение на commit/push,
rebuild/install, live mic/TTS и restart backend на `:8000`.
