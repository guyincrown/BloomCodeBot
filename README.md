# BloomCode Bot

A standalone Python Discord bot for the BloomCode developer community. It is built with `discord.py`, uses SQLite for persistent server configuration and moderation records, and supports both `?` prefix commands and slash commands.

BloomCode is an Android coding IDE. Community support topics reflected in this bot include the code editor, supported languages, Termux execution, HTML preview, Git/GitHub workflows, Rich Presence, project management, GitHub Actions, releases and secret-safety practices.

## Features

- **Staff control panel:** `?panel` and `/panel` open the same interactive staff panel. Staff-only section selector, channel setup modals, ticket setup, ticket publishing, protection controls and partnership queue.
- **Moderation:** warn, warning history, timeout, kick, ban, purge, lock, unlock and slowmode. Role hierarchy and permission checks are enforced.
- **Community:** welcome/goodbye messages, autorole, message/voice logging and a basic configurable automod.
- **Support tickets:** persistent open/close buttons, private ticket channels, opener/staff access checks and optional text transcripts.
- **Server protection:** audit-log monitoring for repeated channel/role creation and deletion, kicks and bans. Configurable action threshold and timeout response.
- **Feedback:** BloomCode-specific bug reports and feature ideas routed to a configured channel.
- **Partnerships:** member submissions, staff queue and approve/reject workflow.
- **Utilities:** ping, help and voice channel status.
- **Persistence:** SQLite database at `data/bloomcode.sqlite3`; no external database is required.

## Quick start

Python 3.10 or newer is required (Python 3.11+ recommended).

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Put your bot token in `.env`, then start:

```bash
python main.py
```

For development, set `GUILD_ID` in `.env` to your test server ID. Commands sync to that server and update quickly. For production, leave `GUILD_ID` empty to sync globally; global command propagation can take time.

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `DISCORD_TOKEN` | Yes | Bot token from Discord Developer Portal. |
| `GUILD_ID` | No | Optional development server ID for fast slash-command sync. |
| `LOG_LEVEL` | No | Python logging level; defaults to `INFO`. |

Never commit `.env`, bot tokens or other credentials.

## Discord Developer Portal setup

1. Create a Discord application and add a **Bot** user.
2. Copy the bot token into `.env` as `DISCORD_TOKEN`.
3. Under **Bot → Privileged Gateway Intents**, enable:
   - **Server Members Intent** — join/leave events and autorole.
   - **Message Content Intent** — `?` prefix commands and basic automod.
4. Under **OAuth2 → URL Generator**, select `bot` and `applications.commands`.
5. Invite it with only the permissions your chosen features require. A practical baseline:
   - View Channels, Send Messages, Embed Links, Read Message History
   - Manage Server, Manage Messages, Manage Channels, Manage Roles
   - Moderate Members, Kick Members, Ban Members
   - View Audit Log, Attach Files
6. Place the bot's highest role above roles it must assign or moderate. Do not give it Administrator unless you have a separate operational reason.

`Manage Channels` is required for ticket creation, channel locks and slowmode. `Manage Roles` is required for autorole. `View Audit Log` is required for anti-nuke monitoring. Discord role hierarchy still applies even when a permission is granted.

## Commands

All supported hybrid commands have both prefix and slash forms. Prefix is `?`.

| Command | Purpose |
|---|---|
| `?panel` / `/panel` | Staff control panel |
| `?help` / `/help` | Command overview |
| `?ping` / `/ping` | Latency |
| `?role @member @role` | Assign a role with hierarchy checks |
| `?warn @member [reason]` | Record a warning |
| `?warnings @member` | View recent warnings |
| `?timeout @member 10m [reason]` | Timeout, duration `s/m/h/d`, maximum 28 days |
| `?kick @member [reason]` | Kick |
| `?ban @member [reason]` | Ban |
| `?purge 1-100` | Delete recent messages |
| `?lock` / `?unlock` | Lock/unlock current text channel |
| `?slowmode 0-21600` | Set slowmode seconds |
| `?welcome #channel` | Set welcome channel |
| `?goodbye #channel` | Set goodbye channel |
| `?autorole @role` | Set autorole; omit role to disable |
| `?ticket-panel` | Publish configured support ticket panel |
| `?feedback bug/idea <details>` | Submit a BloomCode bug report or feature idea |
| `?partner <invite> <description>` | Submit partnership request |
| `?partners` | List pending partnership requests |
| `?partner-review <id> approve/reject` | Review partnership request |
| `?antinuke true/false [threshold]` | Configure anti-nuke monitoring |
| `?automod true/false` | Toggle basic automod |
| `?vcstatus <text>` | Set status for the voice channel you joined |

`?panel` requires Manage Server, Manage Messages or Administrator. Other commands have their own permission checks. Ticket buttons additionally check ticket ownership or staff permissions.

## Staff panel setup

1. Invite the bot and enable the required intents.
2. Run `?panel` or `/panel` as server staff.
3. Use the setup buttons to configure welcome, goodbye, log and feedback channels, plus autorole.
4. Configure the ticket category and support role, then publish the ticket panel.
5. Use Protection settings to toggle anti-nuke and automod. Configure the anti-nuke threshold with `?antinuke true 3`.

The panel is a staff control surface; it does not grant permissions to users who do not already have the relevant server permissions.

## BloomCode community setup suggestions

The bot does not create or rename channels automatically. Consider organizing the server around:
- Start here / announcements / rules
- General developer chat
- Editor help and language-specific help
- Termux and runtime support
- Git and GitHub
- Rich Presence
- Project showcases
- Bug reports and feature requests
- Private support tickets

Encourage members to redact tokens, passwords, private keys and `.env` contents before posting code or logs. BloomCode's app documentation explicitly treats these as sensitive data.

## Source project adaptation

The original supplied Discord bot was implemented in TypeScript with discord.js. This delivery is a separate Python implementation, not a rename or direct port. Useful patterns were retained and adapted: moderation hierarchy checks, private tickets and transcripts, persistent guild settings, audit logging, autorole and audit-log-based server protection.

Removed systems include:
- Economy, wallets, daily rewards, payments, leaderboards and gambling/mines games
- Old bot branding, fixed server/channel IDs and server-specific copy
- Supabase-specific settings and audit storage
- The old JavaScript/Components V2 implementation
- External AI moderation provider integration and old server-specific moderation rules
- Old welcome artwork and unrelated game/community features

## Important limitations and configuration

- **Anti-nuke is reactive.** Discord audit-log events are received after an action. This implementation correlates channel/role create-delete events and member kick/ban events to audit-log targets, then can timeout an identified executor after the configured threshold. It does not restore deleted channels, roles, messages or webhooks, and it cannot guarantee prevention of the first action.
- **Automod is intentionally basic.** It checks repeated identical messages, mass mentions and Discord invite links (the official BloomCode invite is allowed). It is not AI moderation and does not inspect images, audio or attachments. Staff with Manage Messages/Administrator are exempt.
- **Ticket transcripts are text-only.** They include up to the latest 500 messages, redact common token/private-key patterns, and do not archive attachment contents or embeds in full. The transcript channel is optional.
- **Partnership approval is a recorded review workflow.** It does not automatically grant roles or publish an endorsement.
- **Voice utility sets channel status only.** The bot does not join voice, stream audio or record conversations.
- SQLite is local to the running host. Persist the `data/` directory across redeployments/backups.

## Deployment

### Generic VPS / Python host

```bash
pip install -r requirements.txt
python main.py
```

Use a process manager such as systemd, Supervisor or the hosting provider's worker service. Keep `.env` private and persist `data/`.

### Docker

```bash
docker build -t bloomcode-bot .
docker run -d --name bloomcode-bot --restart unless-stopped \
  --env-file .env -v bloomcode-data:/app/data bloomcode-bot
```

## Development checks

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
```

The included tests cover SQLite persistence and core database workflows. Discord gateway/API behaviour still needs an actual test server and a real bot application; do not test moderation or anti-nuke in a production community first.
