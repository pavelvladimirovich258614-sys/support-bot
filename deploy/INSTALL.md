# Установка support-bot на сервере (systemd + venv, без Docker)

Бот работает в режиме long polling: входящих портов не открывает, вебхук и TLS-сертификат не нужны.
Проверено на Ubuntu 24.04.4 LTS, Python 3.12.3, пользователь `botdeploy`.

## Раскладка

| Что | Путь | Права |
| --- | --- | --- |
| Код (git, ветка `support-bot`) | `/home/botdeploy/support-bot` | 755 |
| Виртуальное окружение | `/home/botdeploy/support-bot-runtime/venv` | — |
| Конфигурация с секретами | `/home/botdeploy/support-bot-runtime/etc/support-bot.env` | 600 |
| База SQLite | `/home/botdeploy/support-bot-runtime/data/support.db` | 600 |
| Бэкапы базы | `/home/botdeploy/support-bot-runtime/data/backups/` | 700 |
| Lock единственного экземпляра | `/home/botdeploy/support-bot-runtime/data/support-bot.lock` | — |
| Юнит systemd | `/etc/systemd/system/support-bot.service` | 644 |

Токен бота, ID администраторов и данные пользователей лежат вне рабочей копии Git.

## 1. Код и зависимости

Выполняется от `botdeploy`:

```bash
git clone --branch support-bot https://github.com/pavelvladimirovich258614-sys/support-bot.git /home/botdeploy/support-bot
mkdir -p /home/botdeploy/support-bot-runtime/{etc,data/backups}
chmod 700 /home/botdeploy/support-bot-runtime /home/botdeploy/support-bot-runtime/etc \
  /home/botdeploy/support-bot-runtime/data /home/botdeploy/support-bot-runtime/data/backups
python3 -m venv /home/botdeploy/support-bot-runtime/venv
/home/botdeploy/support-bot-runtime/venv/bin/python -m pip install --upgrade pip
/home/botdeploy/support-bot-runtime/venv/bin/python -m pip install -r /home/botdeploy/support-bot/requirements.txt
```

## 2. Конфигурация (секреты)

```bash
cd /home/botdeploy/support-bot
install -m 600 deploy/support-bot.env.example /home/botdeploy/support-bot-runtime/etc/support-bot.env
# вписать реальные значения BOT_TOKEN и ADMIN_IDS
nano /home/botdeploy/support-bot-runtime/etc/support-bot.env
```

- `BOT_TOKEN` — токен бота от @BotFather.
- `ADMIN_IDS` — только числовые Telegram ID через запятую. Username не принимается: конфигурация с username падает при старте, доступ не выдаётся.
- `DB_PATH` — абсолютный путь к базе вне рабочей копии Git.

## 3. Юнит systemd

Выполняется от root:

```bash
install -m 644 /home/botdeploy/support-bot/deploy/support-bot.service /etc/systemd/system/support-bot.service
systemctl daemon-reload
systemctl enable --now support-bot
```

Юнит системный, поэтому `loginctl enable-linger` не нужен: `WantedBy=multi-user.target` поднимает бота после перезагрузки сервера.
`ExecStart` обёрнут в `flock -n`: второй экземпляр при живом первом не запустится и не поднимет второй polling.

## 4. Проверки проекта

```bash
cd /home/botdeploy/support-bot
/home/botdeploy/support-bot-runtime/venv/bin/python -m compileall -q app tests
BOT_TOKEN=123456:abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMN ADMIN_IDS=1 DB_PATH=/tmp/support-bot-tests.db PYTHONPATH=. \
  /home/botdeploy/support-bot-runtime/venv/bin/python -m unittest discover -s tests -v
```

## 5. Состояние и журнал

```bash
systemctl is-active support-bot
systemctl is-enabled support-bot
systemctl show support-bot -p MainPID -p NRestarts -p ActiveEnterTimestamp
journalctl -u support-bot -n 50 --no-pager
```

## Обновление

```bash
cd /home/botdeploy/support-bot
git pull --ff-only
/home/botdeploy/support-bot-runtime/venv/bin/python -m pip install -r requirements.txt
sudo systemctl restart support-bot
```

## Откат

```bash
cd /home/botdeploy/support-bot
git fetch origin
git checkout --detach <SHA>
sudo systemctl restart support-bot
# вернуться на ветку
git checkout support-bot
```

## Бэкап базы

```bash
/home/botdeploy/support-bot-runtime/venv/bin/python - <<'PY'
import datetime
import pathlib
import sqlite3

src = "/home/botdeploy/support-bot-runtime/data/support.db"
dst = pathlib.Path("/home/botdeploy/support-bot-runtime/data/backups") / f"support-{datetime.datetime.now():%Y%m%d-%H%M}.db"
source = sqlite3.connect(src)
target = sqlite3.connect(dst)
with target:
    source.backup(target)
target.close()
source.close()
print(dst)
PY
```

## SSH-ключ для GitHub (опционально)

Репозиторий публичный, поэтому клон и обновление по HTTPS работают без ключа.
Если нужен SSH-доступ только на чтение, ключ создаётся на сервере и в репозиторий не попадает:

```bash
ssh-keygen -t ed25519 -N "" -C "support-bot deploy key" -f /home/botdeploy/.ssh/support_bot_deploy
git -C /home/botdeploy/support-bot remote set-url origin git@github.com:pavelvladimirovich258614-sys/support-bot.git
git -C /home/botdeploy/support-bot config core.sshCommand "ssh -i /home/botdeploy/.ssh/support_bot_deploy -o IdentitiesOnly=yes"
cat /home/botdeploy/.ssh/support_bot_deploy.pub
```

Публичную часть добавьте в GitHub → репозиторий `support-bot` → Settings → Deploy keys → Add deploy key,
галочку «Allow write access» не ставить. Проверка: `git -C /home/botdeploy/support-bot ls-remote origin`.

## Ограничения

- Установку юнита, `daemon-reload`, `enable` и `start` выполняет root: у `botdeploy` прав на `/etc/systemd/system` нет.
- Авторизация администраторов — только по числовому Telegram ID из `ADMIN_IDS`; проверка покрыта тестами в `tests/test_access_control.py`.
