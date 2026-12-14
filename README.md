# BloomCode Bot

A standalone Python Discord bot for the BloomCode Android IDE community. It uses `discord.py` 2.6+ (Components V2), SQLite, hybrid prefix/slash commands, and persistent ticket controls.

**Project links**
- Website: https://GuyInCrown.github.io/BloomCode
- Android project repository: https://github.com/guyincrown/BloomCode
- Community invite embedded in the supplied APK: https://discord.gg/a5MYaZCCdk

The supplied product reference was `BloomCode-1.0.0.apk`. The APK includes editor/syntax-highlighting modules, Termux execution components, Git/GitHub management, GitHub Actions and Pages/release components, secret-redaction code, Discord Rich Presence modules, and backup/archive data components. This bot's `/info` page intentionally avoids publishing a made-up supported-language list or claiming integrations that the APK does not establish.

## Features

- **Hybrid commands:** `?command` and `/command` for supported commands.
- **BloomCode information centre:** `?info` and `/info`, with a Components V2 select menu for product sections.
- **Staff panel:** `?panel` and `/panel`, with permission-gated sections and configuration controls.
- **Components V2:** Neutral containers, text displays, separators, select menus and buttons. No coloured accent strips or legacy embeds in bot UI.
- **Tickets:** Category selection followed by a details modal; private channel creation; opener/staff permissions; claim/unclaim; close confirmation/cancel; HTML transcript; attachment links; secret redaction; transcript channel delivery and opener DM attempt; database closure state; persistent ticket buttons across restarts.
- **Moderation:** warn, warnings, timeout, kick, ban, unban, purge, lock, unlock and slowmode, with permission and role hierarchy checks.
- **Community:** welcome/goodbye, autorole, bug/idea feedback, partnership submissions/reviews and basic automod.
- **Protection:** Audit-log correlation for channel/role create/delete, member kicks and bans, configurable event threshold/window and timeout response.
- **Logging:** Member, message, voice, moderation, ticket and protection activity routed to the configured log channel.
- **Persistence:** SQLite at `data/bloomcode.sqlite3`; additive schema migrations preserve existing data.

## Quick start

Python 3.11 or newer is recommended.

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell
.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Set `DISCORD_TOKEN` in `.env`, then run:

```bash
python main.py
```

For fast slash-command registration in a test server, set `GUILD_ID`. Leave it empty for global registration.

## Environment

| Variable | Required | Purpose |
|---|---:|---|
| `DISCORD_TOKEN` | Yes | Discord bot token. |
| `GUILD_ID` | No | Optional development guild ID for fast command sync. |
| `LOG_LEVEL` | No | Python log level; defaults to `INFO`. |

Never commit `.env` or credentials. The bot has no dashboard, web control panel, or password-based management surface.

## Developer Portal setup

1. Create a Discord application and add a Bot user.
2. Add the token to `.env` as `DISCORD_TOKEN`.
3. Enable **Server Members Intent** and **Message Content Intent**. The latter is required for `?` prefix commands and basic automod.
4. Invite with `bot` and `applications.commands` scopes.
5. Grant only required permissions: View Channels, Send Messages, Read Message History, Embed Links (for third-party compatibility), Attach Files, Manage Channels, Manage Messages, Manage Roles, Moderate Members, Kick Members, Ban Members and View Audit Log. Voice channel status additionally needs Manage Channels.
6. Place the bot's highest role above roles it needs to assign or moderate. Do not grant Administrator by default.

## Commands

| Command | Description |
|---|---|
| `?info` / `/info` | BloomCode product information centre. |
| `?panel` / `/panel` | Staff control centre. |
| `?help`, `?ping` | Help and latency. |
| `?warn`, `?warnings` | Persistent warnings. |
| `?timeout @member 10m [reason]` | Timeout, maximum 28 days. |
| `?kick`, `?ban`, `?unban <user_id>` | Member moderation. |
| `?purge 1-100` | Delete recent messages. |
| `?lock`, `?unlock`, `?slowmode 0-21600` | Channel moderation. |
| `?welcome #channel`, `?goodbye #channel` | Configure member messages. |
| `?autorole @role` | Set autorole; omit role to disable. |
| `?ticket-panel` | Publish the support ticket entry point. |
| `?feedback bug/idea <details>` | Submit product feedback. |
| `?partner <invite> <description>` | Submit partnership request. |
| `?partners`, `?partner-review <id> approve/reject` | Staff partnership review. |
| `?antinuke true/false [threshold]` | Configure anti-nuke monitoring. |
| `?automod true/false` | Toggle basic automod. |
| `?vcstatus <text>` | Set status for the voice channel you joined. |

Slash equivalents are registered for hybrid commands. Discord may take time to propagate global commands.

## Ticket setup and workflow

1. Run `/panel` or `?panel` with staff permissions.
2. Configure a ticket category, support staff role and (recommended) transcript text channel.
3. Publish the ticket panel.
4. A member chooses a category, then submits a subject and details in a modal.
5. The bot creates a private channel for the opener, configured support role and bot.
6. Support staff can claim/unclaim. The opener or staff can request closure; a confirmation view offers confirm/cancel.
7. The bot builds an escaped HTML transcript, redacts common credential patterns, links Discord attachments and attempts delivery to the transcript channel and the opener by DM.
8. If transcript delivery fails, the ticket is retained. The database is marked closed only after the channel is deleted successfully.

Transcript limitations: Discord-hosted attachment links are referenced, not copied into the HTML; embed contents and attachment bytes are not mirrored. Only the latest 500 messages are included. DM delivery may fail when a member blocks DMs. Configure a transcript channel to ensure staff receive a copy.

Persistent ticket panel and ticket controls use stable custom IDs and are registered during startup. Ephemeral category/modal/confirmation interactions are intentionally temporary.

## Protection limitations

Anti-nuke monitoring is **reactive**: Discord events and audit-log entries arrive after actions. The bot can correlate a recent executor and respond after a configured threshold, but it cannot guarantee prevention of the first action, restore deleted channels/roles/messages/webhooks, or recover a server to a prior state. It excludes the server owner and bots, but it does not currently provide a separate trusted-role allowlist. Test only in a development server first.

Automod is basic, not AI moderation. It checks repeated identical messages, mass mentions and unapproved Discord invite links. It does not inspect attachments, images or code semantics.

## Components V2 notes

The bot requires `discord.py>=2.6.0` for `LayoutView`, `Container`, `TextDisplay`, `Separator` and V2 action rows. V2 messages are sent using LayoutView rather than embeds. Ticket and information panels use neutral Discord-native components without an accent colour strip.

## Deployment

### Python host

```bash
pip install -r requirements.txt
python main.py
```

Persist the `data/` directory between restarts and redeployments.

### Docker

```bash
docker build -t bloomcode-bot .
docker run -d --name bloomcode-bot --restart unless-stopped \\
  --env-file .env -v bloomcode-data:/app/data bloomcode-bot
```

## Tests and known limits

Run:

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
```

The automated tests cover SQLite configuration, warnings, partnership state, ticket metadata/claim state, secret redaction and HTML escaping. A live Discord gateway, command sync, permissions, channel creation, real transcript delivery and actual Components V2 rendering were **not testable in this build environment** because the `discord.py` dependency could not be installed here and no Discord bot token/server was provided. Those must be validated in a private test guild before production use.

## Source and scope

This ZIP was based on the supplied BloomCode Python bot archive and the supplied BloomCode 1.0.0 APK. The separate original technical-reference bot ZIP was not present in the uploads, so this is not a verified port of that bot's original ticket, anti-nuke or recovery architecture. No legacy branding, hardcoded server IDs, dashboard or economy/gambling systems are included. The Android APK was inspected as a reference and was not modified.
