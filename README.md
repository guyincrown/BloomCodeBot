# BloomCode Bot

Discord bot for the BloomCode Android IDE community: tickets, moderation, server protection, community tools and app info. Built with discord.py 2.6+, SQLite and Components V2. Every command works with `?` or `/`.

## Features

- **Tickets:** private channels, claim/unclaim, close confirmation, HTML transcripts.
- **Moderation:** warn, timeout, kick, ban, unban, purge, lock, slowmode, role.
- **Protection:** anti-nuke with best-effort recovery, trusted users, basic automod.
- **Community:** welcome/goodbye, autorole, feedback, showcase, announcements, partnerships.
- **Info:** `/info` explains the app, `/panel` configures the bot with channel and role pickers.

## First-time setup

1. Run the bot (see below), then open `/panel`.
2. Under **Tickets**, choose the category, support role and transcript channel.
3. Press **Publish tickets** in the channel where members should open them.
4. Set log, welcome, feedback and showcase channels.
5. Optional: `/antinuke enabled:True` to turn on protection.

Protection reacts to audit logs, so it cannot stop the first action. Recreated channels and roles get new IDs and deleted messages cannot be restored.

## Environment variables

| Variable | Required | Description |
|---|---:|---|
| `DISCORD_TOKEN` | Yes | Discord bot token. |
| `GUILD_ID` | No | Development guild ID for faster slash-command sync. Leave empty for global sync. |
| `LOG_LEVEL` | No | `DEBUG`, `INFO`, `WARNING` or `ERROR`; defaults to `INFO`. |

Copy `.env.example` to `.env` and set `DISCORD_TOKEN`. Never commit `.env`. SQLite data is stored under `data/`; persist that directory across deployments.

## Discord Developer Portal

1. Create a new Discord application and add a Bot user.
2. Copy the bot token into `.env` as `DISCORD_TOKEN`.
3. Enable **Server Members Intent** and **Message Content Intent**. Message Content is required for `?` prefix commands and basic automod.
4. Invite the bot using the `bot` and `applications.commands` scopes.
5. Grant the minimum permissions required by the features you enable:
   - View Channels, Send Messages, Read Message History
   - Attach Files
   - Manage Channels
   - Manage Roles
   - Manage Messages
   - Moderate Members
   - Kick Members
   - Ban Members
   - View Audit Log
6. Place the bot's highest role above roles it must manage. Do not grant Administrator by default.
7. For voice channel status, the bot needs Manage Channels.
8. Configure the ticket category, support role and transcript channel through `/panel` or `?panel`.

## Installation

### Python hosting

Python 3.11 or newer:

```bash
python -m venv .venv

# Linux/macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Set the token in `.env`, then start:

```bash
python main.py
```

### Docker

```bash
docker build -t bloomcode-bot .
docker run -d \
  --name bloomcode-bot \
  --restart unless-stopped \
  --env-file .env \
  -v bloomcode-data:/app/data \
  bloomcode-bot
```

The Docker image uses Python 3.12 slim and stores SQLite data under `/app/data`.

## Tests

```bash
python -m unittest discover -s tests
```

Run one bot process per database and back up `data/bloomcode.sqlite3` before upgrading.
