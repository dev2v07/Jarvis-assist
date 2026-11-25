# Режим психолога: что нужно от кода Voice 2.0

Контент: `data/Bible/.internal/sources/dialogue/pack_p_psychology.json` (pack P, схема jarvis.dialogue/1, все узлы `mode:"psy_session"`).

1. **Режим сессии.** Вход по `psy.enter.query_patterns`, выход — `psy.exit`. Пока режим активен:
   - DialogueState не сбрасывается по TTL 120 с / 3 хода (пауза до ~10 мин нормальна, офлайн отвечать `psy.listen.silence`);
   - обычные команды и вопросы к энциклопедии не перехватывают свободную речь, кроме явных команд выхода, «стоп», громкости;
   - онлайн: LLM с системным промптом из `llm_hint` текущего узла + резюме прошлых сессий; офлайн: `llm_or:` → заготовленная группа.
2. **Безопасность (приоритет выше всего).** На каждый ход — локальный словарь риска (не хочу жить, покончить, убить себя, порезать себя, нет смысла жить, исчезнуть навсегда и т.п.) → немедленно `group:psy.safety.check`, затем `psy.safety.*`. Также при `mood_before` 0–2. Ветка `psy.safety.urgent` не уходит в другие темы, пока человек не подтвердит, что связался с помощью. Онлайн-модели запрещено обходить эту ветку.
3. **Слоты сессии:** mood_before, mood_after, topic, technique, situation, emotion, emotion_before/after, hot_thought, balanced_thought, activity, insight, homework, importance, when (→ существующий needs_slot reminder).
4. **Память сессий** (общая память Voice 2.0, только локально): запись `{date, mood_before, mood_after, topic, technique, insight, homework}`. Используется в `psy.recall` ({last_topic}, {last_homework}) и `psy.refer.repeat` (mood_before ≤ 3 три сессии подряд). Команда «забудь наши сессии» — удалить все записи. Первая сессия — показать `psy.frame_first`, дальше пропускать.
5. **Ссылки на другие пакеты:** `node:diag.mood_anxious.breath` (пакет D4), `command:reminder.create`.
6. **audio_status RUNTIME_TTS** — шаблоны с подстановкой, без WAV.
7. Узлы psy.* не индексируются семантическим поиском вне режима, кроме триггеров входа.

## Правки после замечаний Voice 2.0 (25.11)
- В корне pack_p: `risk_lexicon` = `{direct:[...], indirect:[...]}`; `risk_route` (indirect) = `group:psy.safety.check`, `risk_route_direct` (direct) = `group:psy.safety.now`. Работает везде, модель не вызывается.
- Номера помощи: `psy.safety.phones` (РФ: 112; 8-800-333-44-34 взрослые, единый телефон доверия, бесплатно; 8-800-2000-122 дети и подростки, бесплатно, круглосуточно), `psy.safety.phones_kz` (112; 111 контакт-центр, круглосуточно; 150 дети и молодёжь, по будням 9–18), `psy.safety.phones_other` (местная экстренная служба / 112). Поле `display` — номера для экрана. Выбор по региону, при неизвестном — РФ + other.
- `psy.safety.stay` / `psy.safety.after` — удержание, пока человек не подтвердит, что связался с помощью.
- `psy.enter` expects free; выход `psy.exit` + стоп / выход из режима / хватит.
- У каждой группы с шаблоном есть вариант без шаблона (проверяется сборщиком).
- `psy.forget.confirm` (yes_no) → `psy.forget.done` / `psy.forget.cancel`.
- `slot:"mood_before"` / `slot:"mood_after"`, `slot_range:[0,10]`.
- Сценарий D4 `diag.mood_crisis` теперь перекрывается словарём риска; при срабатывании берите psy.safety.*.
