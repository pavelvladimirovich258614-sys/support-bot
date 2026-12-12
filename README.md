# 🎧 Neurocash Support Bot

![Animated red support-bot banner](docs/assets/support-bot-hero.gif)

[🇬🇧 English](README.md) | [🇷🇺 Русский](README.ru.md)

An asynchronous Telegram customer-support bot built with **Python 3.11**, **aiogram 3**, **SQLite**, and **Docker Compose**. It routes private-chat messages into support tickets, lets admins reply from Telegram, synchronizes supported message edits, and collects post-resolution ratings.

> The bot uses long polling. It does not expose an HTTP port; the host/container needs outbound HTTPS access to Telegram's Bot API.

## ✨ Features

### 👤 For users

- 🚀 `/start` opens the support menu; `/help` explains how to contact support.
- 🎫 Create a ticket from the menu or send a message directly. A user's subsequent messages are added to their open ticket; the bot reuses an existing open ticket rather than creating another one.
- 📎 Attach ordinary Telegram messages and media to a request.
- 🧾 Browse the latest 10 tickets, their status, and creation time.
- ❓ Read a built-in FAQ and cancel an in-progress action with `/cancel`.
- ⭐ Rate an individually closed ticket from **1 to 5**. Only its owner can rate it.

### 🛡️ For admins

- 👥 `ADMIN_IDS` supports one or more comma-separated numeric Telegram user IDs.
- 📊 `/admin` opens the admin panel: user/open-ticket/rating statistics, a confirmed broadcast flow, and a confirmed bulk-close flow.
- 💬 Reply in the admin chat to the bot's ticket notification or forwarded user message; the bot routes that reply to the ticket owner.
- 🔒 Close one ticket using its inline button or `/close <ticket_id>`. Individual closure sends the user a rating prompt.
- 🎨 `/emoji_preview` displays the configured custom button icons in their approved order.

A broadcast is previewed and must be confirmed before sending. `/cancel` can cancel a draft, but it does not interrupt a broadcast that has already started. Bulk-closing tickets does not send individual rating prompts.

### 🔄 Message edit synchronization

Edits to source messages are applied to the bot-created copies linked to the ticket:

- ✏️ Text edits.
- 📝 Caption edits, including caption removal.
- 🖼️ Replacement media for photos, videos, animations, audio, and documents, subject to Telegram Bot API constraints.

The bot cannot edit the original message authored by a person; it edits only its own copies. Sticker and video-note edits are not synchronized.

### 🎨 Custom button icons

The mapping in `app/keyboards/emojis.py` is kept in this order:

| Order | Action |
| ---: | --- |
| 1 | 🆕 New ticket |
| 2 | ❓ FAQ |
| 3 | 📂 My tickets |
| 4 | ↩️ Back / menu |
| 5 | 📊 Statistics |
| 6 | 📣 Broadcast |
| 7 | ⚠️ Destructive action / cancel |
| 8 | ✅ Confirm |

The Telegram availability of the supplied custom-emoji IDs has not been verified. Use `/emoji_preview` in Telegram to test them on the target bot/client. If Telegram rejects the optional icon or button-style fields, the UI retries with standard buttons.

## 📦 Requirements

- Docker Engine and Docker Compose v2 for the recommended deployment, or Python 3.11 for local development.
- A Telegram bot token created through [@BotFather](https://t.me/BotFather).
- One or more numeric Telegram user IDs for admins.
- Outbound HTTPS connectivity from the host/container to Telegram's Bot API.

Run **one polling process per bot token**. Running a local copy and a Compose copy simultaneously with the same token will cause Telegram `getUpdates` conflicts.

## 🔐 Configuration

Copy `.env.example` to `.env` and fill in the values:

| Variable | Required | Description |
| --- | --- | --- |
| `BOT_TOKEN` | Yes | Secret token issued by BotFather. |
| `ADMIN_IDS` | Yes | Numeric Telegram IDs, comma-separated, for example `123456789,987654321`. Do not use `@usernames`. |
| `DB_PATH` | Yes | SQLite file path. The example uses `./support.db` for local runs; Compose overrides it to `/app/data/support.db` inside the container. |

Never commit `.env`, the bot token, or database/backup files. `.env` and `*.db` are ignored by Git; `.env.example` contains placeholders only.

## 🐳 Run with Docker Compose

Run these commands from the repository directory:

```bash
cp .env.example .env
# Edit .env and set BOT_TOKEN and ADMIN_IDS.
docker compose up -d --build
docker compose ps
docker compose logs -f neurocash_support
```

The Compose project name is `neurocash-support-bot-isolated`; it has no fixed `container_name`. Its SQLite database is stored in the project-scoped named volume `support_data` (Docker volume: `neurocash-support-bot-isolated_support_data`). The Compose file publishes no host ports.

Useful lifecycle commands:

```bash
docker compose logs --tail=100 neurocash_support
docker compose restart neurocash_support
docker compose stop
```

To deploy a newer revision, update this checkout and rebuild only this Compose project:

```bash
git pull --ff-only
docker compose up -d --build
```

`docker compose down` removes this project's container and network but preserves its named database volume. **Do not add `-v` unless you intentionally want to delete the bot's database.** Always run Compose commands from this repository directory and do not use another project's Compose file.

### 💾 SQLite backup

The following uses SQLite's online backup API, then copies the backup from the container to the current directory:

```bash
docker compose exec -T neurocash_support python -c 'import sqlite3; s=sqlite3.connect("/app/data/support.db"); d=sqlite3.connect("/tmp/support-backup.db"); s.backup(d); d.close(); s.close()'
docker compose cp neurocash_support:/tmp/support-backup.db ./support-backup.db
```

Keep backups outside Git and store them securely; the database contains Telegram identifiers, profile metadata, ticket status, message references, and ratings.

## 🧪 Local development and tests

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Keep DB_PATH=./support.db for a local run.
python -m app.main
```

In another terminal, run the unit tests with test-only settings (no real Telegram API call is made by this suite):

```bash
BOT_TOKEN=123456:local-test-token ADMIN_IDS=1 DB_PATH=/tmp/support-bot-tests.db PYTHONPATH=. python -m unittest discover -s tests -v
python -m compileall -q app tests
```

PowerShell equivalent for the test environment:

```powershell
$env:BOT_TOKEN = "123456:local-test-token"
$env:ADMIN_IDS = "1"
$env:DB_PATH = "$env:TEMP\support-bot-tests.db"
$env:PYTHONPATH = "."
python -m unittest discover -s tests -v
```

## 🗄️ Data and operational notes

- SQLite stores user identifiers/profile fields, ticket status and timestamps, Telegram chat/message IDs used for routing/edit synchronization, and ratings. Message text and media files are not stored as database blobs.
- Missing database tables are created at startup without dropping existing rows. The project does not include a general schema-migration framework; back up the database before changing schema or restoring data.
- Temporary user/broadcast workflow state uses aiogram's default in-memory FSM storage and is lost on process restart. Persisted tickets and ratings remain in SQLite.
- Users should not send passwords, one-time codes, or payment-card details.
- Real Bot API behavior and custom-emoji rendering must be verified with the target bot/client; unit tests use mocks and a temporary SQLite database.

## 🗂️ Project layout

```text
app/
  database/       SQLite schema and async CRUD
  handlers/       User and admin Telegram flows
  keyboards/      Menus, rating buttons, custom-emoji mapping
  message_sync.py Edit synchronization for linked ticket messages
  main.py         Bot setup and long-polling entry point
tests/            Unit tests
Dockerfile        Python 3.11 image
 docker-compose.yml  Isolated Compose project and persistent database volume
.env.example      Safe configuration template
```

## ⚖️ License

This project is distributed under the **MIT License**. See [LICENSE](LICENSE). The copyright holder specified for this repository is `pavelvladimirovich258614-sys` (2026). Telegram names, services, and third-party content remain subject to their respective owners' terms and rights.
