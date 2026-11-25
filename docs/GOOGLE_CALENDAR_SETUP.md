# Подключение Google Календаря к Jarvis

Нужно один раз, около 10 минут. Ключ остаётся на вашем компьютере, токены доступа хранятся зашифрованными (Windows DPAPI).

## 1. Проект в Google Cloud
1. Откройте https://console.cloud.google.com/ и войдите тем Google-аккаунтом, чей календарь нужен.
2. Вверху нажмите выбор проекта → **New Project** (Новый проект), назовите, например, `Jarvis`, нажмите **Create**.

## 2. Включить Calendar API
1. Меню ☰ → **APIs & Services** → **Library**.
2. Найдите **Google Calendar API** → **Enable**.

## 3. Экран согласия
1. **APIs & Services** → **OAuth consent screen** (или **Google Auth Platform → Branding**).
2. Тип пользователя: **External** → **Create**.
3. Название приложения: `Jarvis`, почта поддержки и почта разработчика — ваша. Сохраните.
4. Раздел **Audience** / **Test users** → **Add users** → добавьте свою Gmail-почту. Сохраните.
   (Приложение остаётся в режиме «Testing» — для личного использования этого достаточно.)

## 4. Ключ (OAuth client)
1. **APIs & Services** → **Credentials** → **Create credentials** → **OAuth client ID**.
2. Application type: **Desktop app**, имя `Jarvis Desktop` → **Create**.
3. В окне нажмите **Download JSON**.
4. Переименуйте скачанный файл в `google_calendar_client.json` и положите в папку:
   `C:\projects\Jarvis\backend\config\`

## 5. Подключение
1. Перезапустите Jarvis.
2. Скажите или напишите: **«Подключи календарь»**.
3. Откроется браузер: выберите аккаунт → «Продолжить» (Google предупредит, что приложение не проверено — это ваше собственное приложение, нажмите «Продолжить») → разрешите доступ к событиям календаря.
4. Jarvis ответит: «Google Календарь подключён, сэр».

## Команды
- «Что у меня сегодня?», «Что у меня завтра?», «Что в календаре?»
- «Добавь в календарь созвон с командой завтра в 15»
- «Создай встречу стоматолог через 2 дня в 10»

Отключить: удалите файл `C:\projects\Jarvis\backend\config\google_calendar.dpapi`.
