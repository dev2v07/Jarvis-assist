# AR-DEV-01.1 — Regression Recovery Audit

Дата: 2026-11-21
Статус: **FUNCTIONAL FIXES IMPLEMENTED / SOURCE VERIFIED / FROZEN PARTIALLY VERIFIED**
Production installer: `dist/Jarvis-Assistant-Setup.exe`, 839 334 607 bytes,
SHA-256 `f00444bcf5758147712f8506fdc6f8bec05cc96d902fd9851ff42092f61527a4`
Git: changes are uncommitted; no commit/push was made under the current permission rule.

## 1. Confirmed regressions and root causes

### BUG-001 — Models & Providers did not open

**Actual failure:** Settings → AI opened, but clicking **Настроить** did nothing.
`AIProviderDialog(self, provider_id)` raised `NameError: name 'self' is not defined`
inside the extracted `build_ai_section()` closure.

**Root cause:** the section module was moved out of `JarvisUI`; the closure still
used `self` instead of its `owner` argument. Missing `time` import was also found
in the same module's status code.

**Fix:** `frontend/pages/settings/sections/ai.py` now calls
`AIProviderDialog(owner, provider_id)` and imports `time`.

**Verification:** real `AIProviderDialog` opened from the AI section; loaded
7 provider profiles, 6 Ollama models, and a provider test returned “Проверка
завершена.” Source UI only. Frozen API `/settings/llm` exposes 7 profiles and
`/settings/llm/models` exposes 6 Ollama models.

### BUG-002 — GAME Mode did not open

**Actual failure:** `GameCoachWindow(self)` → `_build_game_page()` →
`GameMixin._game_library()` raised `NameError: name 're' is not defined`; after
adding it, `NameError: name 'winreg' is not defined`.

**Root cause:** both imports were lost when `_game_library()` moved from
`jarvis_ui.py` into `frontend/features/game/controller.py`. Existing GAME tests
used a probe without `_game_library`, so they never exercised the real window
construction path.

**Fix:** import `re`, guarded `winreg`, and `html` in the game controller.
Regression test now calls the real `GameMixin._game_library()`.

**Verification:** source `JarvisUI.enter_game_mode()` created a visible
`GameCoachWindow`, close hid it, and a second `enter_game_mode()` reopened it.
Frozen UI Automation found `JARVIS / GAME COACH` and its real controls
(СОВЕТЫ, ТАКТИКА, ПРОХОЖДЕНИЕ, АНАЛИЗ СИТУАЦИИ, Отправить).

### BUG-003 — Chat switching did not work

**Actual failure:** `select_chat_item()` changed the ID and then raised
`NameError: name 'json' is not defined` before history/JS update. Missing `os`
was also present in the same extracted session module.

**Root cause:** extracted `features/chat/sessions.py` did not import `json`/`os`;
the UI ended in a half-switched state.

**Fix:** add `json`, `os`, `uuid` imports.

**Verification:** created chat A and chat B, sent a different message to each,
selected A and B; backend histories stayed separate and `_displayed_chat_id`
followed the selected chat.

### BUG-004 / BUG-005 — Send did nothing and no model reply

**Actual failure:** `send_command()` added the user bubble and “processing”, then
raised `NameError: name 'time' is not defined` in
`_set_chat_status_override()`. After fixing that, `_start_runtime_delta_worker()`
raised `NameError: name 'threading' is not defined`; no HTTP request completed
and the UI remained in a sending state.

**Root cause:** `time` and `threading` were used by the extracted chat controller
but not imported. `voice/controller.py` also lacked `time` for status dots.

**Fix:** add `time`, `threading` to the chat controller and `time` to the voice
controller.

**Verification (source):** real composer send button produced a user message,
an HTTP `/chat` request, model response “Готов.”, final history with user +
assistant, and runtime events `message.delta` … `turn.completed`.

### BUG-006 — New chat did not work

**Actual failure:** `create_new_chat()` raised
`NameError: name 'uuid' is not defined` while constructing the draft ID.

**Root cause:** same extracted session module omitted `uuid`.

**Fix:** add `uuid` (and `json`/`os`) to `features/chat/sessions.py`.

**Verification:** source created unique `draft_<uuid>` IDs, cleared the composer,
switched to the chat page, sent the first message, and persisted a two-message
history.

### Additional confirmed regression — Weather widget

Clicking the weather card raised
`NameError: name 'FloatingWeatherWidget' is not defined`.

**Fix:** import `FloatingWeatherWidget` in
`frontend/features/weather/controller.py`; regression test instantiates the
detached widget and verifies visibility.

### Additional confirmed regression — frozen GUI ignored non-default API port

**Actual failure:** with `JARVIS_API_PORT=8070`, the frozen launcher started its
backend on 8070, but the desktop API client still used `http://127.0.0.1:8000`
and could send test messages to a stale backend. This was observed during the
windowed acceptance run and the test session was removed from the user database.

**Root cause:** `frontend/app/api.py` only read `JARVIS_API_BASE_URL`; the
launcher computed the owned port locally but did not export it before importing
the UI. `JARVIS_API_PORT` was ignored by the UI.

**Fix:** `frontend/app/api.py` now falls back to `JARVIS_API_PORT`; the launcher
sets `JARVIS_API_BASE_URL` to the exact backend URL it owns before importing
`jarvis_ui`. Regression tests cover both the launcher and API root.

**Verification:** frozen app launched with `JARVIS_API_PORT=8072`; the UI sent a
new `PORT FIX CHAT` message; that message and the assistant reply were stored in
the isolated backend 8072 database, not in the stale :8000 backend.

## 2. Chat-flow user scenarios (source)

| Scenario | Result | Evidence |
|---|---|---|
| A. New chat → chat_id → first message → model reply | **PASS** | `ar_dev_01_2_chat_ui5.txt`; history user + assistant |
| B. Two chats, distinct messages, switch A/B, no mixing | **PASS** | `ar_dev_01_2_chat_switch.txt`; separate backend histories |
| C. Model generation + streaming events | **PASS** | `ar_dev_01_2_chat_button2.txt`; `message.delta`, `turn.completed` |
| D. Restart UI → find chat → open → history preserved | **PASS** | `ar_dev_01_2_restart.txt`; 2-message history after restart |
| E. Provider error / timeout / recovery UI | **NOT FULLY VERIFIED** | API error paths and `_chat_request_failed` exist; no controlled real-provider outage test |

Other source checks: `AIProviderDialog` loaded provider profiles and models;
`GameCoachWindow` opened/closed/reopened; detached weather widget opened;
frontend suite **197 OK**; backend suite **265 OK (2 skipped)**.

## 3. Frozen verification

Installed from the new installer into `dist_install_regression`; isolated
LocalAppData; user installation not replaced.

- Fresh launch: `/health` 200.
- Reinstall/upgrade over the test install: sentinel preserved; user history
  (`UPGRADE PRESERVATION`) preserved; no `.env`/SQLite in installed directory.
- Frozen `/settings/llm`: 7 profiles; Ollama models 6; Ollama test `ok=true`;
  FreeLLMAPI models 329; FreeLLMAPI test with `AUTO` `ok=true`.
- Frozen `/chat`: create/send/response 200; user + assistant history; runtime
  events included `message.delta` and `turn.completed`; delete session 200.
- Frozen GAME: real `JARVIS / GAME COACH` window opened, native `WM_CLOSE`
  closed it, and the GAME action reopened a new visible window: **PASS**.
- Frozen Settings visual navigation: **PASS** on the isolated test host (sidebar
  click, 13 section items, General content rendered).
- Frozen AI dialog: **PASS** (clicked “Настроить” for Ollama; dialog rendered
  provider/base/model/key, models and profile statuses).
- Frozen chat UI: **PASS** (new `PORT FIX CHAT` chat, message + assistant reply
  persisted in the isolated 8072 database; no message sent to the stale :8000
  backend).
- Frozen detached weather widget: **PASS** (weather card click opened a real
  `FloatingWeatherWidget` window).
- **Test-instance isolation note:** the frozen test app is deliberately launched
  with an isolated LocalAppData. Its empty pinned/self-learning lists therefore
  do not reflect the owner's database. The real `:8000` backend still contains
  `default`, `Самообучение` and two `GAME COACH` sessions with histories; the
  test instance was stopped and its isolated install removed. No user chats were
  deleted by this check.

## 4. Regression tests added/changed

- `frontend/tests/test_chat_flow.py` — new chat UUID/page, selection/history,
  send command with correct chat ID and one network request.
- `frontend/tests/test_settings_provider_section.py` — real AI section configure
  callback opens dialog with the actual owner.
- `frontend/tests/test_weather_widget.py` — detached weather widget creation.
- `frontend/tests/test_game_mode_ui.py` — real `_game_library()` exercised by
  `_GamePageProbe`; count adapted to installed registry.
- Existing provider/GAME/chat tests retained; no tests disabled.

## 5. Installer

- Path: `dist/Jarvis-Assistant-Setup.exe`
- Size: **839 334 607 bytes**
- SHA-256: **`f00444bcf5758147712f8506fdc6f8bec05cc96d902fd9851ff42092f61527a4`**
- Installed/tested in `dist_install_regression`; the owner's installed copy in
  LocalAppData was not replaced.
- Upgrade preserves LocalAppData sentinel and chat history; installed tree has
  no `.env`/SQLite.

## 6. Remaining issues

- **FreeLLMAPI configured model `gemini-3.7-flash` test returned HTTP 400**
  (server-side/model-specific); `AUTO` works and models list contains 329
  entries. Needs a product decision on whether to default to AUTO or validate
  the configured model.
- Frozen GAME close/reopen is **PASS**; frozen Settings/AI/chat and weather
  widget are **PASS**.
- Provider outage / timeout recovery in the chat UI is not fully exercised.
- Live microphone commands, audible TTS, and real user-data backup remain
  outside this regression run.
- Changes are uncommitted by instruction; no push.
