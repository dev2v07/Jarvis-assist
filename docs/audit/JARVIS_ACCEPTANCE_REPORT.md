# JARVIS — Audit Acceptance Report (Baseline)

Дата: 2026-11-22  
Режим: **Preflight + Architecture Discovery + Baseline Test + Defect Register +
Context Verification + Disk/Backup/Installer Inventory**  
Код: **не изменялся**, commit/push **не выполнялись**.  
Вердикт: **NOT READY FOR NEXT DEVELOPMENT PHASE — требуется согласование
плана исправлений.**

## 1. Что исследовано

- Git: ветка, HEAD, staged/unstaged/untracked, последние коммиты, stash.
- Процессы и порты: кто слушает `:8000`, какой интерпретатор, не остановлен ли
  пользовательский backend.
- Данные: SQLite stores, WAL, integrity, размеры, backups, QSettings,
  `backend/config/.env`, `backend/dev.env` (только имена ключей, без значений).
- Установка: installed v0.2.0, installer hash, даты сборки/установки, frozen
  пути, Vosk model, asset-каталоги установленного приложения.
- Backend: `main.py`, 11 routers, 92 live operations, services, agents,
  provider adapters, voice runtime/session, ChatStore, backup, config.
- Frontend: launcher, JarvisUI/mixins, network queue, chat controller/sessions/
  bridge, runtime delta, voice dictation/chat, composer, chat.html, GAME,
  settings, tray/lifecycle, account UI.
- Тесты: полный backend suite, полный frontend suite, compileall, live OpenAPI,
  статическая сверка 26 frontend endpoints, Serena/Pyright (диагностика
  запрошена; ответы превысили лимит и не использованы как доказательство).
- Независимые read-only аудиты: chat/voice, providers/API, GUI/concurrency,
  storage/config/backup; их ключевые выводы перепроверены по коду.
- Диск/бэкапы/установщики: все найденные backup roots, restore-копии, build/
  dist каталоги, обе установки, 3 уникальных installer, SHA-256 по 180 888
  файлам, сверка манифестов B1/B2/B3, 213 SQLite DB, уникальные chat_id.
- Контекст дефектов: worktree vs HEAD vs installed; ключевые installed-модули
  проверены по bytecode внутри PyInstaller PYZ.

## 2. Что обнаружено

- 42 ID в реестре: **41 valid + 1 withdrawn (AUDIT-042, false positive)**;
  из valid **36 фактических + 5 потенциальных** (AUDIT-015/016/017/030/031);
  по приоритетам valid: **P0 — 1, P1 — 14, P2 — 17, P3 — 9**.
- 4 системные группы:
  1. **Voice/Chat — не один диалог:** ранние voice handlers не сохраняют turn;
     text/voice контексты фильтруются взаимоисключающими `source`; polling не
     запускается для открытого чата; sidebar voice не останавливается при смене
     чата.
  2. **Provider failure выглядит как ответ:** `_chat_stub` кэшируется на 300 с;
     retry 141 с при клиентском timeout 60 с; нет `turn.failed`; 429 не
     ретраится, тело ошибки теряется.
  3. **UI state races:** глобальный `_chat_request_in_flight` теряет текст;
     streaming placeholder удаляется/добавляется заново; deferred completion
     может закрыть чужой placeholder; bridge download падает с AttributeError.
  4. **Release/data safety:** backup копирует WAL-БД без sidecar/integrity;
     restore отсутствует; staging занимает 988 MB; account DPAPI не мигрирует;
     frozen build старше source и не имеет build id.
- Документация частично устарела: register от 2026-11-15; 93 routes vs 92 ops;
  1805 vs 1806 строк; не отражён AR-DEV-01.3.
- Диск: `backups/` **30.41 GB** (88 447 файлов), build/dist **13.46 GB**,
  две установки **4.99 GB**; SHA-256 скан 180 888 файлов дал 26 292 группы
  дубликатов и **32.86 GB duplicate waste** (значительная часть — внутренние
  копии PyInstaller, не всё можно удалить).
- Бэкапы: B1 pre-arch 58 748/58 748 hash OK; B2 full 13 866/13 866 hash OK;
  B3 user 320/320 hash OK; 65 chat_id в старых DB отсутствуют в live
  (тестовые/диагностические); 0 SQLite integrity errors среди 213 DB.
- Установщики: 3 уникальных — I1 `971bf102...` (текущий), I2 `3d9b3bca...`
  (3 копии), I3 `1b0d3a3c...` (0.1.0); installed UI `adf97b2e...` не
  совпадает ни с одним build output; build input `dist_regression` отсутствует.

## 3. Что подтверждено

Полный список — `JARVIS_DEFECT_REGISTER.md`. Наиболее критичные:

| ID | Подтверждение |
|---|---|
| AUDIT-001 | Код: ранние handlers до `_persist_voice_user`; small-talk без assistant; dedupe по тексту |
| AUDIT-002 | Код: `shutil.copy2` main-файла WAL-БД; integrity не проверяется |
| AUDIT-003 | OpenAPI/код: restore endpoint отсутствует; `list_backups` без `testzip` |
| AUDIT-004 | Код: `source="chat"` / `source="voice"` контексты |
| AUDIT-005 | Код + installed bytecode: `open_history_chat` не вызывает `startPolling` |
| AUDIT-006 | Код: sidebar voice не выставляет composer-state; early return |
| AUDIT-007 | Код: `_cache[key] = response` после `ProviderError`/`Exception`, TTL 300 |
| AUDIT-008 | Код: `Agent.run` глотает exception; `/chat` не публикует `turn.failed` |
| AUDIT-009 | Код: 45 с × 3 + backoff = 141 с; UI 60 с |
| AUDIT-010 | Код: composer очищает поле до проверки in-flight |
| AUDIT-011 | `git show HEAD`: `Path(BASE_DIR)` без импортов; **worktree+installed fixed** (installed bytecode) |
| AUDIT-012 | installed UI `adf97b2e...`; installer I1 `971bf102...`; `dist_regression` отсутствует; build inputs не совпадают |
| AUDIT-013 | Код + installed bytecode: bridge `__init__` без `_media_download_pending`; JS вызывает slot |
| AUDIT-014 | Код: sidebar и composer — два независимых состояния |
| AUDIT-019 | Файлы: LocalAppData account DB без `credentials.dpapi` |
| AUDIT-021 | Факт: `backend/backups` = 988 MB staging+zip |
| AUDIT-023 | Код: health 0.5+2 с vs probe 1 с |

**Артефакты:** live OpenAPI 92 ops; chat DB 42/124, `journal_mode=wal`,
`integrity_check=ok`; backup zip 18 entries; endpoint reconciliation 0 mismatch;
B1/B2/B3 hash verification; 180 888 SHA-256; installed bytecode проверка
(`_dictation_model_path`, `on_menu_item_clicked`, `CONFIG_HOME`,
`_media_download_pending`).

## 4. Что не удалось воспроизвести

- `0xC0000005`: полный frontend suite **200 OK**; crash не воспроизведён.
  Исторический риск остаётся, но текущий run не даёт stack trace.
- «Окно меняет цвет при размышлении»: статически не найдено; нужен
  screenshot/color sampling. `_set_chat_status_override` меняет только dot.
- «Ответ сначала сверху, затем снизу»: структурный remove+append/scroll race
  подтверждён, визуально не воспроизведён.
- «Voice вообще не пишет в ChatStore»: неверно; `_persist_*` работают, но
  маршруты/сессия/UI polling создают пропуски.
- «Второй экземпляр не восстанавливает окно»: `QLocalServer` существует
  (`tray_manager.py:60-64`) и покрыт `test_tray`; live-проверка не проводилась.
- FreeLLMAPI `gemini-3.7-flash` 400/429: upstream routing; адаптер Jarvis
  корректно передаёт model, но теряет тело ошибки (AUDIT-028).
- **AUDIT-042 опровергнут:** installed `backend/` 57.1 MiB и `frontend/`
  48.4 MiB — это asset payload (WAV/icons/commands), каталоги не пусты;
  исходников/`.env`/DB там нет. ID помечен WITHDRAWN, не входит в 41 valid.
- «Installed содержит NameError dictation» — неверно: installed bytecode
  содержит `_dictation_model_path`; дефект только в HEAD.

## 5. Что исправлено

**Ничего в коде/конфигурации/данных.** Это audit-only run. Код, `.env`,
содержимое SQLite, QSettings, installer и пользовательская установка не
изменялись. Однако read-only открытие SQLite создало **247 sidecar-файлов**
(`-shm` 32 768 B, `-wal` 0 B, итого 4 784 128 B) в каталогах бэкапов; основные
DB не изменялись. Удаление sidecar не выполнялось из-за запрета на удаление;
подробно — `JARVIS_BACKUP_INVENTORY.md` §12.

## 6. Какие тесты выполнены

| Проверка | Команда/метод | Результат |
|---|---|---|
| Backend suite | `PYTHONPATH=backend python -m unittest discover -s backend/tests` | **268 OK (2 skipped)**, 61.6 s |
| Frontend suite | `PYTHONPATH='.;frontend' ... -s frontend/tests -t .` | **200 OK**, 9.2 s |
| Frontend (неверная команда) | без `PYTHONPATH`/`-t .` | **FAILED (errors=11)**, `No module named 'app'` |
| compileall | `python -m compileall -q backend frontend core` | **FAIL**: 2 tracked generator + vendor mediapipe |
| Live API | `GET /openapi.json`, `/health` | 88 paths / 92 ops; health 200 |
| Endpoint reconciliation | static frontend → OpenAPI | 26 unique calls, **0 unmatched** |
| DB integrity | temp copy + `PRAGMA integrity_check` | ok; 42 sessions/124 messages; WAL |
| Installed build | hash/date + PYZ bytecode | exe `adf97b2e...`; installer `971bf102...`; voice/nav/backup fixes есть, bridge/polling дефекты есть |
| Frozen Vosk path | filesystem check | `backend_runtime/_internal/voice_engine/model_small` exists |
| Backup hashes | SHA256SUMS B1/B2/B3 | B1 historical 58 748/58 748; B2 13 866/13 866; B3 320/320; 0 mismatch |
| Installer hashes | SHA-256 all installer exes | 3 unique; I1/I2/I3; I2 ×3 copies |
| Disk duplicates | 180 888 files hashed | 26 292 groups, 32.86 GB waste; 65 unique chat_id |
| Installed vs build | exe hashes | installed не совпадает с dist/dist_final/dist_install_final |

Не выполнялись: live microphone/STT/TTS, аудируемый TTS, full GUI automation,
установка/обновление installer, clean install/upgrade, live provider outage,
WS disconnect, live tray exit.

## 7. Результаты тестов (честные статусы)

- Backend automated: **PASS** (в границах suite).
- Frontend automated: **PASS** (200), но suite в значительной степени
  contract/source-text; **PARTIAL** как доказательство UX.
- Chat API: **PARTIAL**; voice path: **FAIL/BLOCKED**; providers: **PARTIAL**;
  backup/restore: **FAIL**; frozen: **PARTIAL/FAIL**; GAME tabs: **NOT TESTED**;
  HUD/Weather/Settings live: **PARTIAL/NOT TESTED**.

## 8. Какие риски остались

1. **P0:** voice turn может не сохраниться — потеря пользовательского контента.
2. **P1:** backup может не содержать последние сообщения; restore отсутствует.
3. **P1:** provider failure кэшируется как фиктивный ответ; нет terminal event.
4. **P1:** voice/chat контексты рассинхронизированы; polling/session switch
   ломают доставку voice в активный диалог.
5. **P1:** installed frozen build не соответствует source; release provenance
   отсутствует.
6. **P1:** `0xC0000005` не объяснён; live tray exit не проверен.
7. **P2/P3:** account DPAPI, config env, schema migration, staging leak,
   parentless timers, dead modules, test gaps.
8. **Runtime drift:** live backend Python 3.14.2, тесты/сборка 3.11.9 — поведение
   может отличаться.
9. **Audit sidecars:** 247 `-shm/-wal` файлов (4.78 MB) в бэкапах; данные не
   изменены, но требуется решение об их удалении с разрешения.
10. **Source backup gap:** B1/B2 — `c0e24e86...`, B3 — user-data only; текущий
    HEAD `a3608c8` + 6 uncommitted files не входят ни в один verified full
    backup. Перед cleanup/release нужен новый full backup.

## 9. Какие файлы изменены

Только документация (новые файлы, `docs/audit/`):

- `docs/audit/JARVIS_SYSTEM_ARCHITECTURE.md`
- `docs/audit/JARVIS_MODULE_INVENTORY.md`
- `docs/audit/JARVIS_DEFECT_REGISTER.md`
- `docs/audit/JARVIS_INTEGRATION_MAP.md`
- `docs/audit/JARVIS_REGRESSION_STRATEGY.md`
- `docs/audit/JARVIS_ACCEPTANCE_REPORT.md`
- `docs/audit/JARVIS_CHANGELOG.md`
- `docs/audit/JARVIS_DISK_INVENTORY.md`
- `docs/audit/JARVIS_BACKUP_INVENTORY.md`
- `docs/audit/JARVIS_INSTALLER_INVENTORY.md`
- `docs/audit/JARVIS_CLEANUP_RECOMMENDATIONS.md`

Исходный код, `.env`, содержимое SQLite, QSettings, installer и installed
application не изменялись (кроме 247 audit-created `-shm/-wal` sidecar, §5).
Незакоммиченные пользовательские изменения
(`backend/agents/backup_agent.py`, `frontend/features/navigation/controller.py`,
`frontend/features/voice/controller.py`, `frontend/jarvis_ui.py`,
`frontend/tests/*`, `backend/tests/test_backup_agent_config.py`) сохранены
как есть.

## 10. Предлагаемый следующий этап (на согласование)

### Phase 4.0 — Disk hygiene (опционально, после approval)

0. Удалить только audit-created sidecars (247 files, 4.78 MB) после остановки
   backend; затем Tier A duplicates (~8.6 GiB) из
   `JARVIS_CLEANUP_RECOMMENDATIONS.md`, с hash-проверкой после каждого шага.

### Phase 4.1 — Data safety (P0/P1, первый приоритет)

1. Backup: SQLite backup API + WAL checkpoint + integrity-check.
2. Restore: endpoint + zip validation + pre-restore backup; staging cleanup.
3. Schema version + pre-migration snapshot.
4. Regression tests: WAL backup, restore traversal/truncation, migration failure.

### Phase 4.2 — Voice/Chat integration (P0/P1)

5. Единый turn-persistence wrapper для voice; per-turn idempotency; persist
   assistant в `finally`.
6. Убрать `source`-фильтры из контекста; один диалог text+voice.
7. `startPolling` для любого открытого чата; `stopPolling` при уходе.
8. Остановка/перепривязка voice при смене чата; один reconciler состояния mic.
9. Dictation: закоммитить path-fix, добавить behavioral test запуска.

### Phase 4.3 — Provider reliability (P1)

10. Не кэшировать failures; типизированный результат/ошибка.
11. `turn.failed` + watchdog; terminal event на любом сбое.
12. Общий deadline < клиентского timeout; retry classification/Retry-After;
    bounded error body.
13. Provider mock suite: 400/401/403/429/500/timeout/malformed/empty/disconnect/
    recovery.

### Phase 4.4 — UI correctness (P1/P2)

14. Очередь/явный отказ при in-flight send (не терять текст).
15. In-place замена streaming placeholder + корректный scroll.
16. Bridge `_media_download_pending`; dictation lifetime; parentless timers.
17. Chat switch during generation test.

### Phase 4.5 — Release acceptance (P1)

18. Commit fixes (после отдельного разрешения), build id в `/health`/exe.
19. Rebuild installer из чистого commit; clean install/upgrade в изоляции;
    data/.env preservation; no source data leak.
20. Frozen GUI acceptance: 5 chats, voice (live mic), GAME tabs, tray exit.

**Требуют отдельного разрешения пользователя:** commit/push; rebuild/install
поверх пользовательской установки; live microphone/TTS; остановка/перезапуск
backend на `:8000`; изменение QSettings/пользовательских данных.

## 11. Вердикт

**NOT READY.** Архитектура в целом рабочая и тесты зелёные, но целостность
ключевого пользовательского сценария (chat + voice + история + providers +
backup) не доказана, а часть дефектов подтверждена по коду. Из 42 ID:
**41 valid + 1 withdrawn (AUDIT-042)**. AUDIT-011 исправлен в worktree и
installed, активен только в HEAD. Начинать массовые функциональные изменения
до закрытия P0/P1 нельзя.

Следующее действие: согласовать Phase 4.1–4.5 (или изменить порядок), после
чего переходить к исправлениям поэтапно с regression tests после каждого шага.
