# JARVIS — Phase 3.1 Report (CP1)

Дата: 2026-11-22  
Этап: **Phase 3.1 — Voice Persistence & Chat Integrity**  
Base: `master`, HEAD `a3608c818968a25aa9d25fd0d578ab6806db6e91`  
Статус: **IMPLEMENTATION COMPLETE — CP1 HOLD (external backend/UI exit)**  
Код изменён; commit/push/rebuild/install/schema migration **не выполнялись**.

## 1. Scope

Разрешённые и исправленные AUDIT-ID:

- **AUDIT-001** — voice turn persistence.
- **AUDIT-004** — unified text/voice context.
- **AUDIT-005** — polling существующего чата.
- **AUDIT-006** — Voice Session binding при переключении чата.
- **AUDIT-014** — единый источник состояния Voice Chat.
- **AUDIT-032** — recents/unread после голосового turn.
- **AUDIT-018** — dictation worker identity race.

Другие подсистемы не изменялись.

## 2. Root causes и исправления

### AUDIT-001 — Voice turn persistence

**Причины:**

1. Ранние voice handlers (`_handle_dictation`, Telegram, close/open app, Windows
   tools) возвращались до `_persist_voice_user`.
2. Cached smalltalk не сохранял assistant.
3. Дедупликация `(chat_id, text)` подавляла два одинаковых сообщения.
4. Async conversation queue хранила только текст; turn identity терялась.
5. При остановке Voice Session in-flight ответ мог дописаться в старый чат.

**Исправление:**

- Единый `_handle_transcript` wrapper с `turn_id`, chat/session identity и
  `try/finally` finalizer.
- Пользовательский turn сохраняется **до** любого early handler.
- Детерминированные `message_id`:
  `voice:<turn_id>:user` и `voice:<turn_id>:assistant`.
- `ChatStore.add_message_idempotent()` — повторный callback не создаёт дубль;
  два разных turn с одинаковым текстом остаются двумя сообщениями.
- Smalltalk использует явный `SMALLTALK_TEXTS` mapping (см. §4).
- Sync-ветки сохраняют assistant из 실제 `_last_response`/feedback; async
  ветки передают `turn_id`, `chat_id` и `session_id`.
- Partial/error не сохраняется как успешный assistant; ошибка сохранения
  логируется и отражается в `_last_error`.
- Остановленная/заменённая сессия не может дописать assistant в старый чат.

**Остаточное ограничение:** в Phase 3.1 **не добавлялись** `turn_id`/`status`
колонки и schema migration. Persisted turn-status — Phase 3.2 / AUDIT-025,
как согласовано.

### AUDIT-004 — Unified context

**Причина:** `chat` context использовал `source="chat"`, voice context —
`source="voice"`; voice context cache возвращался early для того же chat_id.

**Исправление:**

- `backend/api/routers/chat.py`: контекст без source-фильтра.
- `VoiceRuntime._load_conversation_context(force=True)` перед каждым voice turn;
  без source-фильтра.
- `source` остаётся provenance-метаданными, но не скрывает сообщения другого
  режима.
- Text update в том же чате больше не скрывается кэшем.

### AUDIT-005 — Polling

**Причина:** polling запускался только при создании нового чата; открытие
существующего чата не запускало live updates.

**Исправление:**

- `_apply_chat_history()` вызывает `window.startPolling(chat_id)` после
  `loadMessages`.
- Уход с chat-раздела останавливает polling.
- JS `startPolling` сам останавливает предыдущий цикл и защищён от дубля для
  того же chat_id.

### AUDIT-006 — Voice Session binding

**Причина:** `_stop_voice_chat_before_switch` проверял только composer/overlay;
sidebar START оставлял backend Voice Session активной при смене чата.

**Исправление:**

- `_stop_voice_mode_for_navigation(..., include_runtime=True)` при chat switch.
- Sidebar runtime (jarvis_state / `_voice_chat_id`) теперь входит в active-check.
- Backend `_session_allows_persistence()` проверяет chat_id **и** session_id:
  после stop/replace старый turn не пишет assistant в предыдущий чат.
- UI не запускает новую сессию автоматически после switch.

### AUDIT-014 — Single voice state

**Причина:** `jarvis_state`, `_voice_chat_id`, composer `_voice_chat_active` и
микрофон обновлялись разными ветками.

**Исправление:**

- `_apply_voice_ui_state(enabled, chat_id, status)` — единый reconciler:
  sidebar state, `_voice_chat_id`, composer voice-chat state и microphone.
- Все start/stop/status/error путей используют helper.
- Status polling синхронизирует состояние, но не перебивает in-flight toggle.
- Stop выставляет pending-guard и снимает его после завершения запроса.

### AUDIT-032 — Recents/unread

**Причина:** activity обновлялась только в text `send_command`.

**Исправление:**

- Backend voice metrics содержат `turn_id` и `chat_id`.
- Frontend `_track_voice_turn_activity()` отмечает turn один раз.
- `_mark_chat_activity()` обновляет recents, unread для неактивного чата и
  перезагружает список сессий.

### AUDIT-018 — Dictation worker race

**Причина:** `QThread.finished` старого worker вызывал `_dictation_finished`
без identity и очищал ссылки нового worker.

**Исправление:**

- `_dictation_generation` инкрементируется при каждом старте.
- `finished` подключён к lambda с generation.
- `_dictation_finished(generation)` игнорирует stale generation.

## 3. Smalltalk audio verification

Использованы только локальные WAV и два независимых offline-распознавателя
(Vosk `model_small`, faster-whisper `small`), без live microphone/TTS.

| WAV | Vosk | faster-whisper | Canonical text |
|---|---|---|---|
| `smalltalk_how_1.wav` | «у меня все в порядке сэр готов поддержать разговор» | «У меня всё в порядке, сэр, готов поддержать разговор.» | **У меня всё в порядке, сэр, готов поддержать разговор.** |
| `smalltalk_how_2.wav` | «работая штат слушаю вас и готов помочь» | «Работаю штатно, сэр. Слушаю вас и готов помочь.» | **Работаю штатно, сэр. Слушаю вас и готов помочь.** |
| `smalltalk_how_3.wav` | «я в норме с чем займёмся» | «Я в норме, сэр. Чем займемся?» | **Я в норме, сэр. Чем займёмся?** |

Mapping закреплён в `VoiceRuntime.SMALLTALK_TEXTS` с комментарием о повторной
проверке. Для WAV-only команд вне smalltalk используется человекочитаемая
метка из имени WAV (не технический `wav:` маркер); отдельная транскрипция всех
командных WAV не входила в scope.

## 4. Изменённые файлы

| Файл | Суть | AUDIT |
|---|---|---|
| `backend/services/voice_runtime.py` | turn wrapper, deterministic ids, idempotent persistence, smalltalk map, unified context, async turn identity, session guard | 001,004,006,032 |
| `backend/services/chat_store.py` | `add_message_idempotent()` | 001 |
| `backend/api/routers/chat.py` | shared context без `source="chat"` | 004 |
| `frontend/features/voice/controller.py` | voice UI reconciler, stop-on-switch, status sync, activity, dictation generation | 006,014,032,018 |
| `frontend/features/chat/controller.py` | shared activity helper, polling start on existing chat | 005,032 |
| `frontend/features/navigation/controller.py` | stop polling when leaving chat section (time-guard сохранён) | 005,030 |
| `frontend/jarvis_ui.py` | `_last_voice_activity_turn` | 032 |
| `backend/tests/test_voice_persistence_phase31.py` | **new** 14 behavioral tests | 001,004,006,032 |
| `frontend/tests/test_voice_phase31_contracts.py` | **new** 9 behavioral contract tests | 005,006,014,018,032 |

Обновлены существующие контрактные тесты под новую сигнатуру/поведение:
`backend/tests/test_voice_status_fresh_turn.py`,
`frontend/tests/test_assistant_toggle_contract.py`,
`frontend/tests/test_ui_shell_contract.py`,
`frontend/tests/test_chat_session_integrity.py`.

**User-owned изменения сохранены:** `backend/agents/backup_agent.py`,
navigation time-guard, voice path-fix, `test_chat_flow.py`, `test_voice_input.py`.

## 5. Tests

### Baseline / final

| Suite | Baseline | Final |
|---|---:|---:|
| Backend | 268 OK (2 skipped) | **282 OK (2 skipped)** |
| Frontend | 200 OK | **209 OK** (ordered full set) |
| Targeted new backend | — | 14 tests |
| Targeted new frontend | — | 9 tests |

Commands:

```powershell
$env:PYTHONPATH = "backend"
backend\jarvis_env\Scripts\python.exe -m unittest discover -s backend/tests -p "test_*.py"

$env:PYTHONPATH = ".;frontend"
$env:QT_QPA_PLATFORM = "offscreen"
# Provider module first avoids the pre-existing Qt transport AV; see §7.
backend\jarvis_env\Scripts\python.exe -m unittest @modules
```

### New backend coverage

- ordinary early-handler command: user persisted before handler; assistant saved;
- all three smalltalk WAVs → canonical assistant text;
- two identical user texts → two turns;
- repeated callback same turn_id → 2 rows, no duplicates;
- handler exception → user row, no false assistant, visible error;
- stopped session → no assistant appended to old chat;
- restart/reopen → both turns restored;
- conversation queue → user persisted before worker;
- async knowledge response → assistant persisted with turn identity;
- DB persistence error → visible error, no assistant;
- shared context text+voice; forced refresh after same-chat text update;
- `ChatStore` idempotency / distinct ids with identical text.

### New frontend coverage

- existing chat history starts polling;
- leaving chat section stops polling;
- New Chat does not immediately stop its own polling;
- runtime-active chat switch stops voice session;
- stop-for-navigation reconciles state after backend ack;
- voice UI state reconciles sidebar/composer/chat;
- stale dictation `finished` does not clear new worker;
- voice activity updates recents once per turn;
- non-current voice chat marked unread.

### Test-order caveat

Default `unittest discover` on the frontend currently hits the pre-existing
Windows access violation (`0xC0000005`) in
`test_provider_ui_regressions.ProviderDialogRegressionTests.test_long_model_catalogue_does_not_resize_the_dialog`
after leftover transport threads. This is the known AUDIT-015/026 lifecycle
area, not a Phase 3.1 assertion failure:

- 198 non-provider tests → OK;
- provider module alone → 11 OK;
- provider module first + all remaining modules → **209 OK**.

No Phase 3.1 test failed. Full live Qt/QWebEngine acceptance is still separate.

## 6. Data preservation

| Проверка | Результат |
|---|---|
| Live chat DB hash | unchanged from preflight |
| Chat DB counts | 42 sessions / 124 messages / 4 pinned |
| Account DBs / credentials | unchanged, integrity ok |
| `.env` / `dev.env` | unchanged |
| QSettings | not touched |
| Schema migration | **none**; no new columns |
| PASS-backup manifest | `A0F7D7AF...` unchanged |
| B1–B6 | all present |
| Backend PID 7776 / UI PID 48424 | alive at Phase 3.1 start; **exited during the session**; no agent stop/kill command was issued; not restarted |
| SQLite sidecars | disappeared when the backend closed cleanly; not deleted by the agent |
| Live microphone/TTS | not exercised |
| Paid providers | not called |
| User data writes | none outside isolated temp tests |

**Process note:** at 14:38 MSK PIDs 7776 (backend) and 48424 (UI) were
running. At final verification (14:59) they were gone; port 8000 was closed and
the chat WAL/SHM sidecars were absent. No `Stop-Process`, `taskkill`, service
stop or backend restart was executed by this agent. The chat DB hash remained
`5DEE...`, integrity `ok`, 42/124/4, and its mtime stayed `00:40:12`, which
indicates no new user-data writes. The exact external exit cause was not
established. The backend/UI were **not** restarted because that requires
separate permission.

## 7. Остаточные риски

1. **No live microphone/TTS/QWebEngine acceptance** in this phase; tests use
   probes/mocks and isolated ChatStore.
2. **Turn status** is not persisted; deferred to Phase 3.2/AUDIT-025 as approved.
3. **Frontend default-discovery AV** remains (AUDIT-015/026); ordered suite
   passes. This is a test-harness/thread-lifecycle risk, not proven fixed.
4. WAV-only command assistant text uses human-readable filename labels; only
   smalltalk was independently transcribed.
5. Stale frontend test processes PIDs 37928/29984 still exist; not stopped.
6. AUDIT-005/006/014 were verified through controller contracts, not a live
   desktop session.

## 8. AUDIT-ID status after Phase 3.1

- **FIXED — 7:** 001, 004, 005, 006, 014, 018, 032.
- **PARTIAL — 3:** 011, 022, 035.
- **POTENTIAL — 5:** 015, 016, 017, 030, 031.
- **PRESENT — 26:** 002, 003, 007, 008, 009, 010, 012, 013, 019, 020, 021,
  023, 024, 025, 026, 027, 028, 029, 033, 034, 036, 037, 038, 039, 040, 041.
- **WITHDRAWN — 1:** 042.
- **FIXED: 7 / 42; valid 41.**

AUDIT-001 is FIXED for message-level voice persistence; persisted turn-status
remains under AUDIT-025. AUDIT-011/030 fixes remain in worktree and were not
reverted.

## 9. CP1

Phase 3.1 implementation and targeted regression are complete, but CP1 is on
**HOLD** because the externally running backend/UI exited during the session.
No agent stop command was issued and no restart was attempted. Phase 3.2
(SQLite/backup/restore) **not started**. Awaiting CP1 acceptance and process
decision.
