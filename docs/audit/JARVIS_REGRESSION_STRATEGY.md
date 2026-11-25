# JARVIS — Regression Protection Strategy

Дата: 2026-11-22  
Статус: **PROPOSED + BASELINE COMMANDS VERIFIED**  
Цель: не допускать ситуации «тесты зелёные, пользовательский сценарий сломан».

## 1. Обязательные проверки перед любым изменением

```powershell
# 1. Состояние дерева (не трогать чужие изменения)
git status --short --branch
git diff --check

# 2. Тот же интерпретатор, что у продукта
backend\jarvis_env\Scripts\python.exe -m compileall -q backend frontend core

# 3. Backend
$env:PYTHONPATH = "backend"
backend\jarvis_env\Scripts\python.exe -m unittest discover -s backend/tests -p "test_*.py" -v

# 4. Frontend (обязателен PYTHONPATH + top-level)
$env:PYTHONPATH = ".;frontend"
backend\jarvis_env\Scripts\python.exe -m unittest discover -s frontend/tests -t . -p "test_*.py" -v
```

**Baseline 2026-11-22:**

| Проверка | Результат |
|---|---|
| Backend suite | **282 OK (2 skipped: symlink/WinError 1314)**, ~61 s (после Phase 3.1) |
| Frontend suite | **209 OK**, ~8 s (ordered; baseline 200). Default discovery может дать AUDIT-015/026 AV — см. `PHASE_3_1_REPORT.md` |
| Frontend без PYTHONPATH | **FAILED (errors=11)**, `No module named 'app'` |
| compileall | **FAIL**: `knowledge3/generate_audio_cards.py:76`, `generate_programming_audio.py:34` (IndentationError), vendor mediapipe test |
| Live backend | PID 7776, Python **3.14.2**, `:8000`, health 200 |
| Chat DB | 42 sessions / 124 messages, WAL, integrity ok |

`compileall` FAIL — известный pre-existing долг (AUDIT-034); нельзя выдавать его
за PASS и нельзя «исправлять» отключением проверки.

## 2. Изоляция тестов и данных

- Все destructive/DB-тесты — только `TemporaryDirectory`/`JARVIS_DATA_HOME`/
  отдельный `JARVIS_CONFIG_HOME`/отдельный порт (`JARVIS_API_PORT=807x`).
- Реальная БД `backend/data/jarvis_state.sqlite3` и реальный `:8000` не
  используются для write-тестов. Процесс на 8000 не останавливать.
- Перед любым тестом restore/backup:
  1. `PRAGMA integrity_check` на копии;
  2. SHA-256 исходников;
  3. restore в отдельный каталог;
  4. проверка pinned/self-learning/истории.
- QSettings-тесты — только с временным `QSettings`-файлом/registry scope, не
  `HKCU\Software\Jarvis` пользователя. Перед live-тестом — export/restore.

## 3. Уровни тестов (целевая система)

| Уровень | Инструмент | Обязательное покрытие |
|---|---|---|
| Unit | `unittest`, temp dirs | ChatStore, voice routing, provider adapters, config paths |
| Integration | FastAPI `TestClient`/uvicorn на temp data | `/chat` end-to-end, sessions, history, cancel, voice session |
| API contract | OpenAPI snapshot + payload tests | request/response/status codes; no dead endpoints |
| DB | temp SQLite/WAL | schema migration, integrity, concurrent access |
| Frontend | PySide6 probes, QTest | controller state, signals, no source-text-only |
| GUI | QWebEngine DOM assertions | render order, scroll, placeholder replacement, voice overlay |
| Provider mock | local HTTP server | 400/401/403/429/500, malformed, empty, timeout, disconnect, recovery |
| Voice | mock STT/TTS + bounded live smoke | turn persistence, session stop/switch, repeated utterance |
| Regression | named test per AUDIT-ID | каждый P0/P1 имеет тест |
| Frozen | isolated `LOCALAPPDATA`, test port | build id, routes, chat/voice, paths |
| Installer | clean install + upgrade | data/.env preservation, no source data leak |
| Restore | isolated restore dir | zip validation, integrity, pinned/history |

## 4. Definition of Done (для каждого исправления)

1. Первопричина установлена и записана в `JARVIS_DEFECT_REGISTER.md`.
2. Исправление — в правильном слое (не UI-обход backend-дефекта).
3. Добавлен regression test, который **падает на старом коде** и проходит на
   новом.
4. Пройдены: затронутый модуль, его потребители, backend/frontend suites.
5. Проверен реальный пользовательский сценарий (не только unit).
6. Проверены данные: миграция/backup/restore/integrity.
7. Обновлены architecture/inventory/changelog/defect register.
8. Приложены доказательства: команда, лог, counts, скриншот/DB query.
9. Нет новых source-text тестов вместо behavioral.
10. Нет отключённых/пропущенных тестов без явного documented reason.

## 5. Regression Checklist перед завершением

- [ ] Затронутый модуль и все его импорты/потребители проверены.
- [ ] Публичный API/схема/событие: все потребители обновлены.
- [ ] ChatStore: user/assistant обе стороны, chat_id, source, restart.
- [ ] Voice: session start/stop/switch, ChatStore, UI polling, mic state.
- [ ] Provider: success/4xx/5xx/timeout/malformed/empty/disconnect/recovery.
- [ ] UI: отправка во время генерации, переключение чата, streaming, scroll.
- [ ] Backup/restore: WAL, integrity, config/QSettings, staging cleanup.
- [ ] Frozen: build id, path resolution, isolated data.
- [ ] `git diff --check`; в diff нет `.env`/SQLite/секретов/логов.
- [ ] Логи без новых unhandled exception/RuntimeError.

## 6. Regression tests по дефектам

| AUDIT | Обязательный тест |
|---|---|
| 001 | `test_handle_transcript_command_persists_both_sides`; `test_repeated_utterance_persists_twice`; `test_session_stop_mid_turn` |
| 002 | `test_backup_wal_includes_uncheckpointed_rows` + integrity |
| 003 | `test_restore_rejects_truncated_and_traversal_zip` |
| 004 | `test_mixed_source_context_contains_both` |
| 005 | `test_open_chat_starts_polling` |
| 006 | `test_sidebar_voice_stops_on_chat_switch` |
| 007 | `test_provider_failure_not_cached_and_recovers` |
| 008 | `test_chat_terminal_event_on_agent_failure` |
| 009 | `test_chat_deadline_below_client_timeout` |
| 010 | `test_in_flight_send_preserves_draft` |
| 011 | `test_toggle_voice_from_composer_starts_thread` (mock worker) |
| 012 | `test_health_reports_build_id`; `test_launcher_rejects_mismatched_build` |
| 013 | `test_bridge_download_attachment_calls_media_probe` |
| 014 | `test_voice_state_single_source` |
| 016 | JS: `test_stream_completion_replaces_placeholder_in_place` |
| 017 | `test_stale_completion_does_not_touch_new_placeholder` |
| 018 | `test_old_dictation_finished_ignored` |
| 019 | `test_account_migration_copies_dpapi` |
| 020 | `test_config_home_env_loaded_on_restart` |
| 021 | `test_backup_removes_staging_dir` |
| 022 | `test_backup_includes_loaded_env_and_qsettings_export` |
| 023 | `test_health_probe_does_not_duplicate_backend` |
| 024 | `test_exit_stops_backend_without_orphan` |
| 025 | `test_migration_missing_column_fails_explicitly` |
| 027 | `test_stream_error_object_is_failure`; `test_empty_stream_is_failure` |
| 028 | `test_429_retry_after`; `test_error_body_preserved` |

## 7. Обязательные сквозные сценарии

### A — обычный чат

Создать чат → отправить → streaming → переключить чат → вернуться → restart.
Критерий: user+assistant, отдельные истории, после restart всё на месте.
Текущий статус: **PARTIAL** (API PASS исторически; GUI/streaming/restart — не
пересчитаны).

### B — пять чатов

Создать 5 подряд → уникальные `chat_id` → сообщение в каждый → переключение →
независимость. Текущий статус: **PARTIAL** (исторический frozen API 5/5;
текущий UI — NOT TESTED).

### C — голос

Mic → запись → распознавание → отправка → ответ → обе стороны в ChatStore;
повторить через Voice Chat. Текущий статус: **FAIL/BLOCKED** (AUDIT-001/005/011;
live mic not run).

### D — провайдеры

Успех, timeout, 400/401/403/429/500, malformed JSON, empty, disconnect,
reconnect. Текущий статус: **PARTIAL** (исторически UI 400/401/403/429/500/
malformed/empty PASS; timeout partial; disconnect/recovery NOT TESTED; cached
stub — AUDIT-007).

### E — backup/restore

Создать данные → backup → закрыть → restore в изоляции → integrity + pinned +
история. Текущий статус: **FAIL** (WAL/no restore/AUDIT-002/003).

### F — GUI lifecycle

Открыть/закрыть окна, вкладки, настройки, генерация, tray, exit. Текущий
статус: **PARTIAL** (frontend suite 200 OK; live tray exit/backend stop NOT
TESTED; historical 0xC0000005).

## 8. CI/quality gates

1. `compileall` — только tracked runtime-файлы; генераторы/vendor исключить или
   исправить.
2. Backend suite + frontend suite + JS/GUI smoke — обязательны.
3. Provider mock suite — обязательна для изменений LLM.
4. Backup/restore suite — обязательна для изменений storage.
5. Frozen build gate: build id + `/health` + isolated install.
6. Diff gate: no `.env`, `*.sqlite3`, `*.zip`, secrets, logs.
7. Evidence gate: отчёт содержит команду/лог/counts, иначе статус NOT TESTED.

## 9. Правила честности

- PASS только для проверки, выполненной в текущем run.
- Historical PASS помечать датой и не переносить в текущий.
- Unit PASS ≠ пользовательский сценарий PASS.
- Отсутствие ошибки в логе ≠ доказательство корректности.
- Не отключать тесты и не заменять реализацию заглушкой ради зелёного прогона.
- Любой «временный» fallback должен логировать причину и иметь тест.
