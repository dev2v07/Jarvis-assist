# JARVIS — Phase 3.1 Supplemental Audit

Дата: 2026-11-22, 18:26–18:40 MSK  
Режим: **read-only audit**  
Код, пользовательские данные, настройки, БД, конфигурация, процессы не
изменялись. Commit/push/build/install/stop/restart не выполнялись.

**Итоговый вердикт: HOLD.**

Причины HOLD: (1) незапланированное изменение
`frontend/features/navigation/controller.py`; (2) статусы FIXED для 7 ID не
подтверждены реальными интеграционными проверками — все переведены в PARTIAL;
(3) default frontend discovery падает с access violation; (4) внешнее
завершение backend PID 7776 / UI PID 48424 не объяснено доступными логами.

## 1. Git-аудит

### 1.1 Состояние

| Параметр | Значение |
|---|---|
| Branch | `master` |
| HEAD | `a3608c818968a25aa9d25fd0d578ab6806db6e91` |
| Ahead / behind | **0 behind / 6 ahead** (`origin/master...HEAD`) |
| Staged | 0 |
| Stash | пуст |
| Modified | 14 tracked files |
| Deleted | **0** |
| Untracked | 5 loose files + `docs/audit/` directory (18 files; see §1.3) |
| `git diff --check` | **PASS**, output empty |
| Diffstat | 591 insertions, 74 deletions |

### 1.2 `git status --short`

```text
 M backend/agents/backup_agent.py
 M backend/api/routers/chat.py
 M backend/services/chat_store.py
 M backend/services/voice_runtime.py
 M backend/tests/test_voice_status_fresh_turn.py
 M frontend/features/chat/controller.py
 M frontend/features/navigation/controller.py
 M frontend/features/voice/controller.py
 M frontend/jarvis_ui.py
 M frontend/tests/test_assistant_toggle_contract.py
 M frontend/tests/test_chat_flow.py
 M frontend/tests/test_chat_session_integrity.py
 M frontend/tests/test_ui_shell_contract.py
 M frontend/tests/test_voice_input.py
?? 1
?? backend/tests/test_backup_agent_config.py
?? backend/tests/test_voice_persistence_phase31.py
?? docs/architecture/audits/AR_DEV_01_3_FINAL_ACCEPTANCE_REPORT.md
?? docs/audit/
?? frontend/tests/test_voice_phase31_contracts.py
```

### 1.3 Modified / added / deleted / untracked

**Modified (tracked):**

1. `backend/agents/backup_agent.py` — pre-existing user change.
2. `backend/api/routers/chat.py` — context source filter removed.
3. `backend/services/chat_store.py` — idempotent helper.
4. `backend/services/voice_runtime.py` — Phase 3.1 persistence/session logic.
5. `backend/tests/test_voice_status_fresh_turn.py` — queue contract updated.
6. `frontend/features/chat/controller.py` — polling/activity.
7. `frontend/features/navigation/controller.py` — stopPolling; **deviation**.
8. `frontend/features/voice/controller.py` — voice state/lifecycle.
9. `frontend/jarvis_ui.py` — `_last_voice_activity_turn`; `itemClicked`
   connection is a pre-existing user change.
10. `frontend/tests/test_assistant_toggle_contract.py` — expected call updated.
11. `frontend/tests/test_chat_flow.py` — pre-existing user tests.
12. `frontend/tests/test_chat_session_integrity.py` — probe binds new helper.
13. `frontend/tests/test_ui_shell_contract.py` — expected call updated.
14. `frontend/tests/test_voice_input.py` — pre-existing user tests.

**Added (staged):** none.

**Deleted:** none.

**Untracked:**

- `1`
- `backend/tests/test_backup_agent_config.py`
- `backend/tests/test_voice_persistence_phase31.py`
- `frontend/tests/test_voice_phase31_contracts.py`
- `docs/architecture/audits/AR_DEV_01_3_FINAL_ACCEPTANCE_REPORT.md`
- `docs/audit/` — 18 files:
  `JARVIS_ACCEPTANCE_REPORT.md`, `JARVIS_BACKUP_INVENTORY.md`,
  `JARVIS_CHANGELOG.md`, `JARVIS_CLEANUP_EXECUTION_REPORT.md`,
  `JARVIS_CLEANUP_RECOMMENDATIONS.md`, `JARVIS_DEFECT_REGISTER.md`,
  `JARVIS_DISK_INVENTORY.md`, `JARVIS_FULL_RECOVERY_BACKUP_REPORT.md`,
  `JARVIS_INSTALLER_INVENTORY.md`, `JARVIS_INTEGRATION_MAP.md`,
  `JARVIS_MODULE_INVENTORY.md`, `JARVIS_REGRESSION_STRATEGY.md`,
  `JARVIS_SYSTEM_ARCHITECTURE.md`, `PHASE_3_1_REPORT.md`,
  `PHASE_3_1_SUPPLEMENTAL_AUDIT.md`, `PHASE_3_1_WORKTREE.diff`,
  `PHASE_3_1_NEW_FILES.diff`, `PHASE_3_PREFLIGHT_REPORT.md`.

### 1.4 Diffstat

```text
 backend/agents/backup_agent.py                   |   4 +
 backend/api/routers/chat.py                      |   6 +-
 backend/services/chat_store.py                   |  41 +++
 backend/services/voice_runtime.py                | 327 ++++++++++++++++++++---
 backend/tests/test_voice_status_fresh_turn.py    |   4 +-
 frontend/features/chat/controller.py             |  28 ++
 frontend/features/navigation/controller.py       |  22 ++
 frontend/features/voice/controller.py            | 158 +++++++++--
 frontend/jarvis_ui.py                            |   2 +
 frontend/tests/test_assistant_toggle_contract.py |   5 +-
 frontend/tests/test_chat_flow.py                 |  49 ++++
 frontend/tests/test_chat_session_integrity.py    |   1 +
 frontend/tests/test_ui_shell_contract.py         |   5 +-
 frontend/tests/test_voice_input.py               |  13 +
 14 files changed, 591 insertions(+), 74 deletions(-)
```

**Full tracked diff:** [`PHASE_3_1_WORKTREE.diff`](PHASE_3_1_WORKTREE.diff)  
**Full diff of the two new test files:** [`PHASE_3_1_NEW_FILES.diff`](PHASE_3_1_NEW_FILES.diff)

The diff artifacts are read-only audit copies; they were not staged.

### 1.5 Сравнение с Phase 3.0 Preflight

Phase 3.0 had 6 modified files:
`backup_agent.py`, navigation controller, voice controller, `jarvis_ui.py`,
`test_chat_flow.py`, `test_voice_input.py`, plus untracked `1`,
`test_backup_agent_config.py`, AR-DEV report, `docs/audit/`.

Phase 3.1 added 8 tracked modifications:

- `backend/api/routers/chat.py`
- `backend/services/chat_store.py`
- `backend/services/voice_runtime.py`
- `backend/tests/test_voice_status_fresh_turn.py`
- `frontend/features/chat/controller.py`
- `frontend/tests/test_assistant_toggle_contract.py`
- `frontend/tests/test_chat_session_integrity.py`
- `frontend/tests/test_ui_shell_contract.py`

New untracked code/tests: `backend/tests/test_voice_persistence_phase31.py`,
`frontend/tests/test_voice_phase31_contracts.py`.

No file was deleted or reset. Pre-existing user changes remain present.

### 1.6 Navigation change — deviation

`frontend/features/navigation/controller.py` was **not** in the Phase 3.1
preflight file list. I changed it anyway to satisfy the “stop polling when
leaving the chat section” part of AUDIT-005:

```diff
         self._stop_voice_mode_for_navigation("смене раздела")
+        if row != 1 and hasattr(self, "chat_view"):
+            self.chat_view.page().runJavaScript(
+                "window.stopPolling && window.stopPolling();"
+            )
         if row == 1 and hasattr(self, "create_new_chat"):
```

This is an unapproved scope deviation. It is 4 added lines; no existing line
was deleted or replaced. The file’s other added lines (`import time`,
`_last_new_chat_row_change`, 0.5 s guard, `itemClicked`) are the pre-existing
AUDIT-030 user changes.

**AUDIT-030 guard proof (best available):**

```python
def on_menu_item_clicked(self, item):
    ...
    last = float(getattr(self, "_last_new_chat_row_change", 0.0) or 0.0)
    if time.monotonic() - last < 0.5:
        return
    self._last_new_chat_row_change = time.monotonic()
    self.create_new_chat()
```

The guard and its 0.5 s threshold are unchanged. The new stop-polling block is
outside `on_menu_item_clicked` and does not touch the guard. `git diff` shows
no deletion/modification line inside the guard. A cryptographic before/after
comparison is not possible because Phase 3.0 did not snapshot this uncommitted
file; the Git hunk and current source are the available evidence.

Because this file was changed outside the written plan, AUDIT-005 cannot be
accepted as FIXED without owner review of this deviation.

## 2. Polling implementation

### 2.1 Start on existing chat

`frontend/features/chat/controller.py`, `_apply_chat_history` (after
`loadMessages`):

```python
self.chat_view.page().runJavaScript(
    "window.loadMessages && window.loadMessages(" +
    json.dumps(messages, ensure_ascii=False) + ");"
)
# Existing chats need the same live updates as a newly created one.
# The JS side owns the single polling loop and stops the previous chat.
self.chat_view.page().runJavaScript(
    "window.startPolling && window.startPolling(" +
    json.dumps(chat_id) + ");"
)
```

This covers `select_chat_item`, `open_history_chat`, and deletion/fallback
history reloads because they all call `load_chat_history`.

### 2.2 Stop when leaving the chat section

`frontend/features/navigation/controller.py`, `on_menu_row_changed`:

```python
if row != 1 and hasattr(self, "chat_view"):
    self.chat_view.page().runJavaScript(
        "window.stopPolling && window.stopPolling();"
    )
```

Row 1 is New Chat; all other menu rows stop polling.

### 2.3 Prevention of parallel loops

`frontend/assets/CHAT/chat.html` (unchanged JS, already one owner):

```javascript
function startPolling(chatId, force = false) {
    if (polling && currentChatId === chatId) {
        ... optional forced kick ...
        return;
    }
    stopPolling();
    const token = pollingToken;
    polling = true;
    ...
    currentChatId = chatId;
    ...
}

function stopPolling() {
    polling = false;
    pollingToken += 1;
    clearPollingTimers();
    if (pollAbortController) pollAbortController.abort();
    ...
}
```

Same chat → early return; different chat → invalidate previous token/abort;
all timer callbacks check token/currentChatId. No second polling loop is
created for the same chat.

### 2.4 Correct chat switching

- `select_chat_item` / `open_history_chat`: stop voice, set
  `current_chat_id`, call `setCurrentChatId`, then `load_chat_history`.
- `_apply_chat_history` starts polling for the new id.
- `create_new_chat`: sets a draft id, calls `loadChatModel`, then explicitly
  calls `startPolling(current_chat_id)`; later history apply is a no-op for the
  same chat.

Actual files differ from the preflight list:

- Planned `frontend/features/chat/sessions.py` was **not** changed; its existing
  `load_chat_history` calls were sufficient.
- Planned `frontend/assets/CHAT/chat.html` was **not** changed; JS already had
  the token/stop guard.
- Actual start is in `frontend/features/chat/controller.py`;
  actual stop is in `frontend/features/navigation/controller.py` (unplanned).

**Limitation:** verification is a Python probe checking emitted JS calls, not a
real QWebEngine/DOM/polling integration test.

## 3. Voice session lifecycle

### 3.1 Correct chat_id binding

Backend `_handle_transcript` captures `chat_id` and `session_id` into
`_active_voice_turn`; `_persist_voice_user` / `_persist_voice_assistant` use
that captured identity. `_session_allows_persistence(chat_id, session_id)`
requires the active session to match both.

Tests:
- `test_early_handler_user_is_persisted_before_handler_runs` (real
  VoiceRuntime + real ChatStore; session chat-1).
- `test_conversation_queue_persists_user_before_worker`.

No real UI test binds a visible chat to a selected row.

### 3.2 Chat switch stops old session

`frontend/features/voice/controller.py`:

```python
def _stop_voice_chat_before_switch(self, next_chat_id):
    ...
    self._stop_voice_mode_for_navigation(
        "смене диалога", include_runtime=True
    )
```

`include_runtime=True` makes `jarvis_state` / `_voice_chat_id` part of active
detection, not only composer/overlay. `_stop_voice_mode_for_navigation` sends
`voice-session-stop`, sets pending guard, and reconciles UI after ack.

Tests:
- `test_runtime_active_chat_switch_stops_voice_session` (contract probe).
- `test_stop_for_navigation_closes_runtime_state_after_backend_ack` (contract
  probe with fake network operation).
- `test_stopped_session_cannot_append_assistant_to_old_chat` (backend behavior).

**Limitation:** no real click/chat switch, no real `/voice/session/stop`
request, no LLM in flight.

### 3.3 Old turn cannot write assistant into new chat

`_persist_voice_assistant` refuses when `_session_allows_persistence` fails:

```python
if not self._session_allows_persistence(chat_id, session_id):
    logger.info("voice.persistence.assistant.dropped_inactive_session")
    return False
```

Test: `test_stopped_session_cannot_append_assistant_to_old_chat` verifies old
chat gets only the user row after stop.

**Limitation:** test stops the old session; it does not create/select a new
chat and race an actual in-flight LLM response. Integration coverage needed.

### 3.4 Repeated transcript does not duplicate

- Deterministic ids `voice:<turn_id>:user/assistant`.
- `ChatStore.add_message_idempotent`.
- Test `test_repeated_callback_for_same_turn_is_idempotent` → 2 rows after two
  calls with same turn_id.
- Test `test_two_identical_user_texts_are_two_turns` → 4 rows for two turns.

This is a real in-process backend test; no UI.

### 3.5 Stopped turn does not persist unfinished answer

- Handler exception test: user row remains, no assistant, visible `_last_error`.
- Stopped-session test: no assistant.
- Async knowledge test persists only a completed answer.

**Limitation:** no actual generation cancellation test (no in-flight provider
response and cancel signal). Only exception/stop paths are covered.

### 3.6 Stale dictation worker

`_dictation_generation` increments per start; `finished` passes generation;
`_dictation_finished` ignores stale generation.

Test: `test_stale_dictation_finished_does_not_clear_new_worker` uses fake
worker/thread references and generation 1 vs 2.

**Limitation:** no real QThread lifecycle test.

### 3.7 Test classification

| Class | What exists | What is missing |
|---|---|---|
| Unit | ChatStore idempotency tests | — |
| In-process integration | VoiceRuntime + ChatStore behavior tests (14) | live microphone, actual session switch, real provider |
| Contract/probe | Frontend 9 tests; source-contract updates | real QWebEngine, real widgets/mic, real QThread |
| Real integration | **none** | all end-to-end desktop paths |

## 4. Re-review of AUDIT-ID statuses

**The seven previous FIXED statuses are withdrawn.** Under the strict rule
“FIXED = behavioral evidence + regression, not source/contract alone,” all
seven are **PARTIAL**:

| ID | Changed file/function | Confirming test | Scenario | Test limitation | Integration needed |
|---|---|---|---|---|---|
| **001** | `voice_runtime.py`: `_handle_transcript`, `_persist_voice_user/assistant`, `_finalize_voice_turn`; `chat_store.py`: `add_message_idempotent` | `test_voice_persistence_phase31.py` (14) | user before handler, assistant after answer, smalltalk, duplicates, repeated callback, exception, stop, restart, async answer | no live mic; no persisted turn-status; no actual cancellation; handlers mocked | yes: live voice turn + restart + stop |
| **004** | `voice_runtime._load_conversation_context`; `chat.py` context block | `test_shared_context_includes_text_and_voice`, `test_context_force_refresh...` | mixed text/voice rows, force refresh | `/chat` route not behavior-tested; direct ChatStore/runtime only | yes: real `/chat` with mixed history |
| **005** | `chat/controller._apply_chat_history`; `navigation/controller.on_menu_row_changed` | `test_existing_chat_starts_polling...`, `test_leaving_chat_section_stops_polling`, `test_new_chat_row...` | emitted start/stop JS | contract only; no QWebEngine/DOM; **unapproved nav change** | yes: real chat open/close/switch |
| **006** | `voice/controller._stop_voice_chat_before_switch`, `_stop_voice_mode_for_navigation`; backend `_session_allows_persistence` | `test_runtime_active_chat_switch...`, `test_stop_for_navigation...`, backend `test_stopped_session...` | runtime-active switch stops; old chat cannot append assistant | no real click/stop request/in-flight LLM | yes: real chat switch with active turn |
| **014** | `voice/controller._apply_voice_ui_state` | `test_voice_ui_state_reconciles...` | sidebar/composer/chat state | contract only; no real widgets/mic | yes: real sidebar + composer + mic |
| **018** | `voice/controller._dictation_generation`, `_dictation_finished` | `test_stale_dictation_finished...` | stale generation ignored | fake worker/thread; no real QThread | yes: two sequential real dictations |
| **032** | `voice/controller._track_voice_turn_activity`; `chat/controller._mark_chat_activity` | `test_voice_activity...` (2 tests) | recents once; unread for non-current | contract only; no real status poll/session list | yes: live voice turn + sidebar |

Existing statuses unchanged: **011, 022, 035 = PARTIAL**; **015, 016, 017,
030, 031 = POTENTIAL**; **042 = WITHDRAWN**.

Corrected totals:

- **FIXED: 0**
- **PARTIAL: 10** (`001,004,005,006,011,014,018,022,032,035`)
- **PRESENT: 26**
- **POTENTIAL: 5**
- **WITHDRAWN: 1**
- Total 42 (41 valid + 042).

This supersedes the Phase 3.1 report’s FIXED claims.

## 5. Unexpected process exit

### Evidence collected (read-only)

| Item | Result |
|---|---|
| Last OS boot | **22.11.2026 13:18:37**; no reboot in 14:38–14:59 |
| System log 14:30–15:10 | no 1074/6005/6006/6008/41 events |
| Application Error/WER 14:35–15:10 | only **Python 3.11 test processes** at 14:49:30–14:56:34 (`0xC0000005`/`0xC0000409`, Qt/pyside6/ucrtbase) |
| PID 7776 / 48424 in Application Error | **not found** |
| CrashDumps | only `python.exe` 3.11 dumps at 14:49–14:56; no Jarvis/3.14 dump |
| WER JarvisAssistant | no new JarvisAssistant WER report in window |
| Backend log | `backend/logs/jarvis_backend.log` last write **00:54:24**; no 14:38–14:59 shutdown entry |
| UI log | no `%LOCALAPPDATA%\Jarvis Assistant` log files found |
| Security 4689 | query unavailable/parameter error; no evidence obtained |

The five Python 3.11 crashes correspond to the frontend test runs, not to
backend PID 7776 (Python 3.14) or UI PID 48424 (`JarvisAssistant.exe`).

### Conclusion

**Причина завершения backend/UI не установлена.**  
There is no evidence of a system reboot, no Application Error for those PIDs,
and no matching crash dump. There is also no backend shutdown log entry. The
available evidence cannot distinguish a clean user/app close from an
unlogged termination. I did not issue any stop/kill/restart command.

This alone is enough to keep CP1 on HOLD until the owner confirms the process
state.

## 6. Data reconciliation

| Object | Phase 3.0 / Phase 3.1 start | Supplemental audit | Match |
|---|---|---|---|
| Chat DB SHA-256 | `5DEEEADC652759EDBDE621CBD874A1BF1FCFEB58EC9B459561BAE1A28F9B1638` | same | **YES** |
| Chat sessions/messages/pinned | 42 / 124 / 4 | 42 / 124 / 4 | **YES** |
| Chat integrity | ok | ok | **YES** |
| Repo account DB | `3BBF0ABA39FE8A87FB50202A9892B5EA2B32A1A3046A94E52E8DBD332AADBCA7` | same | **YES** |
| Repo `credentials.dpapi` | `911A966CF5FCBB78A166FF2B6492ED8315CBE41A82802C24041FB0D7E74CF83E` | same | **YES** |
| LocalAppData account DB | `5586F9AC74EFCC1459534DE1B18F7EBBF1E15AAF47FF521B1DC6E284B45127B4` | same | **YES** |
| `.env` | `A7C5008C33247CE5F8FFF7E8C36BC307114C5A472D9C4751529007C442262D5F` | same | **YES** |
| `dev.env` | `8B002013FB1D45CEE88E6936A199F2FB2442795230BBBAFEDEE874824B5DFEC7` | same | **YES** |
| PASS-backup manifest | `A0F7D7AF7FD5210DBF96A3BA319D90ECEAE502EC3BEF1338B8FB05B1AB5B1850` | same | **YES** |
| B1–B6 | present | present | **YES** |
| QSettings `HKCU\Software\Jarvis` | exists (no hash in Phase 3.0) | export SHA-256 `CA5F7D2137CE980FD777EC847DC91C69165C0A6939F1C320A7ABB5148A044331`, 11 500 B | **CANNOT PROVE** |

Sidecars `jarvis_state.sqlite3-shm` and `filesystem_index.db-shm`, present at
Phase 3.1 start, are now absent. This is consistent with the backend closing
cleanly; they were **not deleted by the agent**. Chat DB mtime remains
`22.11.2026 00:40:12`, so no new chat writes are indicated.

QSettings limitation: no Phase 3.0 registry export was captured; therefore
“unchanged” cannot be cryptographically proven. No agent code path wrote
QSettings during the audit.

## 7. Verdict

# HOLD

Reasons:

1. **Unapproved navigation change** (`frontend/features/navigation/controller.py`);
   AUDIT-005 needs owner review and a real polling integration test.
2. **No real integration tests** for the seven claimed fixes; all seven are
   reclassified to PARTIAL. The Phase 3.1 report’s FIXED count is withdrawn.
3. **Default frontend discovery crashes** with `0xC0000005`; 209 tests pass only
   when the provider module is ordered first. This is a regression-suite
   limitation, not a proven Phase 3.1 code failure.
4. **Backend/UI exit unexplained**; no reboot/crash evidence, no shutdown log.
5. **QSettings unchanged cannot be proven** because no baseline hash exists.

No code or data was changed by this audit. Phase 3.1 remains unaccepted; Phase
3.2 not started. The next action requires owner decision: accept the scope
deviation, require a code adjustment (without this auditor making it), or
provide a live integration environment.
