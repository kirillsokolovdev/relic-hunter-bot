# Раскопки

Telegram-бот о музейных находках. Игроки копают командами `/dig` и `/deep`, пополняют коллекцию и смотрят её через `/museum`. Требования и сценарии приведены в [ТЗ](docs/SOW.md).

## Локальный запуск

Нужны Python 3.11+ и токен бота из BotFather. Оставьте privacy mode включённым. Для локального запуска создайте `.env` на основе `.env.example` и заполните `BOT_TOKEN`. Хэш пароля администратора создаётся скриптом `scripts/set_admin_password.py` и передаётся через `ADMIN_PASSWORD_HASH`. Передайте пароль администратору отдельно от хэша и токена.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/seed_db.py
python -m bot.main
```

`seed_db.py` публикует 60 стартовых экспонатов и устанавливает их фотографии в каталог `<DB_PATH>.media`. Повторный запуск сохраняет внесённые в каталог правки. Для базы с ранее импортированными экспонатами запустите `python scripts/seed_db.py --backfill-media`, пока сайт музея доступен. Скрипт скачает недостающие фотографии и выведет ID объектов, для которых загрузку нужно повторить.

У каждого экспоната в `data/artifacts_seed.json` есть ссылка на объект и фотографию. Статус общественного достояния проверен по отметке `isPublicDomain` в API музея. [Open Access Метрополитен-музея](https://www.metmuseum.org/hubs/open-access)

Первые четыре иллюстрации к шуткам и изображение обвала создал автор проекта. В набор также входят шесть оригинальных цифровых иллюстраций, добавленных при наполнении каталога.

Автоматические проверки работают с временными базами и запускаются без токена.

```sh
python -m pytest
python scripts/load_test.py
```

## Первый запуск на VPS

На Linux-сервере с systemd установите Python с поддержкой `venv`, `sqlite3` и cron. Выставьте часовой пояс сервера UTC, чтобы расписание резервного копирования совпадало с файлом cron. Разместите выпуск бота в `/opt/relic-hunter`, включая `data/artifact_images/`, и оставьте исходники доступными сервису только для чтения.

```sh
sudo useradd --system --user-group --home-dir /var/lib/relic-hunter \
  --shell /usr/sbin/nologin relic-hunter
sudo install -d -m 0700 -o relic-hunter -g relic-hunter /var/lib/relic-hunter
sudo python3 -m venv /opt/relic-hunter/.venv
sudo /opt/relic-hunter/.venv/bin/python -m pip install -r /opt/relic-hunter/requirements.txt
sudo install -m 0600 -o root -g root /dev/null /etc/relic-hunter.env
sudoedit /etc/relic-hunter.env
```

В `/etc/relic-hunter.env` задайте `BOT_TOKEN`, `ADMIN_PASSWORD_HASH`, `DB_PATH=/var/lib/relic-hunter/bot.db`, `DEV_UNLIMITED_SHOVELS=0` и пустой `UNLIMITED_SHOVELS_USER_IDS`. Если бот с этим токеном запущен где-то ещё, остановите прежний процесс перед включением сервиса.

После обновления с версии без проверки смены пароля, а также после замены или удаления `ADMIN_PASSWORD_HASH` и перезапуска бота прежние админские сессии завершаются. Для входа с новым паролем отправьте `/admin`.

```sh
cd /opt/relic-hunter
sudo -u relic-hunter env DB_PATH=/var/lib/relic-hunter/bot.db .venv/bin/python scripts/seed_db.py
sudo -u relic-hunter .venv/bin/python scripts/load_test.py
sudo install -m 0644 deploy/relic-hunter-bot.service /etc/systemd/system/
sudo install -m 0644 deploy/relic-hunter-backup.cron /etc/cron.d/relic-hunter-backup
sudo systemctl daemon-reload
sudo systemctl enable --now relic-hunter-bot.service
sudo systemctl status relic-hunter-bot.service
sudo journalctl -u relic-hunter-bot.service -n 50
```

## Резервное копирование и восстановление

Cron запускает `scripts/backup.sh` раз в сутки в 03:00 UTC. Скрипт снимает копию работающей базы через `.backup`, проверяет целостность и копирует доступные фото экспонатов. Если фото не удалось скопировать, его ID записывается в `missing-media.txt` внутри копии. В `/var/lib/relic-hunter/backups` остаются три последние копии с проверенной базой.

Первую копию можно снять вручную.

```sh
sudo -u relic-hunter bash /opt/relic-hunter/scripts/backup.sh \
  /var/lib/relic-hunter/bot.db /var/lib/relic-hunter/backups
```

Для проверки восстановления откройте оболочку от имени `relic-hunter`. Подставьте путь к выбранной копии и восстановите её в отдельный временный каталог.

```sh
snapshot=/var/lib/relic-hunter/backups/relic-YYYYMMDDTHHMMSSZ-PID
restore_dir=$(mktemp -d)
cp -a "$snapshot"/. "$restore_dir"/
sqlite3 "$restore_dir/catalog.db" 'PRAGMA integrity_check; PRAGMA foreign_key_check;'
sqlite3 "$restore_dir/catalog.db" 'SELECT COUNT(*) FROM finds; SELECT COUNT(*) FROM artifacts;'
```

Проверьте ответ `ok`, наличие находок и фотографий в `catalog.db.media/`. Если в копии есть `missing-media.txt`, недостающие фото можно восстановить из более ранней копии или командой `python scripts/seed_db.py --backfill-media` с `DB_PATH`, заданным для восстановленной базы. Для проверки через Telegram используйте отдельный тестовый токен и направьте `DB_PATH` на восстановленный `catalog.db`. Проверьте открытие карточки находки с локальным фото.

## Приёмка

- Пройдите С-1–С-10 из ТЗ на iOS, Android, Desktop и Web. Проверьте ответы на сообщения игроков в группе и открытие личных музеев по кнопке. Для проверки разделения коллекций используйте два аккаунта.
- Замерьте время от отправки до получения ответа при 20 одновременных игроках и без ограничения частоты со стороны Telegram. Предел для раскопок — 2 секунды, для остальных ответов — 3 секунды. Отдельно проверьте доставку группового ответа после ограничения частоты.
- Проверьте первое открытие карточки без сохранённого Telegram file ID при недоступных API и CDN музея, затем повторную отправку по Telegram file ID. Проверьте, что добавление нового экспоната при недоступном API даёт понятный ответ.
- Проверьте отсутствие `/admin` в меню и справке, отсутствие ответа на эту команду в группе, отказ при попытке выполнить админское действие без сессии и блокировку после трёх неверных паролей. Убедитесь, что перезапуск сохраняет блокировку, а журнал и база не содержат паролей и произвольных сообщений.
- На тестовом запуске завершите процесс и убедитесь, что systemd перезапустил его и бот отвечает в пределах пяти минут. Проверьте три ежедневные копии, выполните восстановление и приложите результаты нагрузочного теста и проверки источников изображений.
