from __future__ import annotations

import asyncio
import logging
import re

import discord
from discord.ui import (
    ActionRow, Button, Container, Label, LayoutView, Modal, Select, TextDisplay, TextInput,
)

from .checks import send_log
from .security import redact_sensitive



INFO_SECTIONS = {
    "overview": (
        "BloomCode at a glance",
        "BloomCode is an Android coding IDE built with Kotlin and Jetpack Compose. The supplied Android project identifies package `com.bloomcode.ide`; its current Gradle source reports version 1.0.11 (versionCode 12). This Discord bot is a separate community service, not part of the Android app.",
    ),
    "editor": (
        "Code editor",
        "The app includes a code editor with syntax highlighting, line numbers, tabs, autocomplete, auto-indent, bracket matching, auto-close, find/replace (including regex), undo/redo, formatting, and editor font/size/tab/wrap settings. The source README lists no debugger, no code folding, and no language server protocol.",
    ),
    "languages": (
        "Languages and file types",
        "The documented editor/highlighting table lists syntax highlighting for JavaScript, HTML, CSS, TypeScript, Python, Java, Kotlin, C, C++, JSON and Markdown. Completion is available for the first group of code languages but not JSON/Markdown. The new-file picker also offers Go, Rust, PHP, Ruby, Dart, Swift, Lua, Shell, SQL, YAML, XML, Discord bot templates and package/config files; other file types are editable as plain text. This is not a promise that every language has an execution runtime.",
    ),
    "projects": (
        "Projects and files",
        "Create, rename and delete projects. Manage files and folders, including create, rename, move and delete operations. Projects can be imported/exported as ZIP archives or folders. The app also has file templates and project-level storage.",
    ),
    "terminal": (
        "Built-in terminal",
        "BloomCode includes an Android shell terminal using `/system/bin/sh` and Android toybox tools, with the open project as its working directory. It supports command history, Ctrl+C, `cd`, `export`, pipes and redirects. Android does not ship Node, npm, Python, pip or compilers in this terminal.",
    ),
    "termux": (
        "Termux runtime",
        "The app integrates with Termux for external runtimes. Its documented guided setup installs Node.js, Python and Git in Termux. JavaScript can run with Node through Termux. The app exports a project copy for a Termux session and can bring changed files back; `.env` files, private keys and credential files are excluded from that copy.",
    ),
    "html": (
        "HTML preview",
        "HTML files can be opened in the app's WebView preview. The source does not claim that HTML preview is a full browser or that arbitrary server-side code runs there.",
    ),
    "git": (
        "Git",
        "The app includes built-in JGit operations: init, clone, status, diff, stage/unstage, commit, push, pull, fetch, branches and history. GitHub credentials are managed in the app's Git settings.",
    ),
    "github": (
        "GitHub Hub",
        "The Hub includes GitHub account sign-in/token setup, repository browsing and management, remote file edits, commits, branches and pull-request workflows. Availability depends on the signed-in account and repository permissions.",
    ),
    "actions": (
        "GitHub Actions",
        "The app includes Actions run/job/log views, search and filtering, re-run failed jobs and cancel-run actions. Repository Actions secrets can be uploaded using public-key encryption; GitHub does not return existing secret values.",
    ),
    "pages": (
        "Releases and GitHub Pages",
        "The app includes GitHub Releases and Pages screens, including Pages enablement/status and custom-domain settings. Whether an operation is available depends on the repository and GitHub permissions.",
    ),
    "hub": (
        "GitHub Hub and roadmap",
        "Hub Phase 1 source includes GitHub Device Flow/token sign-in, repository browsing/editing, branches and pull requests, Actions runs/jobs/logs, Pages, Releases, Actions secrets, code search, TODO-to-issue and notifications/offline commit queue. In `HubScreen.kt`, the Bot and Server sections fall through to a 'not built yet' placeholder. Bot hosting is Phase 2 and not built; hunk staging, conflict resolver and diff review are Phase 3 and not built. This Discord bot is not an in-app hosting integration.",
    ),
    "security": (
        "Secret Guard",
        "The app includes Secret Guard for local and GitHub commits. It scans for likely credentials and sensitive file names, can block a commit, and displays masked findings. Sensitive files such as `.env` variants, keys and credential files are excluded from the Termux project copy. Never post tokens, passwords, private keys or `.env` values in Discord.",
    ),
    "presence": (
        "Discord Rich Presence — source status",
        "The source contains a Rich Presence engine, settings, privacy composition and a native Discord Social SDK bridge for IDE, terminal, GitHub and build activity. The RPC setup document explicitly says the shipped native code path has not been run against a Discord client and that display is not verified on a device. The app README also lists background idle presence as not yet built. Treat live presence as unverified until tested on-device.",
    ),
    "profiles": (
        "Profiles — source status",
        "The supplied source contains `ProfileScreen.kt` and `ProfileStore`, with code for local profile creation, switching and editing, profile-specific settings and optional Google sign-in. HubScreen routes to the Profile section. However, the same app README also lists profiles as 'not yet built' in its Hub status note. The code is present, but the README is internally inconsistent; verify the exact release build before treating this as a shipped feature.",
    ),
    "backups": (
        "Backups — source status",
        "The source contains `BackupManager`, `BackupWorker` and backup/restore controls in `ProfileScreen.kt`: ZIP backup/restore, optional passphrase-encrypted secrets and Google Drive backup code. The app README also lists backups as 'not yet built' in its Hub status note, so release status is inconsistent. The README says Google sign-in/Drive backup works only in the release build with its registered SHA-1; debug builds fail OAuth error 10, and Google cloud backups never include secrets.",
    ),
    "limitations": (
        "Documented limitations",
        "The app README states: files over 2 MB and binary files are not opened in the editor; highlighting is skipped above 200k characters; there is no code folding, debugger or LSP. Python/Java/C/C++/Kotlin runtimes are not shipped; JavaScript execution uses Termux and HTML is previewed in WebView. Bot hosting and several advanced Git workflows are not built. The README contains conflicting status notes for profiles/backups, which are described separately in this information menu.",
    ),
    "links": (
        "Official project links",
        "Website: https://guyincrown.github.io/BloomCode\nAndroid repository: https://github.com/guyincrown/BloomCode\nCommunity invite: https://discord.gg/a5MYaZCCdk\nDeveloper credit in the supplied app README: guyincrown (or isdivreal).",
    ),
}

PANEL_SECTIONS = {
    "overview": ("Staff control centre", "Manage the BloomCode community from Discord. Each control checks permissions again when used; opening this panel does not grant access."),
    "general": ("General", "Configure welcome and goodbye destinations, feedback routing, logs and automatic member roles."),
    "moderation": ("Moderation", "Use the moderation commands. Member role hierarchy and the bot's own role hierarchy are checked before action."),
    "protection": ("Server protection", "Configure audit-log based anti-nuke detection, trusted executors and basic automod. Detection is reactive; recovery is best-effort and subject to Discord permissions."),
    "tickets": ("Support tickets", "Configure the private ticket category, support role and transcript destination. Publish the public support panel after setup."),
    "community": ("Community", "Welcome/goodbye, autorole, product feedback, project showcases, announcements and community partnership workflows."),
    "logging": ("Logging", "Set the channel used for moderation, ticket, protection and community audit messages. Message content and credentials are not copied into ordinary message logs."),
    "partnerships": ("Partnerships", "Review pending community partnership requests submitted with `?partner` or `/partner`."),
    "staff": ("Staff tools", "Staff-only controls use Manage Server, Manage Roles, moderation permissions or the configured support role as appropriate."),
    "configuration": ("Configuration", "Setup changes require Manage Server. Autorole changes additionally require Manage Roles."),
}


def compact_display(content: str) -> TextDisplay:
    """Build a dense Components V2 text block without accidental blank-line gaps."""
    normalized = re.sub(r"\n[ \t]*\n+", "\n", str(content)).strip()
    return TextDisplay(normalized)


def _wrap_code_blocks_for_discord(content: str, width: int = 76) -> str:
    """Wrap long fenced-code lines for Discord's fixed-width Components V2 renderer.

    Discord does not provide CSS overflow controls for code blocks. Wrapping is
    display-only; the original submitted details remain unchanged in the DB and
    HTML transcript.
    """
    import textwrap

    output: list[str] = []
    in_code = False
    for line in str(content or "").splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            output.append(line)
            continue
        if in_code and len(line) > width:
            indent = line[:len(line) - len(line.lstrip())]
            wrapped = textwrap.wrap(
                line.lstrip(), width=max(20, width - len(indent)),
                subsequent_indent="", break_long_words=True,
                break_on_hyphens=False, replace_whitespace=False,
                drop_whitespace=False,
            )
            output.extend(indent + part for part in wrapped)
        else:
            output.append(line)
    return "\n".join(output)


def v2_view(title: str, body: str, *, footer: str | None = None, timeout=180) -> LayoutView:
    view = LayoutView(timeout=timeout)
    header = f"# {title}\n"
    footer_text = f"\n-# {footer}" if footer else ""
    available = max(0, 3900 - len(header) - len(footer_text))
    if len(body) > available:
        body = body[:max(0, available - 24)].rstrip() + "\n\n[Content truncated]"
    items = [compact_display(header + body + footer_text)]
    view.add_item(Container(*items))
    return view


class ExpiringLayoutView(LayoutView):
    async def on_timeout(self):
        for item in self.walk_children():
            if hasattr(item, "disabled"):
                item.disabled = True
        message = getattr(self, "message", None)
        if message is not None:
            try:
                await message.edit(view=self)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass

    async def on_error(self, interaction: discord.Interaction, error: Exception, item):
        logging.error("BloomCode component callback failed: %s", error, exc_info=(type(error), error, error.__traceback__))
        try:
            if interaction.response.is_done():
                await interaction.followup.send("That control could not be completed. Refresh the panel and try again.", ephemeral=True)
            else:
                await interaction.response.send_message("That control could not be completed. Refresh the panel and try again.", ephemeral=True)
        except discord.HTTPException:
            pass


class InfoSelect(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label=title, value=key, description=body.split(".")[0][:95])
            for key, (title, body) in INFO_SECTIONS.items()
        ]
        super().__init__(
            placeholder="Explore BloomCode",
            min_values=1,
            max_values=1,
            custom_id="bc:info:section",
            options=options,
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.edit_message(view=InfoView(selected=self.values[0]))


class InfoView(LayoutView):
    def __init__(self, selected: str = "overview"):
        super().__init__(timeout=None)
        title, body = INFO_SECTIONS.get(selected, INFO_SECTIONS["overview"])
        self.add_item(Container(
            compact_display(
                f"# BloomCode\nAn Android coding IDE and its developer community.\n\n"
                f"**{title}**\n{body}\n\n"
                "**Project links**\n"
                "[Website](https://guyincrown.github.io/BloomCode) · "
                "[Android repository](https://github.com/guyincrown/BloomCode) · "
                "[Discord](https://discord.gg/a5MYaZCCdk)"
            ),
            ActionRow(InfoSelect()),
        ))


class StaffPanelView(LayoutView):
    SECTION_ACTIONS = {
        "overview": [
            ("Ticket setup", "bc:ticket_setup"),
            ("Publish tickets", "bc:ticket_publish"),
            ("Protection", "bc:protection"),
            ("Partnerships", "bc:partnerships"),
            ("Moderation guide", "bc:moderation_help"),
        ],
        "general": [
            ("Welcome", "bc:welcome"),
            ("Goodbye", "bc:goodbye"),
            ("Feedback", "bc:feedback"),
            ("Autorole", "bc:autorole"),
        ],
        "moderation": [("Moderation guide", "bc:moderation_help")],
        "protection": [("Protection", "bc:protection")],
        "tickets": [
            ("Ticket setup", "bc:ticket_setup"),
            ("Publish tickets", "bc:ticket_publish"),
        ],
        "community": [
            ("Welcome", "bc:welcome"),
            ("Goodbye", "bc:goodbye"),
            ("Autorole", "bc:autorole"),
            ("Feedback", "bc:feedback"),
            ("Showcase", "bc:showcase"),
            ("Partnerships", "bc:partnerships"),
        ],
        "logging": [("Logs", "bc:logs")],
        "partnerships": [("Partnerships", "bc:partnerships")],
        "staff": [
            ("Moderation guide", "bc:moderation_help"),
            ("Protection", "bc:protection"),
            ("Partnerships", "bc:partnerships"),
        ],
        "configuration": [
            ("Welcome", "bc:welcome"),
            ("Goodbye", "bc:goodbye"),
            ("Logs", "bc:logs"),
            ("Feedback", "bc:feedback"),
            ("Autorole", "bc:autorole"),
            ("Showcase", "bc:showcase"),
            ("Ticket setup", "bc:ticket_setup"),
        ],
    }

    def __init__(self, bot, section: str = "overview"):
        super().__init__(timeout=None)
        self.bot = bot
        title, body = PANEL_SECTIONS.get(section, PANEL_SECTIONS["overview"])
        children = [
            compact_display(
                f"# BloomCode Bot · {title}\n{body}\n\n"
                "Commands: `?help` / `/help` · Product information: `?info` / `/info`."
            ),
            ActionRow(StaffSectionSelect()),
        ]
        actions = self.SECTION_ACTIONS.get(section, self.SECTION_ACTIONS["overview"])
        for offset in range(0, len(actions), 4):
            children.append(ActionRow(*[
                StaffActionButton(bot, label, custom_id)
                for label, custom_id in actions[offset:offset + 4]
            ]))
        self.add_item(Container(*children))


class StaffSectionSelect(Select):
    def __init__(self):
        super().__init__(
            placeholder="Select a staff section",
            min_values=1,
            max_values=1,
            custom_id="bc:staff:section",
            options=[discord.SelectOption(label=value[0], value=key) for key, value in PANEL_SECTIONS.items()],
        )

    async def callback(self, interaction: discord.Interaction):
        if not _can_manage_panel(interaction.user, self.view.bot, interaction.guild):
            return await interaction.response.send_message("Manage Server is required to use the staff panel.", ephemeral=True)
        await interaction.response.edit_message(view=StaffPanelView(self.view.bot, self.values[0]))


def _can_configure(user) -> bool:
    if not isinstance(user, discord.Member):
        return False
    permissions = user.guild_permissions
    return permissions.administrator or permissions.manage_guild


def _can_manage_panel(user, bot=None, guild=None) -> bool:
    return _can_configure(user)


def _is_ticket_staff(member: discord.Member, role: discord.Role | None) -> bool:
    permissions = member.guild_permissions
    return bool(
        permissions.administrator
        or permissions.manage_guild
        or (role is not None and role in member.roles)
    )


class SetupModal(Modal):
    def __init__(self, bot, kind: str):
        self.bot, self.kind = bot, kind
        titles = {
            "welcome": "Welcome channel",
            "goodbye": "Goodbye channel",
            "logs": "Log channel",
            "feedback": "Feedback channel",
            "autorole": "Autorole configuration",
            "showcase": "Project showcase channel",
            "ticket_setup": "Ticket configuration",
        }
        super().__init__(title=titles[kind])
        if kind == "ticket_setup":
            self.category = TextInput(placeholder="Numeric category channel ID", max_length=22)
            self.role = TextInput(placeholder="Numeric support role ID", max_length=22)
            self.transcript = TextInput(placeholder="Numeric text channel ID (optional)", required=False, max_length=22)
            self.add_item(Label(text="Ticket category ID", component=self.category))
            self.add_item(Label(text="Support staff role ID", component=self.role))
            self.add_item(Label(text="Transcript channel ID", description="Optional; if set, transcript delivery there is required.", component=self.transcript))
        elif kind == "autorole":
            self.role = TextInput(placeholder="Numeric role ID or off", max_length=22)
            self.add_item(Label(text="Autorole", component=self.role))
        else:
            self.channel = TextInput(placeholder="Numeric text channel ID", max_length=22)
            self.add_item(Label(text="Text channel ID", component=self.channel))

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not _can_manage_panel(interaction.user, self.bot, interaction.guild):
            return await interaction.response.send_message("Manage Server is required.", ephemeral=True)
        db, guild = self.bot.db, interaction.guild
        if self.kind == "autorole":
            if not isinstance(interaction.user, discord.Member) or not interaction.user.guild_permissions.manage_roles:
                return await interaction.response.send_message("Manage Roles is required.", ephemeral=True)
            if self.role.value.strip().lower() == "off":
                db.set_config(guild.id, autorole_id=None)
                return await interaction.response.send_message("Autorole disabled.", ephemeral=True)
            try:
                role_id = int(self.role.value.strip())
            except ValueError:
                return await interaction.response.send_message("Enter a valid role ID or `off`.", ephemeral=True)
            role = guild.get_role(role_id)
            me = guild.me
            if not me or not me.guild_permissions.manage_roles:
                return await interaction.response.send_message("The bot needs Manage Roles to assign an autorole.", ephemeral=True)
            if not role or role.is_default() or role.managed or role >= me.top_role:
                return await interaction.response.send_message("Role not found or bot role hierarchy prevents assignment.", ephemeral=True)
            if interaction.user.id != guild.owner_id and role >= interaction.user.top_role:
                return await interaction.response.send_message("Your highest role must be above the autorole you configure.", ephemeral=True)
            db.set_config(guild.id, autorole_id=role_id)
            return await interaction.response.send_message(f"Autorole set to {role.mention}.", ephemeral=True)

        if self.kind == "ticket_setup":
            try:
                category_id = int(self.category.value.strip())
                role_id = int(self.role.value.strip())
                transcript_id = int(self.transcript.value.strip()) if self.transcript.value.strip() else None
            except ValueError:
                return await interaction.response.send_message("Enter valid numeric IDs.", ephemeral=True)
            category = guild.get_channel(category_id)
            role = guild.get_role(role_id)
            transcript = guild.get_channel(transcript_id) if transcript_id else None
            if not isinstance(category, discord.CategoryChannel) or not role or role.is_default() or role.managed:
                return await interaction.response.send_message("Ticket category or a normal support role was not found.", ephemeral=True)
            if transcript_id and not isinstance(transcript, discord.TextChannel):
                return await interaction.response.send_message("Transcript destination must be a text channel.", ephemeral=True)
            db.set_config(
                guild.id,
                ticket_category_id=category_id,
                ticket_staff_role_id=role_id,
                ticket_transcript_channel_id=transcript_id,
            )
            return await interaction.response.send_message("Ticket configuration saved.", ephemeral=True)

        try:
            channel_id = int(self.channel.value.strip())
        except ValueError:
            return await interaction.response.send_message("Enter a valid channel ID.", ephemeral=True)
        channel = guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("That text channel was not found.", ephemeral=True)
        field = {
            "welcome": "welcome_channel_id",
            "goodbye": "goodbye_channel_id",
            "logs": "log_channel_id",
            "feedback": "feedback_channel_id",
            "showcase": "showcase_channel_id",
        }[self.kind]
        db.set_config(guild.id, **{field: channel_id})
        await interaction.response.send_message(f"{self.kind.title()} channel set to {channel.mention}.", ephemeral=True)


class StaffActionButton(Button):
    def __init__(self, bot, label: str, custom_id: str):
        super().__init__(label=label, custom_id=custom_id, style=discord.ButtonStyle.primary if custom_id.endswith(("ticket_publish", "ticket_setup")) else discord.ButtonStyle.secondary)
        self.bot = bot

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not _can_manage_panel(interaction.user, self.bot, interaction.guild):
            return await interaction.response.send_message("Manage Server is required to use this staff control.", ephemeral=True)
        kind = self.custom_id.split(":")[-1]
        if kind in {"ticket_publish", "protection"} and not _can_configure(interaction.user):
            return await interaction.response.send_message("Manage Server is required for this configuration action.", ephemeral=True)
        if kind in {"welcome", "goodbye", "logs", "feedback", "showcase", "ticket_setup", "autorole"} and not _can_configure(interaction.user):
            return await interaction.response.send_message("Manage Server is required to change server configuration.", ephemeral=True)
        if kind == "autorole" and not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message("Manage Roles is required.", ephemeral=True)
        if kind in {"welcome", "goodbye", "logs", "feedback", "showcase", "autorole", "ticket_setup"}:
            return await interaction.response.send_modal(SetupModal(self.bot, kind))
        if kind == "ticket_publish":
            cfg = self.bot.db.config(interaction.guild.id)
            category = interaction.guild.get_channel(cfg.get("ticket_category_id") or 0)
            role = interaction.guild.get_role(cfg.get("ticket_staff_role_id") or 0)
            if not isinstance(category, discord.CategoryChannel) or not role:
                return await interaction.response.send_message("Configure a valid ticket category and support role first.", ephemeral=True)
            if not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
                return await interaction.response.send_message("Publish the panel in a text channel.", ephemeral=True)
            await interaction.response.defer(ephemeral=True)
            await interaction.channel.send(view=TicketPanelView(self.bot))
            return await interaction.followup.send("BloomCode support panel published.", ephemeral=True)
        if kind == "protection":
            cfg = self.bot.db.config(interaction.guild.id)
            trusted = self.bot.db.trusted_users(interaction.guild.id)
            text = (
                f"Anti-nuke monitoring: **{'ON' if cfg['anti_nuke_enabled'] else 'OFF'}**\n"
                f"Threshold: **{cfg['anti_nuke_threshold']} actions / {cfg['anti_nuke_window']} seconds**\n"
                f"Response: **{cfg['anti_nuke_action']}**\n"
                f"Trusted executors: **{len(trusted)}**\n"
                f"Automod: **{'ON' if cfg['automod_enabled'] else 'OFF'}**\n\n"
                "Configure with `?antinuke true 3 12 timeout` or `/antinuke` and manage trusted users with `?trust add @member` / `?trust remove @member`."
            )
            return await interaction.response.send_message(view=v2_view("Server protection", text), ephemeral=True)
        if kind == "partnerships":
            return await interaction.response.send_message(view=PartnershipQueueView(self.bot, interaction.guild.id), ephemeral=True)
        if kind == "moderation_help":
            text = (
                "`?warn @member reason` · `?warnings @member` · `?timeout @member 10m reason`\n"
                "`?kick @member reason` · `?ban @member reason` · `?unban user_id reason`\n"
                "`?purge 1-100` · `?lock` · `?unlock` · `?slowmode seconds`\n\n"
                "The matching slash commands are registered for hybrid commands. Commands still enforce Discord permissions and role hierarchy."
            )
            return await interaction.response.send_message(view=v2_view("Moderation commands", text), ephemeral=True)


class PartnershipQueueView(ExpiringLayoutView):
    def __init__(self, bot, guild_id: int):
        super().__init__(timeout=300)
        self.bot = bot
        self.guild_id = guild_id
        rows = bot.db.pending_partnerships(guild_id)
        options = [
            discord.SelectOption(
                label=f"Request #{row['id']} · {str(row['invite_url'])[:45]}",
                value=str(row["id"]),
                description=str(row["description"])[:90] or "No description",
            )
            for row in rows[:25]
        ]
        body = "\n".join(
            f"**#{row['id']}** · <@{row['applicant_id']}> · {row['status']}"
            for row in rows[:10]
        ) or "There are no pending partnership requests."
        children = [compact_display("# Partnership review queue\n" + body)]
        if options:
            children.append(ActionRow(PartnershipSelect(bot, guild_id, options)))
        self.add_item(Container(*children))


class PartnershipSelect(Select):
    def __init__(self, bot, guild_id: int, options):
        super().__init__(placeholder="Choose a partnership request", min_values=1, max_values=1, options=options)
        self.bot = bot
        self.guild_id = guild_id

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not _can_manage_panel(interaction.user, self.bot, interaction.guild):
            return await interaction.response.send_message("Manage Server is required.", ephemeral=True)
        row = self.bot.db.partnership(self.guild_id, int(self.values[0]))
        if not row or row["status"] != "pending":
            return await interaction.response.send_message("That request is no longer pending.", ephemeral=True)
        body = (
            f"**Applicant:** <@{row['applicant_id']}>\n"
            f"**Invite:** {row['invite_url']}\n"
            f"**Description:** {redact_sensitive(row['description'])}"
        )
        await interaction.response.edit_message(view=PartnershipDecisionView(self.bot, self.guild_id, row["id"], body))


class PartnershipDecisionView(ExpiringLayoutView):
    def __init__(self, bot, guild_id: int, request_id: int, body: str):
        super().__init__(timeout=300)
        self.add_item(Container(
            compact_display(f"# Partnership request #{request_id}\n{body}"),
            ActionRow(
                PartnershipDecisionButton(bot, guild_id, request_id, "approve"),
                PartnershipDecisionButton(bot, guild_id, request_id, "reject"),
            ),
        ))


class PartnershipDecisionButton(Button):
    def __init__(self, bot, guild_id: int, request_id: int, decision: str):
        label = "Approve" if decision == "approve" else "Reject"
        style = discord.ButtonStyle.success if decision == "approve" else discord.ButtonStyle.danger
        super().__init__(label=label, style=style, custom_id=f"bc:partner:{decision}:{request_id}")
        self.bot, self.guild_id, self.request_id, self.decision = bot, guild_id, request_id, decision

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not _can_manage_panel(interaction.user, self.bot, interaction.guild):
            return await interaction.response.send_message("Manage Server is required.", ephemeral=True)
        row = self.bot.db.partnership(self.guild_id, self.request_id)
        if not row or row["status"] != "pending":
            return await interaction.response.send_message("This request has already been reviewed.", ephemeral=True)
        self.bot.db.review_partnership(self.request_id, self.decision, interaction.user.id)
        outcome = "approved" if self.decision == "approve" else "rejected"
        try:
            applicant = interaction.guild.get_member(row["applicant_id"]) or await self.bot.fetch_user(row["applicant_id"])
            await applicant.send(f"Your BloomCode community partnership request #{self.request_id} was {outcome}.")
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            pass
        await send_log(
            interaction.guild, self.bot.db, "Partnership reviewed",
            f"Request: #{self.request_id}\nDecision: {outcome}\nReviewer: {interaction.user.mention}",
        )
        await interaction.response.edit_message(view=v2_view("Partnership review recorded", f"Request **#{self.request_id}** was {outcome}."))


class TicketPanelView(LayoutView):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.add_item(Container(
            compact_display(
                "# 🎫 BloomCode Support\n"
                "Open a private support ticket for the Android IDE, editor, Termux runtime, Git/GitHub workflows, "
                "project tools, Rich Presence, bug reports or feature requests.\n\n"
                "Choose the closest category in the next step. Do not include passwords, access tokens, private keys or `.env` contents."
            ),
            ActionRow(TicketOpenButton(bot)),
        ))


class TicketOpenButton(Button):
    def __init__(self, bot):
        super().__init__(label="Open ticket", style=discord.ButtonStyle.primary, custom_id="bc:ticket:open")
        self.bot = bot

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return await interaction.response.send_message("Tickets are available inside a server.", ephemeral=True)
        cfg = self.bot.db.config(interaction.guild.id)
        category = interaction.guild.get_channel(cfg.get("ticket_category_id") or 0)
        staff_role = interaction.guild.get_role(cfg.get("ticket_staff_role_id") or 0)
        if not isinstance(category, discord.CategoryChannel) or not staff_role:
            return await interaction.response.send_message("The ticket system is not configured. Please contact staff.", ephemeral=True)
        existing = self.bot.db.open_ticket_for(interaction.guild.id, interaction.user.id)
        if existing:
            old_channel = interaction.guild.get_channel(existing["channel_id"])
            if old_channel:
                return await interaction.response.send_message(f"You already have an open ticket: {old_channel.mention}", ephemeral=True)
            self.bot.db.close_ticket(existing["channel_id"])
        await interaction.response.send_modal(TicketDetailsModal(self.bot))


class TicketDetailsModal(Modal):
    CATEGORIES = [
        ("General Support", "General questions about BloomCode or the community."),
        ("Bug Reports", "Report reproducible problems in the Android app."),
        ("Feature Requests", "Suggest a product improvement."),
        ("Termux / Runtime", "Node.js, Python, Termux setup or execution workflow."),
        ("Git & GitHub", "Git operations, repositories, Actions, Pages or Releases."),
        ("Project & File Management", "Projects, files, imports, exports or backups."),
        ("Discord Rich Presence", "Presence display, privacy or connection issues."),
        ("Partnership Request", "Community partnership enquiries."),
    ]

    def __init__(self, bot):
        self.bot = bot
        super().__init__(title="Open BloomCode support ticket")
        self.category_select = Select(
            placeholder="Choose a support category",
            min_values=1,
            max_values=1,
            required=True,
            custom_id="bc:ticket:modal_category",
            options=[
                discord.SelectOption(label=label, value=label, description=description)
                for label, description in self.CATEGORIES
            ],
        )
        self.details = TextInput(
            style=discord.TextStyle.paragraph,
            placeholder="Include steps, expected behaviour and relevant error text (optional).",
            max_length=1800,
            required=False,
        )
        self.add_item(Label(text="Support category", component=self.category_select))
        self.add_item(Label(
            text="Details",
            description="Do not include passwords, access tokens or private keys.",
            component=self.details,
        ))

    async def on_submit(self, interaction: discord.Interaction):
        guild, member = interaction.guild, interaction.user
        if not guild or not isinstance(member, discord.Member):
            return await interaction.response.send_message("This form must be submitted in a server.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)

        lock = self.bot.ticket_locks.setdefault((guild.id, member.id), asyncio.Lock())
        async with lock:
            cfg = self.bot.db.config(guild.id)
            ticket_category = guild.get_channel(cfg.get("ticket_category_id") or 0)
            staff_role = guild.get_role(cfg.get("ticket_staff_role_id") or 0)
            if not isinstance(ticket_category, discord.CategoryChannel) or not staff_role:
                return await interaction.followup.send("Ticket configuration is missing or was deleted. Please contact staff.", ephemeral=True)
            existing = self.bot.db.open_ticket_for(guild.id, member.id)
            if existing:
                old = guild.get_channel(existing["channel_id"])
                if old:
                    return await interaction.followup.send(f"You already have an open ticket: {old.mention}", ephemeral=True)
                self.bot.db.close_ticket(existing["channel_id"])

            me = guild.me
            if not me or not me.guild_permissions.manage_channels:
                return await interaction.followup.send("The bot needs Manage Channels to create tickets.", ephemeral=True)

            safe_name = "".join(char.lower() if char.isalnum() else "-" for char in member.display_name).strip("-")[:16] or "member"
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                member: discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True,
                    attach_files=True, embed_links=True,
                ),
                staff_role: discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True,
                    attach_files=True, embed_links=True, manage_messages=True,
                ),
                me: discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True,
                    manage_channels=True, manage_messages=True, attach_files=True,
                ),
            }
            selected_category = self.category_select.values[0] if self.category_select.values else ""
            valid_categories = {label for label, _ in self.CATEGORIES}
            if selected_category not in valid_categories:
                return await interaction.followup.send("Choose a valid ticket category and submit again.", ephemeral=True)
            safe_details = redact_sensitive((self.details.value or "").strip())
            if not safe_details:
                safe_details = "No additional details provided."

            channel = None
            try:
                channel = await guild.create_text_channel(
                    f"ticket-{safe_name}",
                    category=ticket_category,
                    overwrites=overwrites,
                    topic=f"BloomCode ticket | opener={member.id} | category={selected_category}",
                    reason=f"BloomCode support ticket opened by {member}",
                )
                inserted = self.bot.db.add_ticket(
                    channel.id, guild.id, member.id, selected_category, "", safe_details,
                )
                if not inserted:
                    await channel.delete(reason="Duplicate open ticket prevented")
                    return await interaction.followup.send(
                        "You already have an open ticket. Please use your existing ticket.",
                        ephemeral=True,
                    )
                await channel.send(
                    view=TicketMessageView(
                        self.bot, member.mention, staff_role.mention, selected_category,
                        safe_details,
                    ),
                    allowed_mentions=discord.AllowedMentions(users=[member], roles=[staff_role]),
                )
                await interaction.followup.send(f"Your private ticket is ready: {channel.mention}", ephemeral=True)
                try:
                    await send_log(
                        guild, self.bot.db, "Ticket opened",
                        f"{channel.mention} · {selected_category} · opened by {member.mention}",
                    )
                except Exception:
                    logging.exception("Ticket %s was created, but its log message failed", channel.id)
            except discord.Forbidden:
                if channel:
                    try:
                        await channel.delete(reason="Ticket setup failed; rollback")
                        self.bot.db.delete_ticket(channel.id)
                    except discord.HTTPException:
                        logging.exception("Could not roll back incomplete ticket channel %s", channel.id)
                        # Keep the database row so the retained private channel remains operable.
                await interaction.followup.send(
                    "I could not create the ticket. Check Manage Channels and category permissions.",
                    ephemeral=True,
                )
            except discord.HTTPException:
                if channel:
                    try:
                        await channel.delete(reason="Ticket setup failed; rollback")
                        self.bot.db.delete_ticket(channel.id)
                    except discord.HTTPException:
                        logging.exception("Could not roll back incomplete ticket channel %s", channel.id)
                        # Keep the database row so the retained private channel remains operable.
                await interaction.followup.send(
                    "Discord returned an error while creating the ticket. Please try again later.",
                    ephemeral=True,
                )
            except Exception:
                logging.exception("Unexpected ticket creation failure for guild %s / user %s", guild.id, member.id)
                if channel:
                    try:
                        await channel.delete(reason="Ticket setup failed; rollback")
                    except discord.NotFound:
                        pass
                    except discord.HTTPException:
                        logging.exception("Could not remove incomplete ticket channel %s", channel.id)
                    else:
                        self.bot.db.delete_ticket(channel.id)
                await interaction.followup.send(
                    "An unexpected error interrupted ticket creation. Please try again or contact staff.",
                    ephemeral=True,
                )


class TicketMessageView(LayoutView):
    def __init__(
        self, bot, opener_mention: str, staff_mention: str, category: str,
        details: str, claimed_by: int | None = None,
    ):
        super().__init__(timeout=None)
        safe_category = discord.utils.escape_markdown(category)
        safe_details = _wrap_code_blocks_for_discord(
            redact_sensitive(details or "").strip() or "No additional details provided."
        )
        greeting = (
            f"# 🎫 {safe_category}\n"
            f"Hello {opener_mention}, welcome to your BloomCode support ticket.\n"
            f"A member of **{staff_mention}** will be with you as soon as possible."
        )
        details_block = f"### Additional Details\n{safe_details}"
        status = f"**Claimed by:** <@{claimed_by}>" if claimed_by else "-# BloomCode Support"
        controls = ActionRow(
            TicketControlButton(bot, "Close Ticket", "bc:ticket:close", discord.ButtonStyle.danger),
            TicketControlButton(
                bot,
                "Unclaim" if claimed_by else "Claim",
                "bc:ticket:unclaim" if claimed_by else "bc:ticket:claim",
                discord.ButtonStyle.secondary if claimed_by else discord.ButtonStyle.primary,
            ),
        )
        self.add_item(Container(
            compact_display(greeting),
            discord.ui.Separator(),
            compact_display(details_block),
            discord.ui.Separator(),
            compact_display(status),
            controls,
        ))


class TicketCloseConfirmView(ExpiringLayoutView):
    def __init__(self, bot):
        super().__init__(timeout=90)
        self.add_item(Container(
            compact_display(
                "**❌ Confirm Ticket Closure**\n"
                "The transcript will be sent to the ticket opener before this channel is deleted."
            ),
            ActionRow(
                TicketControlButton(bot, "Confirm Close", "bc:ticket:confirm_close", discord.ButtonStyle.danger),
                TicketControlButton(bot, "Cancel", "bc:ticket:cancel_close", discord.ButtonStyle.secondary),
            ),
        ))


class TicketControlsView(LayoutView):
    """Persistent routing view for existing ticket messages after a process restart."""
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.add_item(Container(ActionRow(
            TicketControlButton(bot, "Claim", "bc:ticket:claim", discord.ButtonStyle.primary),
            TicketControlButton(bot, "Unclaim", "bc:ticket:unclaim", discord.ButtonStyle.secondary),
            TicketControlButton(bot, "Close", "bc:ticket:close", discord.ButtonStyle.danger),
        )))


class TicketControlButton(Button):
    def __init__(self, bot, label: str, custom_id: str, style=discord.ButtonStyle.secondary):
        super().__init__(label=label, custom_id=custom_id, style=style)
        self.bot = bot

    async def callback(self, interaction: discord.Interaction):
        guild, channel = interaction.guild, interaction.channel
        if not guild or not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("This is not a ticket channel.", ephemeral=True)
        row = self.bot.db.ticket(channel.id)
        if not row or row["status"] != "open":
            return await interaction.response.send_message("This ticket is no longer open.", ephemeral=True)

        cfg = self.bot.db.config(guild.id)
        staff_role = guild.get_role(cfg.get("ticket_staff_role_id") or 0)
        member = interaction.user if isinstance(interaction.user, discord.Member) else None
        staff = bool(member and _is_ticket_staff(member, staff_role))
        action = self.custom_id.rsplit(":", 1)[-1]

        if action == "close":
            if not member or (member.id != row["opener_id"] and not staff):
                return await interaction.response.send_message("Only the ticket opener or configured support staff can close this ticket.", ephemeral=True)
            return await interaction.response.send_message(view=TicketCloseConfirmView(self.bot), ephemeral=True)

        if action == "cancel_close":
            if not member or (member.id != row["opener_id"] and not staff):
                return await interaction.response.send_message("You cannot cancel this ticket closure.", ephemeral=True)
            return await interaction.response.edit_message(
                view=v2_view("Ticket closure cancelled", "The ticket remains open."),
            )

        if action in {"claim", "unclaim"}:
            if not staff:
                return await interaction.response.send_message("Only configured support staff or server managers can claim tickets.", ephemeral=True)
            claimed_by = row["claimed_by"]
            if action == "claim":
                if claimed_by and claimed_by != interaction.user.id:
                    return await interaction.response.send_message(f"This ticket is already claimed by <@{claimed_by}>.", ephemeral=True)
                if not self.bot.db.claim_ticket(channel.id, interaction.user.id):
                    return await interaction.response.send_message("The ticket state changed. Refresh and try again.", ephemeral=True)
                claimed_by = interaction.user.id
            else:
                if not claimed_by:
                    return await interaction.response.send_message("This ticket is not claimed.", ephemeral=True)
                if claimed_by != interaction.user.id and not interaction.user.guild_permissions.manage_guild and not interaction.user.guild_permissions.administrator:
                    return await interaction.response.send_message("Only the claimant or a server manager can unclaim this ticket.", ephemeral=True)
                self.bot.db.claim_ticket(channel.id, None)
                claimed_by = None
            updated = self.bot.db.ticket(channel.id)
            opener = guild.get_member(row["opener_id"])
            opener_mention = opener.mention if opener else f"<@{row['opener_id']}>"
            await interaction.response.edit_message(
                view=TicketMessageView(
                    self.bot, opener_mention, staff_role.mention if staff_role else "Support staff",
                    row["category"] or "General Support",
                    row["details"] or "No additional details provided.", claimed_by,
                ),
            )
            await send_log(
                guild, self.bot.db, "Ticket claimed" if action == "claim" else "Ticket unclaimed",
                f"#{channel.name} · {interaction.user.mention}",
            )
            return

        if action != "confirm_close":
            return await interaction.response.send_message("This ticket control is no longer valid.", ephemeral=True)
        if not member or (member.id != row["opener_id"] and not staff):
            return await interaction.response.send_message("Only the ticket opener or configured support staff can close this ticket.", ephemeral=True)
        if not self.bot.db.begin_close_ticket(channel.id):
            return await interaction.response.send_message("This ticket is already being closed or is no longer open.", ephemeral=True)

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            transcript_channel_id = cfg.get("ticket_transcript_channel_id")
            delivered, delivery_message = await self.bot.ticket_service.deliver_transcript(
                guild, channel, row, interaction.user, transcript_channel_id,
            )
            if not delivered:
                self.bot.db.reopen_ticket(channel.id)
                return await interaction.followup.send(
                    f"{delivery_message} The ticket has been left open. Resolve the issue above and try again.",
                    ephemeral=True,
                )

            # Update the deferred original response before deleting the channel. Do not
            # rely on a second webhook follow-up after channel deletion; Discord may
            # invalidate the interaction's ephemeral message in that edge case.
            await interaction.edit_original_response(
                content=f"Transcript delivered. Closing **#{channel.name}**…"
            )
            try:
                await channel.delete(reason=f"BloomCode ticket closed by {interaction.user}")
            except (discord.Forbidden, discord.HTTPException):
                self.bot.db.reopen_ticket(channel.id)
                await interaction.edit_original_response(
                    content="The transcript was delivered, but Discord would not delete the ticket channel. The ticket remains open."
                )
                return

            self.bot.db.close_ticket(channel.id)
            try:
                await send_log(
                    guild, self.bot.db, "Ticket closed",
                    f"Ticket channel `#{channel.name}` · opener <@{row['opener_id']}> · closed by {interaction.user.mention} · {delivery_message}",
                )
            except Exception:
                logging.exception("Ticket %s closed, but its log message failed", channel.id)
            # The deferred response was updated before deletion. Do not make any
            # more interaction-webhook requests after the ticket channel is removed.
        except Exception:
            logging.exception("Ticket closure failed for channel %s", channel.id)
            self.bot.db.reopen_ticket(channel.id)
            try:
                await interaction.edit_original_response(
                    content="An unexpected error interrupted closure. The ticket has been retained where possible; contact staff if the channel is missing."
                )
            except discord.HTTPException:
                logging.exception("Could not update the closure response for ticket %s", channel.id)
