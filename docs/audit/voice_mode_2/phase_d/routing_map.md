Итог по 254 фразам — OK: 112, текст ✗: 83, оба ✗: 32, голос ✗: 27

| # | Фраза | Ожидаемая команда | Голос сейчас | Текст сейчас | Новый общий маршрут | Риск | Подтв. | Итог сейчас |
|---|---|---|---|---|---|---|---|---|
| 1 | включи игровой режим | gaming_mode_on | app_control.open | sysadmin:launch_app | `mode.gaming.on` | state | нет | оба ✗ |
| 2 | перейди в игровой режим | gaming_mode_on | legacy:gaming_mode_on | разговор (модель) | `mode.gaming.on` | state | нет | текст ✗ |
| 3 | запусти игровой режим | gaming_mode_on | app_control.open | sysadmin:launch_app | `mode.gaming.on` | state | нет | оба ✗ |
| 4 | я хочу поиграть | gaming_mode_on | legacy:gaming_mode_on | разговор (модель) | `mode.gaming.on` | state | нет | текст ✗ |
| 5 | переключись на телевизор | gaming_mode_on | app_command:focus | sysadmin:app_command | `mode.gaming.on` | state | нет | оба ✗ |
| 6 | включи режим игры | gaming_mode_on | app_control.open | sysadmin:launch_app | `mode.gaming.on` | state | нет | оба ✗ |
| 7 | давай играть | gaming_mode_on | legacy:gaming_mode_on | разговор (модель) | `mode.gaming.on` | state | нет | текст ✗ |
| 8 | выключи игровой режим | gaming_mode_off | close_app | разговор (модель) | `mode.gaming.off` | state | нет | оба ✗ |
| 9 | отключи игровой режим | gaming_mode_off | legacy:gaming_mode_off | разговор (модель) | `mode.gaming.off` | state | нет | текст ✗ |
| 10 | выйди из игрового режима | gaming_mode_off | legacy:gaming_mode_off | разговор (модель) | `mode.gaming.off` | state | нет | текст ✗ |
| 11 | вернись в рабочий режим | gaming_mode_off | legacy:gaming_mode_off | разговор (модель) | `mode.gaming.off` | state | нет | текст ✗ |
| 12 | переключись на компьютер | gaming_mode_off | app_command:focus | sysadmin:app_command | `mode.gaming.off` | state | нет | оба ✗ |
| 13 | обратно на компьютер | gaming_mode_off | legacy:gaming_mode_off | разговор (модель) | `mode.gaming.off` | state | нет | текст ✗ |
| 14 | рабочий режим | gaming_mode_off | legacy:gaming_mode_off | разговор (модель) | `mode.gaming.off` | state | нет | текст ✗ |
| 15 | рабочее пространство | gaming_mode_off | legacy:gaming_mode_off | разговор (модель) | `mode.gaming.off` | state | нет | текст ✗ |
| 16 | включи музыку | music | legacy:music | web:open_url | `media.music.open` | safe | нет | OK |
| 17 | давай музыку | music | legacy:music | разговор (модель) | `media.music.open` | safe | нет | текст ✗ |
| 18 | поставь музыку | music | legacy:music | web:open_url | `media.music.open` | safe | нет | OK |
| 19 | хочу музыку | music | legacy:music | разговор (модель) | `media.music.open` | safe | нет | текст ✗ |
| 20 | включи что нибудь послушать | music | app_control.open | sysadmin:launch_app | `media.music.open` | safe | нет | текст ✗ |
| 21 | давай что нибудь послушаем | music | legacy:music | разговор (модель) | `media.music.open` | safe | нет | текст ✗ |
| 22 | открой музыку | music | legacy:music | web:open_url | `media.music.open` | safe | нет | OK |
| 23 | врубай музыку | music | legacy:music | web:open_url | `media.music.open` | safe | нет | OK |
| 24 | следующий трек | music_next | legacy:music_next | разговор (модель) | `media.next` | state | нет | текст ✗ |
| 25 | следующая песня | music_next | legacy:music_next | разговор (модель) | `media.next` | state | нет | текст ✗ |
| 26 | следующая мелодия | music_next | legacy:music_next | разговор (модель) | `media.next` | state | нет | текст ✗ |
| 27 | переключи трек | music_next | legacy:music_next | разговор (модель) | `media.next` | state | нет | текст ✗ |
| 28 | переключи песню | music_next | legacy:music_next | разговор (модель) | `media.next` | state | нет | текст ✗ |
| 29 | следующий трек пожалуйста | music_next | legacy:music_next | разговор (модель) | `media.next` | state | нет | текст ✗ |
| 30 | давай следующий трек | music_next | legacy:music_next | разговор (модель) | `media.next` | state | нет | текст ✗ |
| 31 | предыдущий трек | music_prev | legacy:music_prev | разговор (модель) | `media.prev` | state | нет | текст ✗ |
| 32 | предыдущая песня | music_prev | legacy:music_prev | разговор (модель) | `media.prev` | state | нет | текст ✗ |
| 33 | предыдущая мелодия | music_prev | legacy:music_prev | разговор (модель) | `media.prev` | state | нет | текст ✗ |
| 34 | верни прошлый трек | music_prev | app_command:windowed | sysadmin:app_command | `media.prev` | state | нет | оба ✗ |
| 35 | верни предыдущий трек | music_prev | app_command:windowed | sysadmin:app_command | `media.prev` | state | нет | оба ✗ |
| 36 | переключи на прошлый трек | music_prev | app_command:focus | sysadmin:app_command | `media.prev` | state | нет | оба ✗ |
| 37 | верни то что играло | music_prev | app_command:windowed | sysadmin:app_command | `media.prev` | state | нет | оба ✗ |
| 38 | выключи музыку | music_off | close_app | разговор (модель) | `media.stop` | state | нет | оба ✗ |
| 39 | отключи музыку | music_off | legacy:music_off | разговор (модель) | `media.stop` | state | нет | текст ✗ |
| 40 | останови музыку | music_off | close_app | разговор (модель) | `media.stop` | state | нет | оба ✗ |
| 41 | хватит музыки | music_off | legacy:music_off | разговор (модель) | `media.stop` | state | нет | текст ✗ |
| 42 | убери музыку | music_off | legacy:music_off | разговор (модель) | `media.stop` | state | нет | текст ✗ |
| 43 | закрой музыку | music_off | legacy:music_off | sysadmin:close_app | `media.stop` | state | нет | OK |
| 44 | сохрани трек | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 45 | сохрани песню | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 46 | мне нравится трек | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 47 | мне нравится песня | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 48 | добавь трек в избранное | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 49 | добавь песню в избранное | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 50 | лайкни трек | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 51 | лайкни песню | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 52 | добавь то что сейчас играет в избранное | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 53 | запомни этот трек | music_save | legacy:music_save | разговор (модель) | `media.save_track` | state | нет | текст ✗ |
| 54 | открой браузер | open_browser | legacy:open_browser | web:open_url | `app.open:browser` | safe | нет | OK |
| 55 | запусти браузер | open_browser | legacy:open_browser | web:open_url | `app.open:browser` | safe | нет | OK |
| 56 | открой гугл хром | open_browser | app_control.open | sysadmin:launch_app | `app.open:browser` | safe | нет | OK |
| 57 | запусти гугл хром | open_browser | app_control.open | sysadmin:launch_app | `app.open:browser` | safe | нет | OK |
| 58 | открой chrome | open_browser | app_control.open | sysadmin:launch_app | `app.open:browser` | safe | нет | OK |
| 59 | закрой браузер | close_browser | legacy:close_browser | разговор (модель) | `app.close:browser` | state | да | текст ✗ |
| 60 | закрой гугл хром | close_browser | close_app | sysadmin:close_app | `app.close:browser` | state | да | OK |
| 61 | закрой chrome | close_browser | close_app | sysadmin:close_app | `app.close:browser` | state | да | OK |
| 62 | выключи браузер | close_browser | close_app | разговор (модель) | `app.close:browser` | state | да | текст ✗ |
| 63 | открой гугл | open_google | app_control.open | sysadmin:launch_app | `web.open:google` | safe | нет | OK |
| 64 | запусти гугл | open_google | app_control.open | sysadmin:launch_app | `web.open:google` | safe | нет | OK |
| 65 | открой google | open_google | app_control.open | sysadmin:launch_app | `web.open:google` | safe | нет | OK |
| 66 | найди в гугле | open_google | app_command:web_search | sysadmin:app_command | `web.open:google` | safe | нет | оба ✗ |
| 67 | открой ютуб | open_youtube | legacy:open_youtube | web:open_url | `web.open:youtube` | safe | нет | OK |
| 68 | запусти ютуб | open_youtube | legacy:open_youtube | web:open_url | `web.open:youtube` | safe | нет | OK |
| 69 | открой youtube | open_youtube | legacy:open_youtube | web:open_url | `web.open:youtube` | safe | нет | OK |
| 70 | включи youtube | open_youtube | legacy:open_youtube | web:open_url | `web.open:youtube` | safe | нет | OK |
| 71 | открой яндекс музыку | open_music_service | legacy:open_music_service | web:open_url | `media.music.open` | safe | нет | OK |
| 72 | включи яндекс музыку | open_music_service | legacy:open_music_service | web:open_url | `media.music.open` | safe | нет | OK |
| 73 | открой сервис музыки | open_music_service | legacy:open_music_service | разговор (модель) | `media.music.open` | safe | нет | текст ✗ |
| 74 | включи сервис музыки | open_music_service | legacy:open_music_service | разговор (модель) | `media.music.open` | safe | нет | текст ✗ |
| 75 | открой cubase | open_cubase | app_control.open | sysadmin:launch_app | `app.open:cubase` | safe | нет | OK |
| 76 | запусти cubase | open_cubase | app_control.open | sysadmin:launch_app | `app.open:cubase` | safe | нет | OK |
| 77 | открой кубейс | open_cubase | app_control.open | sysadmin:launch_app | `app.open:cubase` | safe | нет | OK |
| 78 | запусти кубейс | open_cubase | app_control.open | sysadmin:launch_app | `app.open:cubase` | safe | нет | OK |
| 79 | открой кубейс тринадцать | open_cubase | app_control.open | sysadmin:launch_app | `app.open:cubase` | safe | нет | OK |
| 80 | запусти кубейс тринадцать | open_cubase | app_control.open | sysadmin:launch_app | `app.open:cubase` | safe | нет | OK |
| 81 | открой программу для записи | open_cubase | app_control.open | sysadmin:launch_app | `app.open:cubase` | safe | нет | OK |
| 82 | запусти студию | open_cubase | app_control.open | sysadmin:launch_app | `app.open:cubase` | safe | нет | OK |
| 83 | включи звук | sound_on | app_control.open | sysadmin:unmute | `audio.unmute` | state | нет | голос ✗ |
| 84 | верни звук | sound_on | legacy:sound_on | sysadmin:unmute | `audio.unmute` | state | нет | OK |
| 85 | режим со звуком | sound_on | legacy:sound_on | разговор (модель) | `audio.unmute` | state | нет | текст ✗ |
| 86 | включи звук обратно | sound_on | app_control.open | sysadmin:unmute | `audio.unmute` | state | нет | голос ✗ |
| 87 | выключи звук | sound_off | legacy:sound_off | sysadmin:mute | `audio.mute` | state | нет | OK |
| 88 | отключи звук | sound_off | legacy:sound_off | sysadmin:mute | `audio.mute` | state | нет | OK |
| 89 | беззвучный режим | sound_off | legacy:sound_off | разговор (модель) | `audio.mute` | state | нет | текст ✗ |
| 90 | режим без звука | sound_off | legacy:sound_off | разговор (модель) | `audio.mute` | state | нет | текст ✗ |
| 91 | переключи на динамики | switch_to_dynamics | app_command:focus | sysadmin:app_command | `audio.output.speakers` | state | нет | оба ✗ |
| 92 | включи динамики | switch_to_dynamics | app_control.open | sysadmin:launch_app | `audio.output.speakers` | state | нет | оба ✗ |
| 93 | перейди на динамики | switch_to_dynamics | legacy:switch_to_dynamics | разговор (модель) | `audio.output.speakers` | state | нет | текст ✗ |
| 94 | звук в динамики | switch_to_dynamics | legacy:switch_to_dynamics | разговор (модель) | `audio.output.speakers` | state | нет | текст ✗ |
| 95 | переключи звук на колонки | switch_to_dynamics | legacy:switch_to_dynamics | разговор (модель) | `audio.output.speakers` | state | нет | текст ✗ |
| 96 | включи колонки | switch_to_dynamics | app_control.open | sysadmin:launch_app | `audio.output.speakers` | state | нет | оба ✗ |
| 97 | звук на колонки | switch_to_dynamics | legacy:switch_to_dynamics | разговор (модель) | `audio.output.speakers` | state | нет | текст ✗ |
| 98 | переключи на наушники | switch_to_headphones | app_command:focus | sysadmin:app_command | `audio.output.headphones` | state | нет | оба ✗ |
| 99 | включи наушники | switch_to_headphones | app_control.open | sysadmin:launch_app | `audio.output.headphones` | state | нет | оба ✗ |
| 100 | перейди на наушники | switch_to_headphones | legacy:switch_to_headphones | разговор (модель) | `audio.output.headphones` | state | нет | текст ✗ |
| 101 | звук в наушники | switch_to_headphones | legacy:switch_to_headphones | разговор (модель) | `audio.output.headphones` | state | нет | текст ✗ |
| 102 | переключи звук на наушники | switch_to_headphones | legacy:switch_to_headphones | разговор (модель) | `audio.output.headphones` | state | нет | текст ✗ |
| 103 | переключи на кракены | switch_to_headphones | app_command:focus | sysadmin:app_command | `audio.output.headphones` | state | нет | оба ✗ |
| 104 | включи кракены | switch_to_headphones | app_control.open | sysadmin:launch_app | `audio.output.headphones` | state | нет | оба ✗ |
| 105 | открой телеграм | open_telegram | legacy:open_telegram | sysadmin:launch_app | `app.open:telegram` | safe | нет | OK |
| 106 | запусти телеграм | open_telegram | legacy:open_telegram | sysadmin:launch_app | `app.open:telegram` | safe | нет | OK |
| 107 | открой telegram | open_telegram | legacy:open_telegram | sysadmin:launch_app | `app.open:telegram` | safe | нет | OK |
| 108 | включи телеграм | open_telegram | legacy:open_telegram | sysadmin:launch_app | `app.open:telegram` | safe | нет | OK |
| 109 | открой дискорд | open_discord | legacy:open_discord | sysadmin:launch_app | `app.open:discord` | safe | нет | OK |
| 110 | запусти дискорд | open_discord | legacy:open_discord | sysadmin:launch_app | `app.open:discord` | safe | нет | OK |
| 111 | открой discord | open_discord | app_control.open | sysadmin:launch_app | `app.open:discord` | safe | нет | OK |
| 112 | включи дискорд | open_discord | legacy:open_discord | sysadmin:launch_app | `app.open:discord` | safe | нет | OK |
| 113 | открой стим | open_steam | app_control.open | sysadmin:launch_app | `app.open:steam` | safe | нет | OK |
| 114 | запусти стим | open_steam | app_control.open | sysadmin:launch_app | `app.open:steam` | safe | нет | OK |
| 115 | запусти steam | open_steam | app_control.open | sysadmin:launch_app | `app.open:steam` | safe | нет | OK |
| 116 | включи стим | open_steam | app_control.open | sysadmin:launch_app | `app.open:steam` | safe | нет | OK |
| 117 | запусти игру | open_steam | app_control.open | sysadmin:launch_app | `app.open:steam` | safe | нет | OK |
| 118 | покажи погоду | weather | legacy:weather | разговор (модель) | `info.weather` | safe | нет | текст ✗ |
| 119 | какая погода | weather | legacy:weather | разговор (модель) | `info.weather` | safe | нет | текст ✗ |
| 120 | открой погоду | weather | app_control.open | sysadmin:launch_app | `info.weather` | safe | нет | текст ✗ |
| 121 | погода сегодня | weather | legacy:weather | разговор (модель) | `info.weather` | safe | нет | текст ✗ |
| 122 | прогноз погоды | weather | legacy:weather | разговор (модель) | `info.weather` | safe | нет | текст ✗ |
| 123 | курс доллара | currency_dollar | legacy:currency_dollar | разговор (модель) | `info.currency` | safe | нет | текст ✗ |
| 124 | сколько стоит доллар | currency_dollar | legacy:currency_dollar | разговор (модель) | `info.currency` | safe | нет | текст ✗ |
| 125 | доллар сегодня | currency_dollar | legacy:currency_dollar | разговор (модель) | `info.currency` | safe | нет | текст ✗ |
| 126 | курс usd | currency_dollar | legacy:currency_dollar | разговор (модель) | `info.currency` | safe | нет | текст ✗ |
| 127 | найди | google_search | legacy:google_search | разговор (модель) | `web.search` | safe | нет | текст ✗ |
| 128 | поищи | google_search | legacy:google_search | разговор (модель) | `web.search` | safe | нет | текст ✗ |
| 129 | загугли | google_search | legacy:google_search | разговор (модель) | `web.search` | safe | нет | текст ✗ |
| 130 | найди в интернете | google_search | app_command:web_search | sysadmin:app_command | `web.search` | safe | нет | OK |
| 131 | поищи в интернете | google_search | app_command:web_search | sysadmin:app_command | `web.search` | safe | нет | OK |
| 132 | покажи рабочий стол | show_desktop | legacy:show_desktop | разговор (модель) | `window.show_desktop` | safe | нет | текст ✗ |
| 133 | рабочий стол | show_desktop | legacy:show_desktop | разговор (модель) | `window.show_desktop` | safe | нет | текст ✗ |
| 134 | сверни все окна | show_desktop | app_command:minimize_all | sysadmin:app_command | `window.show_desktop` | safe | нет | OK |
| 135 | покажи десктоп | show_desktop | legacy:show_desktop | разговор (модель) | `window.show_desktop` | safe | нет | текст ✗ |
| 136 | закрой окно | close_window | legacy:close_window | разговор (модель) | `window.close_active` | state | нет | текст ✗ |
| 137 | закрыть окно | close_window | close_app | разговор (модель) | `window.close_active` | state | нет | оба ✗ |
| 138 | закрой текущее окно | close_window | close_app | sysadmin:close_app | `window.close_active` | state | нет | голос ✗ |
| 139 | сделай скрин | screenshot | app_command:screenshot | sysadmin:app_command | `app_command.screenshot` | safe | нет | OK |
| 140 | сделай скриншот | screenshot | app_command:screenshot | sysadmin:app_command | `app_command.screenshot` | safe | нет | OK |
| 141 | скриншот | screenshot | app_command:screenshot | sysadmin:app_command | `app_command.screenshot` | safe | нет | OK |
| 142 | сфотографируй экран | screenshot | legacy:screenshot | vision:screenshot | `app_command.screenshot` | safe | нет | OK |
| 143 | напомни | reminder | legacy:reminder | разговор (модель) | `reminder.create (не реализовано — только печать)` | safe | нет | текст ✗ |
| 144 | напомни мне | reminder | legacy:reminder | разговор (модель) | `reminder.create (не реализовано — только печать)` | safe | нет | текст ✗ |
| 145 | поставь напоминание | reminder | legacy:reminder | разговор (модель) | `reminder.create (не реализовано — только печать)` | safe | нет | текст ✗ |
| 146 | выключи компьютер | shutdown | close_app | sysadmin:shutdown | `power.shutdown` | critical | да | голос ✗ |
| 147 | выключи пк | shutdown | close_app | sysadmin:shutdown | `power.shutdown` | critical | да | голос ✗ |
| 148 | завершение работы | shutdown | legacy:shutdown | разговор (модель) | `power.shutdown` | critical | да | текст ✗ |
| 149 | выключи систему | shutdown | close_app | разговор (модель) | `power.shutdown` | critical | да | оба ✗ |
| 150 | перезагрузи компьютер | reboot | legacy:reboot | sysadmin:reboot | `power.reboot` | critical | да | OK |
| 151 | перезагрузка компьютера | reboot | legacy:reboot | sysadmin:reboot | `power.reboot` | critical | да | OK |
| 152 | перезагрузи систему | reboot | legacy:reboot | разговор (модель) | `power.reboot` | critical | да | текст ✗ |
| 153 | выключись | False | разговор (библиотека→модель) | разговор (модель) | `?` | ? | ? | оба ✗ |
| 154 | завершить работу | False | разговор (библиотека→модель) | разговор (модель) | `?` | ? | ? | оба ✗ |
| 155 | завершай работу | False | разговор (библиотека→модель) | разговор (модель) | `?` | ? | ? | оба ✗ |
| 156 | отключись | False | разговор (библиотека→модель) | разговор (модель) | `?` | ? | ? | оба ✗ |
| 157 | закрывайся | False | разговор (библиотека→модель) | разговор (модель) | `?` | ? | ? | оба ✗ |
| 158 | пора спать | False | разговор (библиотека→модель) | разговор (модель) | `?` | ? | ? | оба ✗ |
| 159 | заверши работу | False | разговор (библиотека→модель) | разговор (модель) | `?` | ? | ? | оба ✗ |
| 160 | спасибо | thanks | разговор (библиотека→модель) | разговор (модель) | `conversation` | — | нет | OK |
| 161 | благодарю | thanks | разговор (библиотека→модель) | разговор (модель) | `conversation` | — | нет | OK |
| 162 | молодец | thanks | разговор (библиотека→модель) | разговор (модель) | `conversation` | — | нет | OK |
| 163 | отличная работа | thanks | разговор (библиотека→модель) | разговор (модель) | `conversation` | — | нет | OK |
| 164 | хорошая работа | thanks | разговор (библиотека→модель) | разговор (модель) | `conversation` | — | нет | OK |
| 165 | ты крут | thanks | разговор (библиотека→модель) | разговор (модель) | `conversation` | — | нет | OK |
| 166 | ты супер | thanks | разговор (библиотека→модель) | разговор (модель) | `conversation` | — | нет | OK |
| 167 | ты дурак | stupid | legacy:stupid | разговор (модель) | `conversation` | — | нет | OK |
| 168 | ты тупой | stupid | legacy:stupid | разговор (модель) | `conversation` | — | нет | OK |
| 169 | ты глупый | stupid | legacy:stupid | разговор (модель) | `conversation` | — | нет | OK |
| 170 | ты дебил | stupid | legacy:stupid | разговор (модель) | `conversation` | — | нет | OK |
| 171 | открой папку | open_folder | legacy:open_folder | files:file_operation | `files.open_folder` | safe | нет | OK |
| 172 | открой каталог | open_folder | legacy:open_folder | files:file_operation | `files.open_folder` | safe | нет | OK |
| 173 | найди папку | open_folder | legacy:open_folder | files:file_operation | `files.open_folder` | safe | нет | OK |
| 174 | покажи папку | open_folder | legacy:open_folder | files:file_operation | `files.open_folder` | safe | нет | OK |
| 175 | перейди в папку | open_folder | legacy:open_folder | sysadmin:open_folder | `files.open_folder` | safe | нет | OK |
| 176 | мне нужна папка | open_folder | legacy:open_folder | разговор (модель) | `files.open_folder` | safe | нет | текст ✗ |
| 177 | открой библию | open_bible | app_control.open | sysadmin:launch_app | `web.open:bible` | safe | нет | OK |
| 178 | открой перевод нового мира | open_bible | app_control.open | sysadmin:launch_app | `web.open:bible` | safe | нет | OK |
| 179 | открой библию в русском переводе | open_bible | app_control.open | sysadmin:launch_app | `web.open:bible` | safe | нет | OK |
| 180 | найди библию | open_bible | legacy:open_bible | разговор (модель) | `web.open:bible` | safe | нет | текст ✗ |
| 181 | открой сайт jw org | open_bible | legacy:open_bible | разговор (модель) | `web.open:bible` | safe | нет | текст ✗ |
| 182 | открой ежедневный библейский текст | open_bible | app_control.open | sysadmin:launch_app | `web.open:bible` | safe | нет | OK |
| 183 | открой параметры windows | open_system_settings | legacy:open_system_settings | sysadmin:open_settings | `system.open_tool (settings/task/device/disk)` | safe | нет | OK |
| 184 | открой панель управления | open_system_settings | app_control.open | sysadmin:launch_app | `system.open_tool (settings/task/device/disk)` | safe | нет | оба ✗ |
| 185 | открой диспетчер задач | open_system_settings | app_control.open_tool | sysadmin:open_task_manager | `system.open_tool (settings/task/device/disk)` | safe | нет | голос ✗ |
| 186 | открой диспетчер устройств | open_system_settings | app_control.open_tool | sysadmin:open_device_manager | `system.open_tool (settings/task/device/disk)` | safe | нет | голос ✗ |
| 187 | открой управление дисками | open_system_settings | app_control.open_tool | sysadmin:open_disk_management | `system.open_tool (settings/task/device/disk)` | safe | нет | голос ✗ |
| 188 | открой компьютер | open_computer | legacy:open_computer | sysadmin:launch_app | `shell.open_this_pc` | safe | нет | OK |
| 189 | открой мой компьютер | open_computer | legacy:open_computer | sysadmin:launch_app | `shell.open_this_pc` | safe | нет | OK |
| 190 | открой этот компьютер | open_computer | legacy:open_computer | sysadmin:launch_app | `shell.open_this_pc` | safe | нет | OK |
| 191 | покажи компьютер | open_computer | legacy:open_computer | разговор (модель) | `shell.open_this_pc` | safe | нет | текст ✗ |
| 192 | открой проводник | open_computer | legacy:open_computer | sysadmin:launch_app | `shell.open_this_pc` | safe | нет | OK |
| 193 | запусти проводник | open_computer | legacy:open_computer | sysadmin:launch_app | `shell.open_this_pc` | safe | нет | OK |
| 194 | открой explorer | open_computer | legacy:open_computer | sysadmin:launch_app | `shell.open_this_pc` | safe | нет | OK |
| 195 | закрой компьютер | close_explorer | close_app | sysadmin:close_app | `window.close_explorer` | state | нет | голос ✗ |
| 196 | закрой мой компьютер | close_explorer | close_app | sysadmin:close_app | `window.close_explorer` | state | нет | голос ✗ |
| 197 | закрой этот компьютер | close_explorer | close_app | sysadmin:close_app | `window.close_explorer` | state | нет | голос ✗ |
| 198 | закрой проводник | close_explorer | legacy:close_explorer | sysadmin:close_app | `window.close_explorer` | state | нет | OK |
| 199 | закрой окна проводника | close_explorer | close_app | sysadmin:close_app | `window.close_explorer` | state | нет | голос ✗ |
| 200 | закрой explorer | close_explorer | legacy:close_explorer | sysadmin:close_app | `window.close_explorer` | state | нет | OK |
| 201 | покажи информацию о компьютере | computer_info | legacy:computer_info | разговор (модель) | `sysadmin.query (hardware/memory/disks)` | safe | нет | текст ✗ |
| 202 | покажи характеристики пк | computer_info | legacy:computer_info | sysadmin:hardware | `sysadmin.query (hardware/memory/disks)` | safe | нет | OK |
| 203 | какой у меня процессор | computer_info | legacy:computer_info | разговор (модель) | `sysadmin.query (hardware/memory/disks)` | safe | нет | текст ✗ |
| 204 | сколько оперативной памяти | computer_info | legacy:computer_info | sysadmin:memory | `sysadmin.query (hardware/memory/disks)` | safe | нет | OK |
| 205 | какая у меня видеокарта | computer_info | legacy:computer_info | разговор (модель) | `sysadmin.query (hardware/memory/disks)` | safe | нет | текст ✗ |
| 206 | сколько свободного места | computer_info | legacy:computer_info | sysadmin:disks | `sysadmin.query (hardware/memory/disks)` | safe | нет | OK |
| 207 | открой калькулятор | open_productivity | app_control.open | sysadmin:launch_app | `app.open (calc/calendar/notes/mail)` | safe | нет | OK |
| 208 | открой календарь | open_productivity | app_control.open | sysadmin:launch_app | `app.open (calc/calendar/notes/mail)` | safe | нет | OK |
| 209 | открой заметки | open_productivity | app_control.open | sysadmin:launch_app | `app.open (calc/calendar/notes/mail)` | safe | нет | OK |
| 210 | открой почту | open_productivity | app_control.open | sysadmin:launch_app | `app.open (calc/calendar/notes/mail)` | safe | нет | OK |
| 211 | открой новую вкладку | open_productivity | app_command:new_tab | sysadmin:app_command | `app.open (calc/calendar/notes/mail)` | safe | нет | оба ✗ |
| 212 | сверни окно | app_command.minimize | app_command:minimize | sysadmin:app_command | `app_command.minimize` | safe | нет | OK |
| 213 | разверни окно | app_command.maximize | app_command:maximize | sysadmin:app_command | `app_command.maximize` | safe | нет | OK |
| 214 | сделай скриншот | app_command.screenshot | app_command:screenshot | sysadmin:app_command | `app_command.screenshot` | safe | нет | OK |
| 215 | напиши в телеграм привет | app_command.type | app_command:type | sysadmin:app_command | `app_command.type` | state | нет | OK |
| 216 | который час | clock | clock | sysadmin:clock | `clock` | safe | нет | OK |
| 217 | какое сегодня число | clock | clock | sysadmin:clock | `clock` | safe | нет | OK |
| 218 | открой figma | app.open:figma | app_control.open | sysadmin:launch_app | `app.open:figma` | safe | нет | OK |
| 219 | создай фрейм в figma | figma.command | разговор (библиотека→модель) | разговор (модель) | `figma.command` | state | нет | оба ✗ |
| 220 | открой чат с мамой | telegram.open_chat | telegram.open_chat | sysadmin:launch_app | `telegram.open_chat` | safe | нет | текст ✗ |
| 221 | напиши ивану | telegram.open_chat | telegram.open_chat | разговор (модель) | `telegram.open_chat` | safe | нет | текст ✗ |
| 222 | закрой телеграм | app.close:telegram | close_app | sysadmin:close_app | `app.close:telegram` | state | да | OK |
| 223 | закрой калькулятор | app.close:calculator | close_app | sysadmin:close_app | `app.close:calculator` | state | да | OK |
| 224 | открой калькулятор | app.open:calculator | app_control.open | sysadmin:launch_app | `app.open:calculator` | safe | нет | OK |
| 225 | запусти блокнот | app.open:notepad | app_control.open | sysadmin:launch_app | `app.open:notepad` | safe | нет | OK |
| 226 | открой диспетчер задач | system.open_tool:task_manager | app_control.open_tool | sysadmin:open_task_manager | `system.open_tool:task_manager` | safe | нет | голос ✗ |
| 227 | открой диспетчер устройств | system.open_tool:device_manager | app_control.open_tool | sysadmin:open_device_manager | `system.open_tool:device_manager` | safe | нет | голос ✗ |
| 228 | открой настройки звука | system.open_settings:sound | sound_settings | sysadmin:open_settings | `system.open_settings:sound` | safe | нет | OK |
| 229 | управление дисками | system.open_tool:disk_management | app_control.open_tool | sysadmin:open_disk_management | `system.open_tool:disk_management` | safe | нет | голос ✗ |
| 230 | выключи компьютер | power.shutdown | close_app | sysadmin:shutdown | `power.shutdown` | critical | да | голос ✗ |
| 231 | перезагрузи компьютер | power.reboot | legacy:reboot | sysadmin:reboot | `power.reboot` | critical | да | OK |
| 232 | выключи звук | audio.mute | legacy:sound_off | sysadmin:mute | `audio.mute` | state | нет | OK |
| 233 | включи звук | audio.unmute | app_control.open | sysadmin:unmute | `audio.unmute` | state | нет | голос ✗ |
| 234 | громкость 30 | audio.volume(30) | разговор (библиотека→модель) | sysadmin:volume | `audio.volume(30)` | state | нет | голос ✗ |
| 235 | сколько свободного места на диске c | sysadmin.query:disks | разговор (библиотека→модель) | sysadmin:disks | `sysadmin.query:disks` | safe | нет | голос ✗ |
| 236 | сколько занято оперативной памяти | sysadmin.query:memory | разговор (библиотека→модель) | sysadmin:memory | `sysadmin.query:memory` | safe | нет | голос ✗ |
| 237 | насколько загружен процессор | sysadmin.query:cpu | разговор (библиотека→модель) | sysadmin:cpu | `sysadmin.query:cpu` | safe | нет | голос ✗ |
| 238 | какие характеристики у компьютера | sysadmin.query:hardware | разговор (библиотека→модель) | sysadmin:hardware | `sysadmin.query:hardware` | safe | нет | голос ✗ |
| 239 | что нагружает компьютер | sysadmin.query:top | разговор (библиотека→модель) | sysadmin:top | `sysadmin.query:top` | safe | нет | голос ✗ |
| 240 | как себя чувствует компьютер | sysadmin.query:status | разговор (библиотека→модель) | sysadmin:status | `sysadmin.query:status` | safe | нет | голос ✗ |
| 241 | открой папку загрузки | files.open_folder | legacy:open_folder | sysadmin:open_folder | `files.open_folder` | safe | нет | OK |
| 242 | открой диск d | files.open_folder:D:\ | разговор (библиотека→модель) | sysadmin:open_folder | `files.open_folder:D:\` | safe | нет | голос ✗ |
| 243 | прочитай файл notes.txt | files.read | разговор (библиотека→модель) | files:file_operation | `files.read` | safe | нет | голос ✗ |
| 244 | создай файл план.txt | files.write | разговор (библиотека→модель) | files:file_operation | `files.write` | state | да | голос ✗ |
| 245 | включи диктовку | dictation.start (только голос) | dictation | sysadmin:launch_app | `dictation.start (только голос)` | state | нет | текст ✗ |
| 246 | открой ютуб | web.open:youtube | legacy:open_youtube | web:open_url | `web.open:youtube` | safe | нет | OK |
| 247 | открой браузер | app.open:browser | legacy:open_browser | web:open_url | `app.open:browser` | safe | нет | OK |
| 248 | включи музыку | media.music.open | legacy:music | web:open_url | `media.music.open` | safe | нет | OK |
| 249 | найди погоду в москве | web.search | legacy:google_search | разговор (модель) | `web.search` | safe | нет | текст ✗ |
| 250 | расскажи анекдот | conversation (+библиотека только в голосе) | разговор (библиотека→модель) | разговор (модель) | `conversation (+библиотека только в голосе)` | — | нет | OK |
| 251 | почему небо голубое | conversation (+библиотека только в голосе) | разговор (библиотека→модель) | разговор (модель) | `conversation (+библиотека только в голосе)` | — | нет | OK |
| 252 | как приготовить борщ | conversation (+библиотека только в голосе) | разговор (библиотека→модель) | разговор (модель) | `conversation (+библиотека только в голосе)` | — | нет | OK |
| 253 | составь контент-план по теме музыка | conversation | разговор (библиотека→модель) | разговор (модель) | `conversation` | — | нет | OK |
| 254 | у меня есть курица что приготовить | guided.recipes (только голос) | spoken feedback | разговор (модель) | `guided.recipes (только голос)` | — | нет | текст ✗ |
