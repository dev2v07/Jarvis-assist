# JAR-ARCH-02 — решение по пакетам `platform` и `services`

Дата: 2026-11-21

## Требование

Целевая структура предполагала `frontend/platform` и `frontend/services`.

## Конфликты

1. `platform` — стандартный модуль Python. Пакет `frontend/platform`, импортируемый
   как top-level `platform`, перекрыл бы stdlib и мог сломать PyInstaller,
   сторонние библиотеки и собственные проверки.
2. `services` — уже занят `backend/services`; `JarvisUI` импортирует
   `services.storage_registry`. Создание top-level `frontend/services` сделало бы
   импорт `services` неоднозначным и могло направить backend-импорты в frontend.
3. Корректный вариант — пакет `frontend.*` (`frontend.platform`,
   `frontend.services`), но текущие модули импортируются как `app.*`, `features.*`,
   `pages.*`; для перехода нужно одновременно переписать все импорты, launcher,
   PyInstaller `pathex`/hiddenimports и тестовые PYTHONPATH. Частичное создание
   таких каталогов дало бы мёртвые или конфликтующие пакеты.

## Принятое решение

Не создавать top-level `platform`/`services`. Ответственности разделены по
фактическим интерфейсам:

| Целевая ответственность | Фактический модуль |
|---|---|
| platform/window | `frontend/features/window/controller.py`, `frontend/features/window/lifecycle.py` |
| platform/tray | `frontend/tray_manager.py`, `WindowLifecycleMixin` |
| services/network | `frontend/app/network.py` |
| services/voice status/dictation | `frontend/features/voice/status_client.py`, `dictation.py`, `controller.py` |
| services/weather | `frontend/features/weather/controller.py` |
| app paths/API/theme | `frontend/app/paths.py`, `api.py`, `theme.py`, `diagnostics.py` |

Это не простые каталоги-заглушки: каждый модуль имеет собственный публичный
интерфейс (mixin/функции/класс), который используется `JarvisUI`.

## Если понадобится буквальная структура

Отдельная миграция должна:

1. добавить `frontend/__init__.py` и импортировать всё как `frontend.*`;
2. добавить корень проекта в `sys.path` в `launch_jarvis.py` и frozen bootstrap;
3. переписать `app.*`/`features.*`/`pages.*` импорты и hiddenimports;
4. прогнать полный backend/frontend suite и installer smoke.

До этого изменения буквальные top-level `platform`/`services` считаются
небезопасными и не используются.
