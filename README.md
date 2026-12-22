# BloomCode Bot

A standalone Python Discord bot for the BloomCode Android IDE community. This project is independent of the Android application and uses `discord.py`, SQLite, hybrid prefix/slash commands and Discord Components V2.

## Project identity

- **Bot:** BloomCode Bot
- **Brand:** BloomCode
- **Language:** Python 3.11+
- **Discord library:** `discord.py >= 2.6.4, < 3.0`
- **Database:** SQLite (`data/bloomcode.sqlite3`)
- **Website:** https://guyincrown.github.io/BloomCode
- **Android repository:** https://github.com/guyincrown/BloomCode
- **Community invite:** https://discord.gg/a5MYaZCCdk
- **Developer credit in the supplied app README:** guyincrown (or isdivreal)

The bot was built from the supplied Python starter archive, using the separate TypeScript/Discord.js reference archive for architecture and the supplied BloomCode Android source archive for product identity. The Android project was inspected only; it is not included or modified here.

## Verified BloomCode product information

The supplied Android Gradle configuration identifies package `com.bloomcode.ide`, version name `1.0.11` and version code `12`.

The supplied Android source documents or implements:

- Editor syntax highlighting, line numbers, tabs, autocomplete, auto-indent, bracket matching, auto-close, find/replace (including regex), undo/redo, formatting and editor preferences.
- Project and file/folder management, templates, ZIP/folder import and export.
- An Android shell terminal using `/system/bin/sh` and toybox tools.
- Termux integration for Node.js, Python, Git and other Termux-installed tools.
- JavaScript execution through Node in Termux and HTML preview in a WebView.
- Built-in JGit operations and GitHub repository management.
- GitHub Actions runs/jobs/logs, repository Actions secrets, GitHub Pages, Releases, code search and TODO-to-issue.
- Secret Guard for local and GitHub commits.

Language support is not equivalent to runtime support. The app README lists syntax highlighting for JavaScript, HTML, CSS, TypeScript, Python, Java, Kotlin, C, C++, JSON and Markdown. Other file types are available in the file picker and can be edited as plain text. The README says Python/Java/C/C++/Kotlin runtimes are not shipped; JavaScript execution uses Termux and HTML is previewed in WebView.

**Source-status caveats:**

- The source contains a Profile screen/store and backup/restore code (`ProfileScreen.kt`, `Profiles.kt`, `BackupManager.kt`, `BackupWorker.kt`), but the app README also lists profiles and backups as "not yet built" in its Hub status note. The documentation is internally inconsistent, so the bot labels their release status as unclear rather than guaranteeing availability.
- Rich Presence engine/settings/native SDK code is present, but `docs/DISCORD_RPC.md` says the native code path has not been run against a Discord client and that display is unverified on a device. Background idle presence is also listed as not yet built in the app README.
- In `HubScreen.kt`, the Bot and Server sections currently fall through to a "not built yet" placeholder. Bot hosting is Phase 2 and not built. Hunk staging, conflict resolver and diff review are Phase 3 and not built.

The bot's `/info` and `?info` command presents these details in a select-menu information centre. It does not claim that unsupported runtimes, bot hosting or unverified integrations are shipped.

## Implemented bot features

### Commands

Hybrid commands are registered as both `?prefix` and `/slash` forms where appropriate.

- **General:** `info`, `help`, `ping`, `panel`, `vcstatus`
- **Moderation:** `warn`, `warnings`, `timeout`, `kick`, `ban`, `unban`, `purge`, `lock`, `unlock`, `slowmode`, `role`
- **Community:** `welcome`, `goodbye`, `autorole`, `ticket-panel`, `feedback`, `showcase`, `announce`, `partner`, `partners`, `partner-review`
- **Protection:** `antinuke`, `trust`, `automod`
- **Direct messages (slash only):** `/dm` sends text, a traditional embed or Components v2 to one `user` or `all_members`. Needs Manage Messages; `all_members` also needs Manage Server and a confirmation click.

`?panel` and `/panel` open the same staff control centre; the slash response is ephemeral. The prefix message is public, but every component action independently requires Manage Server or Administrator and sensitive responses are ephemeral.

### Components V2

The bot uses `discord.ui.LayoutView` with neutral `Container`, `TextDisplay`, `Separator`, `ActionRow`, buttons and select menus. Ticket creation uses a modal with labeled category select and text inputs. No embed-based replacement UI, forced accent colour or container accent strip is used.

Persistent custom IDs are registered at startup for the ticket panel, ticket controls, staff panel and information selector. Ticket state and authorization are re-read from SQLite before sensitive actions.

The interaction palette is intentional: primary blue is reserved for the main ticket actions (**Open ticket** and **Close**), danger red is reserved for the final destructive confirmation, success green indicates approval, and secondary buttons remain neutral. Staff setup actions are emphasized only where they publish or configure ticket workflows.

### BloomCode information centre

`?info` and `/info` open a select-menu explorer with sections for:

- Overview and app version/package
- Code editor
- Languages and file types
- Projects and files
- Built-in terminal
- Termux runtime
- HTML preview
- Git
- GitHub Hub
- GitHub Actions
- Releases and GitHub Pages
- Secret Guard
- Discord Rich Presence
- Profiles
- Backups
- Documented limitations
- Official project links

Descriptions are grounded in the supplied Android source README, Gradle configuration and source modules.

### Ticket workflow

1. A member clicks **Open ticket** on the Components V2 support panel.
2. A modal opens with a required category select and an optional details field (there is no subject field).
3. The bot validates the selected category and form data, redacts common credential patterns and checks the current server configuration.
4. The bot creates a private text channel with explicit access for the opener, configured support role and bot; `@everyone` is denied.
5. The ticket is registered in SQLite. A transaction prevents a second open ticket for the same member in the same guild.
6. The ticket message provides **Claim**, **Unclaim** and **Close** controls.
7. Claim/unclaim are limited to configured support staff or server managers. Unclaim is limited to the claimant or a server manager.
8. The opener or support staff can request closure. A confirmation step provides **Confirm close** and **Cancel**.
9. Before deletion, the bot generates an escaped HTML transcript from the channel's available history. It includes author names, UTC timestamps, message text, embed summaries and Discord-hosted attachment links. Credential patterns and credential-like URL parameters are redacted.
10. If a transcript channel is configured, delivery there is required; opener DM delivery is attempted as well. If no transcript channel is configured, a successful opener DM is required.
11. The channel is deleted only after required transcript delivery succeeds. If transcript delivery or channel deletion fails, the ticket remains open. The database is marked closed only after successful channel deletion.
12. On startup, any interrupted `closing` records are reconciled against the actual channel: missing channel means closed; existing channel is returned to open state.

**Transcript limits:** attachments are linked, not copied into the HTML; embeds are summarized rather than fully reconstructed; the HTML is uploaded as one file and checked against the server's current Discord upload limit (with a conservative 24 MiB ceiling). If the transcript is too large or required delivery fails, the ticket is retained as open. Discord may reject DMs because of recipient privacy settings.

### Moderation

- Persistent SQLite warning records.
- Timeout duration parser accepts seconds, minutes, hours or days, up to 28 days.
- Kick, ban and unban.
- Purge from 1 to 100 messages.
- Channel lock/unlock and slowmode.
- Role assignment.
- Permission checks, self-target prevention, server-owner protection, moderator hierarchy checks and bot role hierarchy checks.
- Moderation actions are sent to the configured log channel.

### Server protection

Anti-nuke is disabled by default. Staff can configure a per-action threshold, detection window and response:

```text
?antinuke true 3 12 timeout
?antinuke true 4 20 strip
?antinuke false
?trust add @member
?trust remove @member
?trust list
```

The bot correlates recent Discord audit-log entries with gateway events and supports monitoring for channel/role creation, deletion and updates, member kicks, bans, role changes and bot additions. Once a configured threshold is reached for an executor/action, it can attempt a timeout or manageable-role removal and best-effort recovery for supported targets.

Recovery snapshots are stored in SQLite. Implemented recovery attempts include:
- Delete unauthorized text/voice/category channels created by an executor.
- Recreate deleted text/voice/category channels from saved supported settings and permission overwrites.
- Restore supported channel updates and permission overwrites.
- Delete unauthorized roles.
- Recreate deleted roles and reassign recorded members where possible.
- Restore supported role updates.
- Unban affected members.
- Roll back manageable member role assignments.
- Remove newly added bots when correlated with an unauthorized bot-add audit event.

**Protection limits:** Discord administrators always retain access despite channel overwrites. Discord events and audit logs are reactive, not preventive. The bot cannot guarantee that the first destructive action is stopped. A recreated role or channel has a new Discord ID. Deleted message history cannot be restored. Kicks cannot be reversed automatically. Forum/stage/media channel recreation, webhook recreation, deleted webhook tokens and unsupported channel properties are not implemented. Recovery depends on snapshots, audit-log visibility, the bot's permissions, role position and Discord API availability. Test in a private development server first.

### Community and logging

- Welcome and goodbye destinations.
- Autorole.
- Bug report and feature idea routing.
- Partnership submission, pending queue and approve/reject review.
- Basic automod for repeated identical messages, mass mentions and unapproved Discord invites.
- Configurable log channel for member, message, role, channel, voice, moderation, ticket, partnership and protection events.
- Ordinary message edit/delete logs intentionally do not copy message content.
- Common credential patterns are redacted before log/transcript output.

Automod is intentionally basic. It is not AI moderation and does not inspect image contents or code semantics.

## Removed legacy systems

The final project contains no legacy product identity, links, descriptions, server IDs, role IDs or channel IDs. It excludes unrelated legacy game/economy modules, the web dashboard, web control panel and password-based dashboard authentication. BloomCode is the only product identity used in the bot.

## Project structure

```text
main.py
requirements.txt
.env.example
.gitignore
Dockerfile
.dockerignore
Procfile
README.md
bloomcode_bot/
  __init__.py
  bot.py
  config.py
  db.py
  checks.py
  security.py
  views.py
  cogs/
    __init__.py
    general.py
    moderation.py
    community.py
    protection.py
    logging.py
  services/
    __init__.py
    transcript_service.py
    ticket_service.py
    moderation_service.py
data/
  .gitkeep
tests/
  test_database.py
  test_security.py
  test_transcript.py
```

## Environment variables

| Variable | Required | Description |
|---|---:|---|
| `DISCORD_TOKEN` | Yes | Discord bot token. |
| `GUILD_ID` | No | Development guild ID for faster slash-command sync. Leave empty for global sync. |
| `LOG_LEVEL` | No | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`; defaults to `INFO`. |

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

## Quality checks and test results

Checks run while building this archive:

- Python `compileall`: passed for the project modules.
- Unit tests: **16 passed** in the final validation run. Coverage includes database configuration persistence, warning records, partnership review, ticket duplicate prevention/lifecycle, ticket metadata/claim state, additive database migration, trusted executors, protection snapshots, credential redaction, URL parameter redaction and transcript HTML escaping.
- Source scan for legacy branding and removed economy/dashboard systems: performed.
- ZIP structure and root layout: checked.

**Not live-tested:** the environment had no network access to install `discord.py`, and no Discord token or test guild was supplied. Therefore the bot could not be imported against the installed library, connected to Discord, synced, or tested against real permissions, Components V2 rendering, modal submission, channel creation, transcript upload or audit-log timing. The source targets `discord.py 2.6.4` Components V2 and modal APIs; a private test guild is still required before production deployment. The ticket panel's **Open ticket** and ticket message's **Close** actions use Discord's blue primary style; final close confirmation is red, while cancel remains neutral.

## Important deployment note

Do not run multiple bot processes against the same SQLite database. The ticket creation transaction protects duplicate opens within a single shared SQLite file, but this project is designed as one active bot process per database. Back up `data/bloomcode.sqlite3` before upgrades.
