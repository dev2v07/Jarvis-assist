# Jarvis — Architecture

Concise entry point for agents. This file is an index, not a replacement for the
detailed architecture documents that already exist in `docs/architecture/`.

## Current checkpoint

- Stage: **AR-DEV-01 Feature Development is open; implementation not started.**
- JAR-ARCH-02 checkpoint: `c79c214` (2026-11-21).
- Full checkpoint backup: `backups/JARVIS_ARCH_02_FULL_20261121_150728`
  (13 866 files, 6.24 GB, content SHA-256
  `eaee6ef8387416124de2b1d8582245b9cd6b63b45ddc746fe6952f09850a9bb1`).
- Production installer: `dist/Jarvis-Assistant-Setup.exe` (839 334 607 bytes,
  SHA-256 `f00444bcf5758147712f8506fdc6f8bec05cc96d902fd9851ff42092f61527a4`).
- AR-DEV-01.1 regression recovery: chat imports, AI section owner, GAME
  re/winreg, and detached weather widget repaired; see
  `docs/architecture/audits/AR_DEV_01_1_REGRESSION_AUDIT.md`.
- Detailed current map and roadmap:
  `docs/architecture/audits/AR_DEV_01_FEATURE_READINESS.md`.

## Request path

```
PySide6 UI -> local HTTP/WebSocket API -> services/agents -> storage,
knowledge, provider or voice boundaries
```

## Composition roots

- `backend/main.py` — normal FastAPI composition root and API entrypoint; 374
  lines, 11 routers / 93 routes, startup/shutdown and dependency wiring only.
- `frontend/launch_jarvis.py` — supported launcher; owns the backend child process,
  waits for `/health`, then starts the desktop UI in the same interpreter.
- `frontend/jarvis_ui.py` — composition root for the PySide6 window/HUD; 1 805
  lines, one `JarvisUI` class composed from feature mixins.
- `frontend/pages/shell.py` — UI shell builder; pages and 13 Settings sections are
  separate modules.
- `backend/account_server/` — separately deployable account/auth service; not part
  of the normal local backend.

## Boundaries

- `backend/api/routers/` — 11 HTTP/WebSocket router modules; handlers do not live
  in `main.py`.
- `backend/services/` — ChatStore, runtime/provider, knowledge, voice, storage,
  device, filesystem/sysadmin and application services.
- `backend/agents/` — planner, executor, critic and specialized agents.
- `backend/voice_engine/` — STT, VAD, TTS, wakeword and voice-library adapters.
- `backend/account/` — local account/domain/sync boundary.
- `core/` — shared contracts/message-bus and legacy/simple API modules.
- `data/` — knowledge catalogs, voice-response assets, indexes.
- `packaging/` — PyInstaller and Inno Setup recipes; specs are tracked via the
  `packaging/specs/*.spec` exception in `.gitignore`.

`KnowledgeSearchService` remains the logical facade over the physical
`voice_responses`, `offline_knowledge` and `knowledge3` roots. Do not merge those
roots or the SQLite stores mechanically.

## Frontend module map

- `frontend/app/` — paths, API, network queue/timer bridge, diagnostics, theme,
  navigation.
- `frontend/features/chat/` — controller, sessions, bridge, dialogs, widgets,
  runtime-delta worker.
- `frontend/features/voice/` — controller, dictation, status client, floating HUD.
- `frontend/features/weather/`, `iron/`, `hud/`, `game/`, `settings/`,
  `capabilities/`, `assistant/`, `window/`, `navigation/` — bounded UI features.
- `frontend/pages/` — shell, assistant, devices, settings page + 12 section modules
  (history page is the 13th section).
- `frontend/tray_manager.py`, `frontend/instance_activation.py` — tray and
  single-instance boundary.

## Detailed sources

- `docs/architecture/audits/AR_DEV_01_FEATURE_READINESS.md` — current module map,
  technical debt and prioritized roadmap.
- `docs/architecture/audits/JAR_ARCH_02_FINAL_REPORT.md` — architecture checkpoint.
- `docs/architecture/audits/JARVIS_ARCHITECTURE_AUDIT.md` — historical audit.
- `docs/architecture/target_design/JARVIS_TARGET_ARCHITECTURE.md` — target architecture.
- `docs/architecture/migration/JARVIS_MIGRATION_PLAN.md` — migration plan.
- `docs/architecture/README.md` — index of audits, target design, dependency maps.
- `docs/DOCUMENTATION_REGISTER.md` — register of project documentation.
- `AGENTS.md` — working instructions for agents.

## Agent tooling for this project

- Serena: `serena-jarvis` MCP server, active project `Jarvis`, LSP backend with
  Pyright 1.1.414 for Python (`pyrightconfig.json` at the repo root).
- Project memory files: `ARCHITECTURE.md` (this file), `DECISIONS.md`, `TASKS.md`,
  `HANDOFF.md`; detailed history stays in `docs/HANDOFF.md`.
- Serena memory index: `project_memory` (see `list_memories`).
