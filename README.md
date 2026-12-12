# BloomCode Bot

Community management bot for the BloomCode Discord server. TypeScript, discord.js v14, Components v2 for every message
(black accent color, one matching emoji before each title and nowhere else).

## What it does

| Area | Commands and behavior |
|---|---|
| Moderation | `/warn` `/timeout` `/untimeout` `/kick` `/ban` `/unban` `/warnings` `/history` `/clearwarnings` `/userinfo`. Every action becomes a numbered case, is logged, and the member gets a DM. 3 active warnings trigger a 1 hour timeout, 5 trigger 24 hours. |
| Channels | `/purge` `/slowmode` `/lock` `/unlock` |
| Automod | Invite links to other servers (your own invite is allowed), mass mentions, message spam, and a word filter managed with `/automod add/remove/list`. Violations delete the message and add a warning. Staff are exempt. |
| Tickets | `/ticket panel` posts an "Open a ticket" button. It opens a form, creates a private channel with Claim and Close buttons, saves a transcript to the log channel on close. `/ticket add/remove/close`. |
| Role menu | `/rolemenu` posts a select menu members use to pick their own roles. Roles with moderation or admin permissions are refused. |
| Community | `/announce`, `/rules show` and `/rules post`, welcome messages, auto role, join and leave logs, message delete and edit logs. |
| BloomCode | `/download` (latest release from GitHub), `/about`, `/faq` (answers taken from the app README), automatic announcement when a new release is published. |
| Admin | `/config view`, `/config channel`, `/config role`, `/config tickets`, `/config feature`, `/config clear` |

## Setup

1. Create the application at https://discord.com/developers/applications and add a bot.
2. Under **Bot**, turn on these privileged intents: **Server Members Intent** and **Message Content Intent**.
3. Invite it (replace `CLIENT_ID`):

   ```
   https://discord.com/oauth2/authorize?client_id=CLIENT_ID&scope=bot%20applications.commands&permissions=1099780189206
   ```

4. In the server, drag the bot's role **above** any role it should manage (auto role, role menu, members it moderates).
5. Install and configure:

   ```bash
   npm install
   cp .env.example .env     # fill in DISCORD_TOKEN and CLIENT_ID, set GUILD_ID while testing
   npm run deploy           # registers the slash commands
   npm run dev              # or: npm run build && npm start
   ```

6. In Discord, run the first-time setup:

   ```
   /config channel type:Logs channel:#mod-log
   /config channel type:Welcome messages channel:#welcome
   /config channel type:App release announcements channel:#announcements
   /config tickets category:Support
   /config role type:Moderators role:@Moderator
   /config role type:Support team role:@Support
   /ticket panel channel:#support
   /rules post channel:#rules
   ```

Requires Node.js 20 or newer. It also runs on Termux (`pkg install nodejs`): the data store is a plain JSON file, so there are no native modules to build.

## Data

Everything is stored in `data/db.json` (cases, warnings, tickets, settings). Back that file up. Delete `GUILD_ID` from `.env` and run `npm run deploy` again to make the commands global.

## Editing content

* Rules and FAQ answers: `src/content.ts`
* Title emojis: `Icon` in `src/ui.ts` (the only place emojis exist). Accent color: `ACCENT` in the same file
* Warning escalation: `ESCALATION` in `src/services/modlog.ts`
* Spam and mention limits: top of `src/services/automod.ts`
* Releases are read from `GITHUB_REPO` (default `guyincrown/BloomCode`) every `RELEASE_POLL_MINUTES`. The first run only remembers the current release, so nothing is announced until a newer one appears.

## Layout

```
src/
  index.ts            client, intents, startup
  deploy.ts           slash command registration
  ui.ts               Components v2 helpers (Card), icons, reply helpers
  store.ts            JSON storage
  commands/           one file per area, registered in commands/index.ts
  events/             interactions, members, messages
  services/           modlog, automod, tickets, releases
```
