# Контрольная точка: развёртывание бота поддержки support-bot

Дата: 2026-12-13 (серверное время CET 16:10; 23:10 по Asia/Irkutsk).

## Где что

| Поле | Значение |
| --- | --- |
| Сервер | `162.141.123.187` (`us-vmmedium`), Ubuntu 24.04.4 LTS, пользователь `botdeploy` |
| Код | `/home/botdeploy/support-bot`, ветка `support-bot` |
| SHA выпуска (код и deploy-файлы) | `b4eed1bd1f087ac2ffd52cc388f3e165459961cb` |
| Runtime | `/home/botdeploy/support-bot-runtime/`: `venv`, `etc/support-bot.env` (600), `data/support.db` (600), `data/backups/`, `data/support-bot.lock` |
| Служба | `support-bot.service`, systemd пользователя: `/home/botdeploy/.config/systemd/user/support-bot.service`, `loginctl Linger=yes` |
| Получение обновлений Telegram | long polling (aiogram), входящих портов нет, вебхук не используется |
| Конфигурация | `/home/botdeploy/support-bot-runtime/etc/support-bot.env`: `BOT_TOKEN`, `ADMIN_IDS` (два числовых Telegram ID), `DB_PATH`. Секреты и данные пользователей вне Git |

SHA коммита с этой контрольной точкой — `git log -1 --format=%H -- docs/checkpoints/2026-12-13-support-bot-deploy.md`.

## Обновление

```bash
cd /home/botdeploy/support-bot
git pull --ff-only
/home/botdeploy/support-bot-runtime/venv/bin/python -m pip install -r requirements.txt
systemctl --user restart support-bot
```

## Откат

```bash
cd /home/botdeploy/support-bot
git fetch origin
git checkout --detach b4eed1bd1f087ac2ffd52cc388f3e165459961cb
systemctl --user restart support-bot
git checkout support-bot
```

Данные при откате кода не теряются: база лежит вне рабочей копии, `create_tables` только досоздаёт недостающие таблицы.

## Результаты проверок (2026-12-13)

- `python -m compileall -q app tests` — OK.
- `python -m unittest discover -s tests` — 23 теста, OK (14 исходных + 9 в `tests/test_access_control.py`).
- `getMe` — бот id `9193921229`, `@TP_supp_bot`, имя «Support TP🤖»; `getWebhookInfo`: URL пуст, ожидающих обновлений 0.
- База создана, таблицы: `users`, `tickets`, `ticket_message_links`, `ticket_message_copies`, `ticket_ratings`.
- `ADMIN_IDS` разобраны как числа: 2 администратора. Авторизация — только по числовому Telegram ID.
- Служба: `active`, `enabled`; `Result=success`.
- Восстановление после сбоя: `kill -9` главного процесса → перезапуск через 5 с, polling восстановлен, `NRestarts=1`.
- Один экземпляр: `flock -n` на `data/support-bot.lock`; попытка второго запуска отклонена (код выхода 1).
- Тренажёр не тронут: `psycholog-bot` — `active`, `MainPID=1566367`, `NRestarts=0`, время запуска 2026-12-13 06:26:35 CET (как до работ).
  `hermes-proxy` — `failed`, предсуществующее состояние, не менялось.

## Оставшиеся действия

- Ручная приёмка в Telegram (обращение пользователя → уведомление администраторам → ответ администратора → отказ постороннему) — ждёт подтверждения владельца.
- При появлении root можно перейти на системный юнит (вариант A в `deploy/INSTALL.md`), сначала отключив пользовательский: `systemctl --user disable --now support-bot` и `loginctl disable-linger botdeploy`.
- Автоматические бэкапы базы по расписанию не настроены; ручная команда — в `deploy/INSTALL.md`.
- Репозиторий публичный, поэтому SSH deploy key не потребовался. При переводе репозитория в приватный порядок создания ключа описан в `deploy/INSTALL.md`.
