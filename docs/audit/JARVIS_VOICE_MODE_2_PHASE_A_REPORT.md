# JARVIS VOICE MODE 2.0 — Phase A: Research & Architecture

Дата: 2026-11-24. Статус: **Control Point A — ждёт согласования.** Код не менялся.

Статусы в этом документе: PRESENT (поведение есть сейчас), PARTIAL, BLOCKED, NOT TESTED.
Всё, что ниже названо «текущим поведением», проверено чтением исходников в рабочем дереве
(включая незакоммиченные правки параллельных тредов: barge-in на стоп-слова, мгновенные
время/дата, пошаговый диалог по библиотеке). Живой микрофон, слышимый TTS и Fish Audio
в этой фазе **не проверялись**.

---

## 0. Preflight (выполнено в этой фазе)

| Проверка | Результат |
|---|---|
| Ветка | `master`, ahead 6 от `origin/master` |
| Рабочее дерево | ~70 изменённых и ~80 неотслеженных файлов (правки других тредов). Ничего не трогалось. |
| `git stash list` | пусто |
| Процессы | `ollama` (с 14:31), 4 процесса `python` (с 22:07–22:08) — установленный/запущенный Jarvis. Не останавливались. |
| Порт 8000 | слушатель не обнаружен запросом `Get-NetTCPConnection` |
| БД | не открывались и не изменялись |
| Baseline backend | `test_voice*` (11 модулей) + `test_barge_in`, `test_clock_and_pending`, `test_guided_session`, `test_chat_modes`, `test_app_command_service`: **107 tests OK** (интерпретатор `backend\jarvis_env`) |
| Baseline frontend | `frontend/tests/test_voice*` (4 модуля): **21 tests OK** (offscreen Qt) |

---

## 1. Изученная документация OpenAI (кратко)

Все 7 страниц открылись (HTTP 200). Realtime Conversations и Voice Prompting прочитаны частично
(страницы обрезаны примерно на половине); параметры `server_vad`/`semantic_vad`
(`silence_duration_ms`, `prefix_padding_ms`, `eagerness`) там вынесены в отдельный VAD-гайд —
их значения **не подтверждены** и в проекте не используются как константы.

| Источник | Что применимо к Jarvis |
|---|---|
| ChatGPT Voice | Live = full-duplex (слушает и говорит одновременно); Standard = поочерёдный «транскрипция → ответ» — это и есть текущий Jarvis. Текст ответа показывается в чате во время речи; транскрипт «может не совпадать» со сказанным. Действия с последствиями подтверждаются **на экране**, голосовое подтверждение не поддерживается. Одна голосовая сессия за раз. |
| Voice Agents | Три архитектуры: GPT-Live + отдельный backend (делегирование), Realtime API (всё в одной сессии), Chained (STT → агент → TTS). Chained рекомендуется, когда нужно хранить транскрипты, делать policy-проверки и озвучивать только одобренный ответ — ровно требования Jarvis. Метрики: время до слышимого ответа, паузы, наложения, уступание при перебивании — отдельно; acknowledgement («сейчас проверю») мерить отдельно от ответа. |
| Realtime Conversations | Семантика, которую переносим (без имён событий): `speech_started` → немедленно остановить воспроизведение и выбросить очередь аудио; `response.cancel` → отменить генерацию; `conversation.item.truncate(audio_end_ms)` → удалить непроизнесённую часть из контекста; `response.done(status=cancelled)` → turn завершён как прерванный. Аудио идёт потоком дельт, а не одним файлом. |
| Voice Prompting | Длина ответа задаётся по типу задачи (прямой ответ 1–2 предложения; один уточняющий вопрос за раз). Отвечать только на разборчивую речь, на неразборчивую — короткое уточнение, не повторять одно и то же уточнение. Тишина/шум/ТВ → «no-op» (молчать). Короткая преамбула перед долгим инструментом допустима, «Let me think…» — нет. Записывающие действия — только после подтверждения. |
| Realtime / Audio | Транспорт: WebRTC (клиент), WebSocket (сервер), SIP. Для нового продукта OpenAI советует GPT-Live; chained остаётся поддерживаемым вариантом. |
| Low-latency post | Быстрое установление сессии, низкий jitter/packet loss; запоздалый barge-in прямо назван воспринимаемым дефектом; непрерывный поток аудио позволяет распознавать, пока пользователь ещё говорит. |

**Что применимо к Jarvis:** модель событий turn (speech start/stop → commit → response → cancel/truncate),
единый владелец состояния, немедленная остановка воспроизведения, удаление непроизнесённого из
контекста, потоковая выдача (LLM → TTS по предложениям), раздельные метрики, короткие голосовые промпты,
подтверждение опасных действий.

**Что не применимо и почему:** сам Realtime API / GPT-Live как обязательная зависимость (облако OpenAI,
стоимость, нет работы офлайн, не поддерживает Ollama/FreeLLMAPI, отправка голоса третьей стороне);
WebRTC-транспорт (весь звук в Jarvis локальный, один процесс — сетевого jitter нет); серверный VAD
OpenAI (у нас локальный Silero).

---

## 2. Текущая архитектура (PRESENT)

```
 Qt UI (jarvis_ui / chat_composer / voice_mode_overlay)
   │  POST /voice/start|stop|microphone      GET /voice/status  (опрос каждые 350 мс)
   │  chat.html: GET /api/messages?after_id  (инкрементальный опрос истории)
   ▼
 FastAPI backend/main.py
   ├─ VoiceSessionManager  (in-memory: session_id, source, chat_id, state, active)
   └─ VoiceRuntime (backend/services/voice_runtime.py, ~2000 строк)
        ├─ поток jarvis-voice        : sounddevice RawInputStream 16 kHz → Silero VAD
        │                              → Vosk (по умолчанию) | faster-whisper → _dispatch_transcript
        │                              → ВСЕ детерминированные обработчики выполняются ЗДЕСЬ, синхронно
        ├─ поток jarvis-conversation : очередь maxsize=1 → Knowledge → LLM (Ollama/провайдер) → TTS
        ├─ поток jarvis-barge-in     : второй Vosk с грамматикой стоп-слов, слушает только пока Jarvis говорит
        ├─ TTSQueue (поток)          : speak() → Fish Audio (целый WAV по HTTP) | Coqui XTTS | готовый WAV
        └─ ChatStore (SQLite)        : add_message_idempotent(id="voice:{turn}:user|assistant", source="voice")
```

Текстовый чат идёт **другим путём**: `/chat` → message bus → PlannerAgent → Executor →
MainAgent/агенты (sysadmin, files, web, game, social…) → LLM. Knowledge Library в этот путь
намеренно не подключена (комментарий в `api/routers/chat.py:291` и тест `test_chat_modes`
проверяет отсутствие knowledge-сервисов в текстовом чате).

### 2.1 Lifecycle голосовой сессии

1. UI → `POST /voice/start {source: chat|widget, chat_id, microphone_index}`.
2. Router: для `chat` проверяет, что чат существует; для `widget` без chat_id создаёт чат «Голосовой разговор».
   Если сессия уже есть: тот же источник и чат — возвращает её; иначе 409 (без создания пустого чата).
3. `VoiceSessionManager.start()` → `session_id = voice_<hex>`, state `starting`.
4. `VoiceRuntime.start()`: чистит очередь, грузит последние 16 сообщений чата в `_conversation_history`,
   state → `listening`, запускает 3 потока + TTSQueue.
5. Работа: состояние для UI — русская строка `_phase` («слушаю», «распознаю (Vosk)», «уточняю информацию»,
   «говорю …»); UI угадывает состояние по подстрокам (`voice/controller.py:_sync_voice_mode_overlay`).
6. SLEEP/WAKE: «прощание» → TTS → SLEEP (микрофон жив, принимает только wake-фразы); wake → «Да сэр.wav».
7. Остановка: `POST /voice/stop` (кнопка, смена чата, навигация) → `_enabled=False`, `_stop.set()`, join потоков
   по 3 с, очистка очереди, закрытие TTSQueue, `VoiceSessionManager.stop()`.

### 2.2 Lifecycle одного voice turn

```
мик-блоки 32 мс → Silero(threshold 0.45) → речь…  тишина 24 блока (~0.77 с) → весь сегмент → Vosk FinalResult
→ _handle_transcript: turn_id=uuid[:12], _active_voice_turn = {turn, chat, session}
→ нормализация → SLEEP? → _extract_command (wake-слово / follow-up окно 30–90 с)
→ persist user (voice:{turn}:user, идемпотентно, только если сессия/чат всё ещё активны)
→ цепочка обработчиков (синхронно, в потоке микрофона):
     диктовка → время/дата → пошаговый диалог/рецепты → APP_COMMANDS → плагины/Figma
     → Telegram-контакт → закрыть приложение → инструменты Windows → открыть приложение
     → wake-only «Да сэр» → ожидающее подтверждение (computer_control)
     → кэш small-talk WAV → кэш «что нового» WAV
     → ResponseRouter → computer_control.find_intent → run_command (+ WAV/feedback)
→ иначе разговор: очередь(1) → поток conversation:
     Knowledge.context_bundle + Knowledge.answer
       ├─ найдено и не multi-source → persist assistant → готовый Fish WAV (развлечения) или TTS
       └─ нет → фоновый WAV-«акк» + LLM (стрим собирается ЦЕЛИКОМ, num_predict 48/96,
                обрезка до 280/700 символов) → persist assistant → ждать акк → TTS целиком
→ _finalize_voice_turn: если ответ не сохранён — сохранить текст из _last_response или «⚠ …»
```

### 2.3 Передача аудио

- Вход: `sounddevice.RawInputStream(16 kHz, int16, mono, blocksize 512, latency="high")`, колбэк кладёт
  блоки в `queue(maxsize=32)`; переполнение молча отбрасывает блоки.
- **Пока `_speaking` выставлен, основной распознаватель глухой**: все блоки идут только в barge-in очередь (64).
- Выход: `sd.play()` глобально (один поток вывода на процесс), ожидание `sd.wait` в отдельном потоке с
  таймаутом; Fish Audio возвращает полный WAV одним HTTP-ответом (таймаут 8/20 с), потокового TTS нет.
- Barge-in: `sd.stop()` + `TTSQueue.clear()`; эхо-защита — стоп-слово, которое Jarvis сам сейчас произносит,
  игнорируется.

### 2.4 Схема вызова команд (голос vs текст)

| Механизм | Голос | Текст | Общий код |
|---|---|---|---|
| Время/дата `clock_answers` | ✔ | ✔ (planner → sysadmin `clock`) | да |
| Плагины `PLUGINS`, Figma | ✔ | ✔ (sysadmin `plugin`/`figma`) | да |
| Окна/приложения/скриншот `APP_COMMANDS` | ✔ | ✔ (sysadmin `app_command`, web_agent) | да |
| Legacy `computer_control` (`commands.yaml`, fuzzy `find_intent`, `run_command`, музыка, звук, погода, shutdown/reboot) | ✔ | частично (через planner `_sysadmin_step`/агенты, не через `run_command`) | **нет** |
| Telegram-контакт, открыть/закрыть приложение, инструменты Windows | собственные обработчики в voice_runtime | planner/sysadmin | частично (APP_CONTROL/TELEGRAM общие) |
| FILE 1.0 (файлы рабочей папки, подтверждения per-chat) | ✘ | ✔ | — |
| SYSADMIN-действия planner (`_sysadmin_step`) | ✘ | ✔ | — |
| Пошаговый диалог по библиотеке `GUIDED_SESSIONS` | ✔ | ✘ (намеренно, это библиотека) | — |
| Подтверждение опасных команд | глобальная переменная `computer_control.PENDING_CONFIRMATION` (не привязана к чату) | per-chat (PolicyManager / FILE_OPERATIONS, TTL) | **нет** |
| Диктовка | ✔ (PRO) | — | — |

Вывод: требование «голос вызывает тот же handler, что и текст» сейчас выполнено **частично (PARTIAL)**:
общие сервисы есть, но маршрутизация продублирована и разошлась.

### 2.5 Схема обращения к Knowledge Library

```
voice conversation worker
  → KnowledgeSearchService.context_bundle(text, 6)   # VERIFIED/TESTED карточки, score ≥ 0.55, multi_source?
  → KnowledgeSearchService.answer(text, history)      # resolver контекста → развлечения → разговорные
                                                      # → индексы (score ≥ 0.72, VERIFIED/TESTED) → энциклопедия
  (edition_service.gate_knowledge_service скрывает библиотечные карточки в Lite)
  ├─ одиночный ответ → дословно озвучивается (без LLM), GUIDED_SESSIONS.remember(...)
  └─ multi_source → карточки (до 900 симв. каждая) уходят в system prompt LLM
Пошаговый диалог: GUIDED_SESSIONS.handle/choose/ingredient_query + KnowledgeSearchService.recipes()
Текстовый чат: Knowledge не вызывается (PRESENT, покрыто test_chat_modes).
HTTP /knowledge/* — отдельный роутер под feature `knowledge_library` (каталог/поиск, не чат).
```

---

## 3. Найденные проблемы

Приоритет: **P1** мешает естественному разговору или даёт неверное состояние; **P2** надёжность; **P3** качество.

| # | P | Проблема | Где |
|---|---|---|---|
| V-01 | P1 | Перебить можно только стоп-словом из фиксированной грамматики. Пока Jarvis говорит (включая WAV-«акк» перед ответом модели), основной распознаватель глухой — новая реплика пользователя **теряется**. | `_run_vad_*` колбэки, `_barge_in_loop` |
| V-02 | P1 | Barge-in/Stop не отменяют генерацию: если LLM ещё думает, ответ старого turn придёт позже, будет сохранён и **озвучен после перебивания**. TTSQueue не знает turn_id. | `_interrupt_speech`, `_respond_conversationally`, `TTSQueue` |
| V-03 | P1 | Ответ сохраняется в чат как полностью произнесённый **до** начала речи; при перебивании статус «interrupted» не ставится, непроизнесённый хвост остаётся в контексте модели. В `chat_messages` нет поля статуса. | `_persist_voice_assistant`, `chat_store` |
| V-04 | P1 | Нет отдельной операции «остановить текущий turn»: есть только «закрыть всю сессию» (`/voice/stop`). Stop в UI = закрытие Voice Mode. | `api/routers/voice.py` |
| V-05 | P1 | Все команды и детерминированные ответы выполняются **в потоке микрофона** синхронно (включая `_say_wav(wait_done=True)` до 180 с) — в это время блоки аудио копятся/выбрасываются, VAD не работает. | `_dispatch_transcript` → `_handle_transcript_inner` |
| V-06 | P1 | Ответ LLM собирается целиком, затем один запрос Fish Audio на весь текст, затем воспроизведение: задержка = LLM + сеть TTS + декод. Нет потоковой выдачи по предложениям. | `_stream_response`, `tts.speak` |
| V-07 | P2 | Нет единой state machine turn: состояние — русская строка `_phase`, её пишут 3+ потока без блокировки, UI угадывает состояние по подстрокам. `VoiceSessionManager.state` почти не обновляется. Несколько владельцев одного состояния. | `_phase`, `voice/controller.py` |
| V-08 | P2 | Общие поля (`_conversation_history`, `_last_error`, `_last_response`, `_active_voice_turn`) меняются из потока микрофона и потока разговора без lock; `_load_conversation_context(force=True)` очищает историю, пока worker её читает. | `voice_runtime.py` |
| V-09 | P2 | End-of-turn — фиксированная тишина ~0.77 с без минимальной длительности речи и без фильтра шума; в ветке faster-whisper нет pre-roll. Константы не откалиброваны на записях. | `VOSK_/WHISPER_TRAILING_SILENCE_BLOCKS` |
| V-10 | P2 | Подтверждение shutdown/reboot в голосе — глобальное состояние `computer_control`, не привязано к чату/сессии; «да» из другого чата подтвердит команду. Голосовое подтверждение опасных действий противоречит рекомендации OpenAI (подтверждение на экране). | `computer_control.run_command` |
| V-11 | P2 | Маршрутизация команд продублирована (п. 2.4): голос не имеет FILE 1.0 и sysadmin-действий planner, использует legacy fuzzy `find_intent`. | `voice_runtime`, `planner_agent` |
| V-12 | P2 | Ошибка поиска в библиотеке не отделена: исключение в Knowledge превращается в «не удалось получить ответ модели». Поиск выполняется дважды (`context_bundle` + `answer`). | `_respond_conversationally` |
| V-13 | P3 | LLM: `num_predict=48` + обрезка до 280 символов — ответы обрываются на полуслове с «…». | `_respond_conversationally` |
| V-14 | P3 | UI опрашивает `/voice/status` каждые 350 мс; один слот `last_transcript/last_response` — промежуточные turn пропускаются; индикатор «говорит» держится по таймерам 3.5/12 с, а не по факту. | `jarvis_ui.py:329`, `_sync_voice_mode_overlay` |
| V-15 | P3 | Метрики есть только частично (`knowledge_ms`, `model_ms`, `tts_queued_ms`): нет времени end-of-speech, STT, первого аудио, реакции на перебивание и Stop. | `_last_turn_metrics` |
| V-16 | P3 | `sd.stop()` глобален для процесса — останавливает любой звук Jarvis, не только текущий ответ. | `voice_player`, `tts` |

Что уже хорошо и сохраняется: идемпотентные id сообщений `voice:{turn}:user|assistant`; проверка
принадлежности чату/сессии перед записью ответа; latest-turn-wins очередь; 409 без пустых чатов;
отказ записи в старый чат после смены; SLEEP/WAKE; запись ошибки turn в чат текстом «⚠ …».

---

## 4. Функции, которые нельзя сломать (регрессионный baseline)

1. Knowledge Library только в голосе: `context_bundle` + `answer`, VERIFIED/TESTED-фильтр, edition-gating Lite/PRO, пошаговый диалог и рецепты, готовые Fish WAV для развлечений, smalltalk/news WAV.
2. Текстовый чат без библиотеки (`test_chat_modes`).
3. Команды голосом: время/дата, APP_COMMANDS, плагины, Figma, Telegram-контакт, открыть/закрыть приложение, инструменты Windows, `computer_control` (музыка, звук, погода, курс, поиск, скриншот, shutdown/reboot с подтверждением), диктовка (PRO).
4. Wake-слова и алиасы Vosk, follow-up окно без повторного wake, SLEEP/WAKE, прощание.
5. Barge-in на стоп-слова с эхо-защитой (тред «Расширить команды…»).
6. Провайдеры: Ollama (qwen3:4b), FreeLLMAPI и остальные адаптеры через `LocalLLMService`/`provider_adapters`.
7. TTS: Fish Jarvis/Dean, Coqui XTTS fallback, предзаписанные фразы `PHRASE_AUDIO`, модельные «акки».
8. STT: Vosk small (по умолчанию `vosk-silero`), faster-whisper, Silero VAD, RMS-fallback.
9. История: один user и один assistant на turn, `source="voice"`, запрет записи в неактивный чат, 16 последних сообщений как контекст (голос и текст — одна беседа).
10. Отдельная функция записи голосового сообщения (диктовка в composer, `QThread` в `voice/controller.py`) — не трогается.
11. UI: overlay, composer, sidebar-микрофон, визуальный стиль.
12. API-контракты `/voice/start|stop|microphone|status|session/*|models|model|library|knowledge` — сохраняются, новое только добавляется.

Baseline: 107 backend + 21 frontend voice-тестов зелёные на 2026-11-24 (см. §0).

---

## 5. Сравнение архитектур

| Критерий | A. Улучшенная chained | B. Realtime-транспорт + backend Jarvis | C. Full-duplex Voice Mode |
|---|---|---|---|
| Ollama / FreeLLMAPI | ✔ без изменений | ✘ мозг — модель OpenAI; Jarvis только как tools | ✔ если локальный, ✘ если на OpenAI |
| Текущие STT/TTS (Vosk, Whisper, Fish) | ✔ | ✘ заменяются | ✔ локальный вариант |
| Knowledge Library | ✔ тот же путь | через tool-вызовы, нужна обвязка | ✔ |
| Команды | ✔ существующие handlers | через tool-вызовы | ✔ |
| Работа без интернета | ✔ (кроме Fish, есть fallback) | ✘ | ✔ локально |
| Стоимость | 0 сверх текущего | платный Realtime за минуту | 0 (локально) |
| Данные третьим лицам | как сейчас (Fish) | весь голос в OpenAI — **нужно согласие** | как сейчас |
| Задержка | средняя → ниже за счёт стриминга | минимальная | низкая |
| Barge-in | возможен свободный (см. ниже) | нативный | нативный |
| Сложность / риск | низкая–средняя, по частям | высокая, новая зависимость | очень высокая, AEC и переписывание pipeline |

**Рекомендация: вариант A**, доведённый до семантики Realtime по принципам, а не по API.
Он единственный сохраняет локальность, Ollama/FreeLLMAPI, Fish, Knowledge Library и команды,
и его можно внедрять по одному компоненту с измерением. B не делаем обязательным; при желании
позже можно добавить как **опциональный** провайдер транспорта за тем же интерфейсом
(только с отдельным согласием на отправку голоса). C — это направление развития A
(continuous listening + AEC), а не отдельная замена.

---

## 6. Целевая схема (вариант A+)

```
            ┌──────────── VoiceSession (один владелец состояния, lock) ────────────┐
 mic ──► AudioIn (поток) ─► VAD/EndOfTurn ─► Turn(listening→transcribing) ─► STT    │
  ▲        │ всегда слушает, во время речи Jarvis — с echo-gate                      │
  │        └─ speech_started во время speaking ─► interrupt(turn)                    │
  │                                                                                   │
  │  TurnRouter (отдельный поток, НЕ поток микрофона):                               │
  │    clock / guided / commands (единый CommandDispatcher, общий с текстом)         │
  │    → Knowledge (только голос) → LLM stream (с CancelToken)                       │
  │                                                                                   │
  └── AudioOut: SpeechQueue(turn_id) ◄─ TTS по предложениям ◄─ LLM-дельты           │
        играет только чанки текущего turn; считает фактически сыгранные мс            │
 ChatStore: user при commit; assistant при завершении со статусом completed /        │
            interrupted (произнесённая часть) / cancelled / failed                   │
 UI: /voice/status (+ turn state, sequence) — индикаторы из реального состояния      │
```

Ключевые механизмы:

1. **VoiceSession / VoiceTurn** — расширение существующего `VoiceSessionManager` (не новый менеджер):
   `session_id, chat_id, started_at, state, current_turn_id, generation_id, input_state, output_state`;
   turn: `turn_id, session_id, chat_id, user_message_id, assistant_message_id, started_at, completed_at,
   status (listening…failed), cancel_reason, error`. Переходы только через методы под lock; каждое событие
   несёт `(session_id, turn_id, generation_id)` и отбрасывается, если устарело.
2. **CancelToken на turn**: LLM-стрим (уже умеет останавливаться, когда потребитель ушёл — A24-010),
   TTS-запрос, очередь воспроизведения. Разделяем операции: `stop_playback`, `cancel_generation`,
   `cancel_tts`, `end_turn`, `close_session`. Новый endpoint `POST /voice/turn/cancel` (Stop в UI), старый
   `/voice/stop` = закрыть сессию.
3. **Свободный barge-in**: во время речи Jarvis основной VAD продолжает работать; перебиванием считается
   речь пользователя длительностью ≥ N мс выше порога, при этом блоки, совпадающие по времени с собственным
   воспроизведением, отсеиваются echo-gate (сравнение энергии вход/выход + текущий стоп-слово механизм
   как быстрый путь). Полноценный AEC (WebRTC APM) — опционально, отдельным согласованием, если echo-gate
   на реальных колонках окажется недостаточным. С наушниками работает сразу.
4. **Потоковая выдача**: LLM-дельты → разбиение на предложения → TTS по первому предложению сразу,
   остальные — в фоне; текст в чат — по мере готовности (через существующий опрос `/api/messages`
   либо поле в `/voice/status`). Для Fish это несколько HTTP-запросов; нужен замер, что пауза между
   предложениями меньше, чем выигрыш первого звука (комментарий в коде говорит обратное — проверить).
5. **Произнесённая часть**: AudioOut знает, какие предложения сыграны полностью и сколько мс текущего;
   при перебивании сохраняется сыгранный текст + отметка interrupted; в контекст LLM уходит только
   произнесённое (аналог `conversation.item.truncate`).
6. **End-of-turn**: два порога — короткая пауза (продолжаем копить) и конец реплики; минимальная длительность
   речи; отброс сегментов без распознанных слов; «длинная тишина» не порождает turn. Значения — по записям.
7. **Единый CommandDispatcher**: голос и текст вызывают одну функцию маршрутизации команд (clock, plugins,
   figma, app_command, telegram, app control, computer_control intents), planner делегирует ей же. Knowledge
   и guided — вне dispatcher, только в голосовом роутере. Подтверждение опасных команд — per-chat с TTL и
   кнопкой на экране; голосовое «да» оставляем как есть, только привязываем к чату/сессии.
8. **Метрики на turn**: `speech_start → end_of_turn_ms, stt_ms, route_ms, knowledge_ms, first_token_ms,
   first_audio_ms, interrupt_latency_ms, stop_latency_ms` в `last_turn_metrics` + кольцевой буфер 50 turn
   (без текста реплик).

---

## 7. Решения, нужные от владельца на Control Point A

1. **Архитектура A** (улучшенная chained, локальная) — согласовать.
2. **Статус interrupted в истории**. В `chat_messages` нет поля статуса. Варианты:
   (a) без изменения схемы — `source="voice_interrupted"` + сохраняется только произнесённая часть;
   (b) миграция: колонка `status` (меняет схему пользовательской БД — нужно отдельное разрешение).
   Рекомендую (a).
3. **Перебивание любой речью** (а не только стоп-словами). Риск ложных срабатываний на колонках без AEC.
   Рекомендую включить с echo-gate и настройкой «только стоп-слова / любая речь», по умолчанию «любая речь»;
   если на колонках будут ложные срабатывания, переключить настройку по умолчанию на стоп-слова.
4. **Fish по предложениям** (больше запросов к платному API, но быстрее первый звук) — разрешить эксперимент
   с замером до/после.
5. **Объединение маршрутизации команд** (CommandDispatcher) затрагивает `planner_agent.py` и
   `voice_runtime.py`, которые сейчас правят параллельные треды. Предлагаю делать Phase D после того, как
   их правки будут закоммичены.

---

## 8. Предварительный список изменяемых файлов

| Phase | Файлы |
|---|---|
| B (надёжность) | `backend/services/voice_session_manager.py` (turn/state), `backend/services/voice_runtime.py` (cancel token, перенос обработчиков из потока микрофона, lock), `backend/voice_engine/tts_queue.py` (turn-aware очередь), `backend/voice_engine/voice_player.py`, `backend/voice_engine/tts.py` (прерываемое воспроизведение, сыгранные мс), `backend/api/routers/voice.py` (новый `/voice/turn/cancel`, поля статуса), `backend/services/chat_store.py` (только если выбран вариант 2b) |
| C (естественность) | `backend/voice_engine/vad.py` (end-of-turn), `voice_runtime.py` (barge-in любой речью, echo-gate, стриминг по предложениям), `backend/services/llm_service.py` (только если нужен first-token hook) |
| D (интеграция) | новый `backend/services/command_dispatcher.py`, `backend/agents/planner_agent.py`, `backend/services/sysadmin_service.py`, `backend/computer_control.py` (подтверждение per-chat) |
| E (UI) | `frontend/features/voice/controller.py`, `frontend/voice_mode_overlay.py`, `frontend/chat_composer.py` (Stop = отмена turn), без изменения дизайна |
| Тесты | новые `backend/tests/test_voice_turn_lifecycle.py`, `test_voice_cancellation.py`, `test_voice_barge_in_free.py`, `test_voice_streaming_tts.py`, `test_voice_long_dialog.py` (30+ turn на mock/записанных WAV), `test_command_dispatcher_parity.py`; `frontend/tests/test_voice_state_sync.py` |
| Документы | `docs/audit/JARVIS_VOICE_MODE_2_FINAL_REPORT.md` (в конце) |

Ограничения Phase A: живой микрофон, слышимость TTS, Fish Audio, установленный EXE — NOT TESTED.
Тексты параметров semantic/server VAD OpenAI — не подтверждены (страница обрезана).
