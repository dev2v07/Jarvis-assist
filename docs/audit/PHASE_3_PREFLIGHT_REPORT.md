# JARVIS — Phase 3.0 Preflight Report

Дата: 2026-11-22, 03:20–03:35 MSK  
Этап: **Phase 3.0 — Preflight & Change Map**  
Статус: **COMPLETE — CODE NOT CHANGED**  
Base: `master`, HEAD `a3608c818968a25aa9d25fd0d578ab6806db6e91`  
Предыдущие отчёты: `JARVIS_FULL_RECOVERY_BACKUP_REPORT.md`,
`JARVIS_CLEANUP_EXECUTION_REPORT.md`, `JARVIS_DEFECT_REGISTER.md`.

**Код не изменялся. Commit/push не выполнялись. Пользовательские данные,
QSettings, `.env`, DPAPI, БД и работающие процессы не изменялись.**

## 1. Preflight

### 1.1 Git

| Параметр | Значение |
|---|---|
| Branch | `master` |
| HEAD | `a3608c818968a25aa9d25fd0d578ab6806db6e91` |
| Ahead | 6 |
| Staged | 0 |
| Stash | пуст |
| Modified | 6 files |
| Diff | 107 insertions, 1 deletion |
| Untracked | 4 logical entries (`1`, test, AR-DEV doc, `docs/audit/`) |
| `git diff --check` | замечаний нет (только LF/CRLF warnings) |

Состояние совпадает с исходным аудитом; чужие изменения сохранены.

### 1.2 Процессы и порты

- Backend: **PID 7776**, `C:\Python314\python.exe backend\main.py`,
  `:8000`, Python **3.14.2**. Не остановлен.
- Установленный UI: **PID 48424** (`JarvisAssistant.exe`). Не остановлен.
- Давние frontend-тестовые процессы: **PIDs 37928, 29984** (с 21.11.2026
  03:24) всё ещё работают. Не остановлены, не удалены.
- Прочие `cmd`/PowerShell/Python процессы от старых сессий также не
  останавливались.
- `JarvisBackend.exe` отдельно не запущен.
- `handle.exe` отсутствует; полный список handles не enumerable. SQLite
  читался в `mode=ro&immutable=1`; sidecars не изменялись.

### 1.3 Данные

| Объект | Факт |
|---|---|
| `backend/data/jarvis_state.sqlite3` | 155 648 B, **42 sessions / 124 messages / 4 pinned**, integrity **ok** |
| Chat modes | GAME 12, SELF_LEARNING 1 |
| `backend/data/jarvis.sqlite3` | 40 960 B, integrity ok |
| Repo account DB | 40 960 B, 6 tables, integrity ok |
| LocalAppData account DB | 40 960 B, 6 tables, integrity ok |
| `data/filesystem_index.db` | 4 460 544 B, 1 table, integrity ok |
| `credentials.dpapi` (repo) | 390 B; LocalAppData credential отсутствует |
| Config `.env` / `dev.env` | 853 B / 442 B; только presence/hashes |
| QSettings | `HKCU\Software\Jarvis` существует; не изменялся |
| Sidecars | `jarvis_state.sqlite3-shm` 32 768 B; `filesystem_index.db-shm` 32 768 B; не удалялись |

### 1.4 Backup / B1–B6

- PASS-backup `backups/JARVIS_FULL_RECOVERY_20261122_024943` существует;
  `MANIFEST.json` SHA-256 **`A0F7D7AF...`** совпадает с `MANIFEST.sha256`.
- B1–B6 существуют; размеры не уменьшились:
  B1 11 969.4 MiB, B2 5 962.2, B3 988.6, B4 4 297.0, B5 7 919.2,
  B6 988.5.
- Свободно на C: **70.67 GB**.
- Никаких cleanup-действий в Phase 3.0 не выполнялось.

### 1.5 Baseline tests (current run)

| Проверка | Команда | Результат |
|---|---|---|
| Backend | `PYTHONPATH=backend python -m unittest discover -s backend/tests` | **268 OK (2 skipped)**, 60.2 s |
| Frontend | `PYTHONPATH='.;frontend' ... -s frontend/tests -t .` | **200 OK**, 8.3 s |
| compileall | `python -m compileall -q backend frontend core` | **FAIL**: `knowledge3/generate_audio_cards.py:76`, `generate_programming_audio.py:34`, vendor mediapipe test |
| Tracked py_compile | 350 tracked Python files | **2 BAD** — те же два generator'а |
| DB integrity | read-only `immutable=1` | all **ok** |
| Endpoint baseline | audit result | 92 operations; 26 frontend calls; 0 unmatched (historical) |

`compileall` FAIL — известный pre-existing дефект AUDIT-034; в Phase 3.1 не
исправляется, чтобы не смешивать подсистемы.

### 1.6 SHA-256 baseline (important)

| Файл | SHA-256 |
|---|---|
| `backend/services/voice_runtime.py` | `337494377F9626E6E1E78089C3A270213510CAA8184D97298E5ACC53A21625FF` |
| `backend/services/chat_store.py` | `382A6F5C411C5FC8DCC704561D01E70C47DD9090AE1F86385025B19B4F47D1B8` |
| `backend/api/routers/chat.py` | `F41060570DD991B3F72284BB2497CA507356942C6206690BAAFB42598182073B` |
| `backend/services/llm_service.py` | `E7DB89F1FD04E7D91844FDC68FDB9E0B36A75B8442DDF8B09DECC44889552D75` |
| `backend/services/provider_adapters.py` | `68DFD8F4EB5853231ED2EC70C7F1673E812FA0974F44E1B7A5482854AD1B65FA` |
| `backend/utils/tooling.py` | `0FCA710A362CD7C68C60A895077453B3D69ACEF9B9830A25B4DEFBCAD627C644` |
| `backend/config.py` | `1691D1187EB86BDCD601AC5DCF0CA907775A38302806D95DE7E2BE2F36084300` |
| `frontend/features/voice/controller.py` | `6875CE502D368F4DAF3E40B2AEE263EC62D6152049F65696FAD888F341F2E6EB` |
| `frontend/features/chat/controller.py` | `820ECE270E4B69868780D91E1D148CA11639335E77CD356F0DEEB493E1F48ACA` |
| `frontend/features/chat/sessions.py` | `CAB9B0B8651B3331134E5290E5CFB4D8BE7BA54B4F17E269A821025850BAFBCE` |
| `frontend/features/chat/bridge.py` | `7F10B593F9C1BFE601164324540F30CA5A73DED636EBA9465901A0F40C1E8744` |
| `frontend/chat_composer.py` | `0AD70FFA3F35676B9B593222BC934F6C1EBFA816855D2B4BC10E90AD09AB397D` |
| `frontend/assets/CHAT/chat.html` | `15BB458FF389C2BBB784F50EB6077437F558CE790129CDB93D674067ACB66482` |
| `backend/data/jarvis_state.sqlite3` | `5DEEEADC652759EDBDE621CBD874A1BF1FCFEB58EC9B459561BAE1A28F9B1638` |
| Repo account DB | `3BBF0ABA39FE8A87FB50202A9892B5EA2B32A1A3046A94E52E8DBD332AADBCA7` |
| Repo `credentials.dpapi` | `911A966CF5FCBB78A166FF2B6492ED8315CBE41A82802C24041FB0D7E74CF83E` |
| LocalAppData account DB | `5586F9AC74EFCC1459534DE1B18F7EBBF1E15AAF47FF521B1DC6E284B45127B4` |
| `backend/config/.env` | `A7C5008C33247CE5F8FFF7E8C36BC307114C5A472D9C4751529007C442262D5F` |
| `backend/dev.env` | `8B002013FB1D45CEE88E6936A199F2FB2442795230BBBAFEDEE874824B5DFEC7` |
| PASS-backup manifest | `A0F7D7AF7FD5210DBF96A3BA319D90ECEAE502EC3BEF1338B8FB05B1AB5B1850` |

## 2. Незакоммиченные изменения (user-owned; preserve)

### 2.1 Modified

| Файл | Diff | Назначение | Связанный AUDIT |
|---|---:|---|---|
| `backend/agents/backup_agent.py` | +4 | добавляет `CONFIG_HOME` в backup sources | AUDIT-022 (PARTIAL) |
| `frontend/features/navigation/controller.py` | +18 | `on_menu_item_clicked` + 0.5 s guard | AUDIT-030 (POTENTIAL) |
| `frontend/features/voice/controller.py` | +23/-1 | `sys`/`Path`, `_dictation_model_path`, trace | AUDIT-011 (PARTIAL) |
| `frontend/jarvis_ui.py` | +1 | подключает `itemClicked` | AUDIT-030 |
| `frontend/tests/test_chat_flow.py` | +49 | тесты repeated New Chat click | AUDIT-030 |
| `frontend/tests/test_voice_input.py` | +13 | path resolver tests | AUDIT-011 |

### 2.2 Untracked

- `1` — диагностический файл (168 B), не source.
- `backend/tests/test_backup_agent_config.py` — source-text тест CONFIG_HOME.
- `docs/architecture/audits/AR_DEV_01_3_FINAL_ACCEPTANCE_REPORT.md` — prior acceptance.
- `docs/audit/` — 13 audit/preflight документов.

### 2.3 Что уже исправлено/смягчено

| AUDIT | Фактическое состояние | Строгий статус |
|---|---|---|
| AUDIT-011 | path-fix присутствует в worktree и installed; HEAD всё ещё `Path(BASE_DIR)`; поведенческого теста запуска dictation нет | **PARTIAL**, не FIXED |
| AUDIT-022 | `CONFIG_HOME` включён в backup worktree/installed; `dev.env` и QSettings по-прежнему не входят | **PARTIAL** |
| AUDIT-030 | time-guard/itemClicked присутствуют; первопричина и побочные эффекты не доказаны | **POTENTIAL** |
| AUDIT-035 | корректная команда описана в `JARVIS_REGRESSION_STRATEGY.md`; root/CI docs не обновлены | **PARTIAL** |
| AUDIT-042 | false positive; installed `backend/`/`frontend/` содержат assets | **WITHDRAWN** |

**Ни один AUDIT-ID не получает FIXED по Definition of Done без поведенческого
теста и регрессионного прогона.** AUDIT-011 не переписывать заново; сохранить
существующий фикс и добавить проверку.

## 3. Актуальная матрица AUDIT-ID

Статусы Phase 3.0: `PRESENT`, `PARTIAL`, `POTENTIAL`, `WITHDRAWN`.
`FIXED` намеренно отсутствует: ни один дефект не подтверждён полным
поведенческим тестом + регрессией.

| ID | P | Статус | Phase | Комментарий |
|---|---|---|---|---|
| 001 | P0 | PRESENT | 3.1 | Voice persistence branches |
| 002 | P1 | PRESENT | 3.2 | WAL-safe backup |
| 003 | P1 | PRESENT | 3.2 | Restore absent |
| 004 | P1 | PRESENT | 3.1 | source context split |
| 005 | P1 | PRESENT | 3.1 | polling only new chat |
| 006 | P1 | PRESENT | 3.1 | voice session chat binding |
| 007 | P1 | PRESENT | 3.3 | provider error cached as stub |
| 008 | P1 | PRESENT | 3.3 | terminal event/future |
| 009 | P1 | PRESENT | 3.3 | retry budget |
| 010 | P1 | PRESENT | 3.4 | in-flight text loss |
| 011 | P1 | PARTIAL | 3.5 | worktree/installed fix; HEAD broken; test gap |
| 012 | P1 | PRESENT | 3.5 | frozen provenance/build id |
| 013 | P1 | PRESENT | 3.4 | bridge AttributeError |
| 014 | P1 | PRESENT | 3.1 | voice state duplication |
| 015 | P1 | POTENTIAL | 3.6 | 0xC0000005 not reproduced |
| 016 | P2 | POTENTIAL | 3.4 | streaming DOM/scroll race |
| 017 | P2 | POTENTIAL | 3.4 | placeholder ownership race |
| 018 | P2 | PRESENT | 3.1 | dictation finished race |
| 019 | P2 | PRESENT | 3.2 | account DB/DPAPI |
| 020 | P2 | PRESENT | 3.5 | CONFIG_HOME env loading |
| 021 | P2 | PRESENT | 3.6 | staging lifecycle |
| 022 | P2 | PARTIAL | 3.2 | CONFIG_HOME included; env/QSettings gap |
| 023 | P2 | PRESENT | 3.4 | health probe/second backend |
| 024 | P2 | PRESENT | 3.4 | terminate-only child |
| 025 | P2 | PRESENT | 3.2 | schema version/migrations |
| 026 | P2 | PRESENT | 3.4 | blocking GUI/timers/trace |
| 027 | P2 | PRESENT | 3.3 | empty/error stream |
| 028 | P2 | PRESENT | 3.3 | 429/error body |
| 029 | P2 | PRESENT | 3.5 | Google OAuth frozen config |
| 030 | P2 | POTENTIAL | 3.4 | time-guard root cause not proven |
| 031 | P2 | POTENTIAL | 3.6 | GAME tabs/Trainer not live-tested |
| 032 | P2 | PRESENT | 3.1 | voice recents/unread |
| 033 | P3 | PRESENT | 3.6 | unused modules |
| 034 | P3 | PRESENT | 3.6 | compileall generators |
| 035 | P3 | PARTIAL | 3.6 | PYTHONPATH documented in audit strategy only |
| 036 | P3 | PRESENT | 3.6 | source-text tests |
| 037 | P3 | PRESENT | 3.6 | dual message APIs |
| 038 | P3 | PRESENT | 3.6 | four FileSystemService instances |
| 039 | P3 | PRESENT | 3.6 | docs drift |
| 040 | P3 | PRESENT | 3.6 | WS cursor ring |
| 041 | P3 | PRESENT | 3.6 | metrics/route mismatch |
| 042 | P3 | WITHDRAWN | — | false positive; do not fix |

**Итог:** 33 PRESENT, 3 PARTIAL, 5 POTENTIAL, 1 WITHDRAWN = 42 IDs
(41 valid + AUDIT-042 withdrawn).

## 4. Phase 3.1 scope and dependencies

### 4.1 Дефекты

AUDIT-001 (P0), AUDIT-004, AUDIT-005, AUDIT-006, AUDIT-014, AUDIT-032,
AUDIT-018 (P2). AUDIT-030 belongs to 3.4 and is only studied, not changed here.

### 4.2 Ключевая зависимость: schema

`chat_messages` не содержит `turn_id` и `status`:
`id, chat_id, role, content, attachments_json, reply_to, source, created_at`
(`chat_store.py:84-93`). `ChatStore.add_message` делает plain INSERT.

Поэтому Phase 3.1 не может добавить persisted `turn status` без миграции,
которая принадлежит AUDIT-025 / Phase 3.2. Предлагаемый минимальный контракт:

- генерировать `turn_id` на каждый voice turn (уже есть `_current_turn_id`);
- использовать детерминированные `message_id` вида
  `voice:<turn_id>:user` / `voice:<turn_id>:assistant`;
- добавить идемпотентный helper в `ChatStore`, который при повторном
  `message_id` возвращает существующую строку, а не дубль;
- не сохранять partial assistant при ошибке/отмене;
- **не** добавлять `status` column в 3.1; статус interrupted turn
  документировать как ограничение и реализовать в 3.2 (schema version).

Это нужно подтвердить до кодирования, чтобы не смешивать 3.1 и 3.2.

### 4.3 Второй dependency: cached small-talk text

`SMALLTALK_WAVS` — только имена файлов (`smalltalk_how_1..3.wav`), текста
ответа нет. Для persisted assistant message нужен один из вариантов:

- A (предпочтительно): добавить/использовать каноническую текстовую карту
  для этих трёх WAV, согласованную с содержимым аудио;
- B: сохранять структурированный маркер `[voice playback: <file>]`
  (не выдавать его за естественный ответ);
- C: не сохранять assistant для cached smalltalk (нарушает AUDIT-001).

Нужно решение владельца, какой вариант допустим. Без него нельзя честно
закрыть AUDIT-001 для smalltalk.

### 4.4 Третий dependency: voice session switch model

При смене чата возможны:

- **stop** (рекомендуется): остановить voice session и показать сообщение;
- **rebind**: обновить `chat_id` активной сессии (сложнее, риск ответа
  в старый чат при in-flight LLM).

В 3.1 предлагается stop; выбор зафиксировать до кодирования.

## 5. Planned Phase 3.1 files

| Файл | Планируемое изменение | AUDIT |
|---|---|---|
| `backend/services/voice_runtime.py` | central turn persistence, early handlers, smalltalk, context reload, assistant finalization | 001,004,018,032 |
| `backend/services/chat_store.py` | idempotent message-id helper; no schema change in 3.1 | 001 |
| `backend/services/voice_session_manager.py` | expose/validate active chat binding; stop semantics if needed | 006,014 |
| `backend/api/routers/chat.py` | remove `source="chat"` context filter | 004 |
| `backend/api/routers/voice.py` | only if stop/rebind contract changes | 006 |
| `frontend/features/voice/controller.py` | stop/rebind on switch, single voice-state source, dictation identity; preserve existing path fix | 006,014,018 |
| `frontend/features/chat/controller.py` | shared activity/unread helper; polling entry | 005,032 |
| `frontend/features/chat/sessions.py` | start polling on existing-chat open; activity | 005,032 |
| `frontend/chat_composer.py` | single source for voice-chat UI state; avoid mic desync | 014 |
| `frontend/assets/CHAT/chat.html` | only if polling lifecycle needs JS change | 005 |

Не планируется менять `frontend/features/navigation/controller.py` в 3.1;
AUDIT-030 остаётся в 3.4 и только исследуется.

## 6. Test plan

### 6.1 Baseline

- Backend: **268 OK (2 skipped)**, 60.2 s.
- Frontend: **200 OK**, 8.3 s (correct invocation).
- `compileall`: 2 tracked generator failures — known AUDIT-034, not changed in 3.1.

### 6.2 New/updated tests for 3.1

| Test | Type | Scenario |
|---|---|---|
| `test_voice_turn_persistence.py` | backend unit/integration | command, smalltalk, early handler, error, cancel, repeat callback, restart |
| `test_voice_context_unified.py` | backend | text+voice mixed history; cache invalidation |
| `test_chat_context_unified.py` | backend | `/chat` context includes voice rows; no duplicate |
| `test_chat_store.py` (update) | backend | idempotent message-id insert; repeated same text = two turns |
| `test_voice_runtime_isolated.py` (update) | backend | drive `_handle_transcript`, not only `_persist_*` |
| `test_voice_session_binding.py` | frontend probe | sidebar/composer start, chat switch, stop/rebind |
| `test_voice_state_single_source.py` | frontend probe | mic/headphones/active state consistency |
| `test_chat_polling_lifecycle.py` | frontend probe | open existing chat → `startPolling`; no duplicate loops |
| `test_dictation_worker_identity.py` | frontend probe | old `finished` does not clear new worker |
| `test_chat_flow.py` (update) | frontend | recents/unread/activity after voice turn |

Tests use `TemporaryDirectory` / mock ChatStore / mock providers / no live mic,
no live TTS, no live user DB, no paid providers.

### 6.3 Regression after 3.1

1. Targeted new tests.
2. Full backend suite.
3. Full frontend suite correct command.
4. `git diff --check`; verify no unexpected user data/SQLite mtime changes.
5. Hash key user DB/config before/after.
6. No changes to live backend/UI.

## 7. Risks / blockers

1. **Schema**: no `turn_id`/`status`; full interrupted-status contract requires
   Phase 3.2 migration. Proposed minimal 3.1 approach must be approved.
2. **Smalltalk text**: no textual response mapping; needs decision (§4.3).
3. **Voice switch model**: stop vs rebind; proposed stop.
4. **Early command handlers**: some return before any assistant text; persistence
   must capture actual feedback only, never invent text.
5. **Context filter removal** changes prompt/history size; regression tests
   needed for token/limits and no duplicates.
6. **Polling** can duplicate rows/loops; need one owner and JS lifecycle test.
7. **Voice state unification** touches an already modified file
   (`frontend/features/voice/controller.py`); preserve uncommitted path fix and
   do not revert.
8. **Stale frontend test processes** PIDs 37928/29984 may interfere with GUI
   probes; do not stop without permission.
9. **compileall** known fail; not part of 3.1.
10. **Active backend/UI** and sidecars; no stop/delete.
11. **No live mic/TTS** in 3.1 tests; runtime acceptance remains manual/blocked.
12. **AUDIT-030 guard** not changed in 3.1; Phase 3.4.

## 8. Data/process preservation

- Live chat DB: hash `5DEE...`, 42/124/4, integrity ok; not written.
- Account DBs integrity ok; credentials untouched.
- `.env`/`dev.env` hashes recorded; not modified.
- QSettings untouched.
- PASS-backup manifest `A0F7...`; B1–B6 present.
- Backend PID 7776 and UI PID 48424 not stopped.
- Sidecars not deleted.
- No cleanup in Phase 3.0.
- Free 70.67 GB.

## 9. Proposed Phase 3.1 execution order (after approval)

1. Add tests first (red) for persistence/context/polling/state/dictation.
2. Implement idempotent message-id helper + central voice turn wrapper.
3. Persist user before dispatch; persist assistant only on successful/terminal
   response; no partial/error stub; deterministic IDs.
4. Unify context: remove source filters in chat/voice; reload voice context
   after turns; preserve `source` metadata.
5. Start polling for existing chats; one loop per chat.
6. Stop voice session on chat switch (or rebind per decision); sync all UI state.
7. Shared activity/unread helper; dictation identity check.
8. Run targeted + full suites; hashes; report; stop at **CP1**.

## 10. Required confirmation

Before any Phase 3.1 code change, confirm:

1. **Schema approach**: approved minimal deterministic `message_id` + no status
   column in 3.1; full status in 3.2? (recommended: yes)
2. **Smalltalk**: A — canonical text map (recommended) / B — structured marker /
   C — no assistant row (not recommended).
3. **Chat switch**: stop voice session (recommended) / rebind.
4. **Scope**: only Phase 3.1; no code changes to other phases; no commit/build.

**Останавливаюсь на CP0. Код не изменён до подтверждения.**
