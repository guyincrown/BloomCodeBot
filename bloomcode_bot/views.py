from __future__ import annotations

import asyncio
import logging

import discord
from discord.ui import (
    ActionRow, Button, ChannelSelect, Container, Label, LayoutView, Modal, RoleSelect, Select,
    Separator, TextDisplay, TextInput,
)

from .checks import send_log
from .security import redact_sensitive


INFO_SECTIONS = {
    "overview": ("Overview", "BloomCode is a coding IDE for Android, built with Kotlin and Jetpack Compose. Write code, manage projects and work with Git from your phone."),
    "editor": ("Code editor", "Syntax highlighting, line numbers, tabs, autocomplete, auto-indent, bracket matching, find and replace (with regex), undo/redo and formatting. Font, size, tab width and wrapping are adjustable.\n\nNot included yet: debugger, code folding and language server support."),
    "languages": ("Languages", "Highlighting for JavaScript, TypeScript, HTML, CSS, Python, Java, Kotlin, C, C++, JSON and Markdown. Many other file types can be created and edited as plain text.\n\nHighlighting a language does not mean it can be run in the app."),
    "projects": ("Projects and files", "Create, rename and delete projects, organise files and folders, start from templates, and import or export ZIP archives and folders."),
    "terminal": ("Terminal", "A built-in Android shell with command history, pipes, redirects and Ctrl+C. It opens in your project folder. Node, Python and compilers are not part of it; use Termux for those."),
    "termux": ("Termux", "Guided setup installs Node.js, Python and Git in Termux. JavaScript runs through Node. `.env` files, private keys and credentials are left out of the project copy sent to Termux."),
    "html": ("HTML preview", "Preview HTML files inside the app. It is a WebView preview, not a full browser or a server."),
    "git": ("Git", "Init, clone, status, diff, stage, commit, push, pull, fetch, branches and history. Add your GitHub credentials in Git settings."),
    "github": ("GitHub", "Sign in to browse and manage repositories, edit remote files, commit, branch and open pull requests. What you can do depends on your repository permissions."),
    "actions": ("GitHub Actions", "View runs, jobs and logs, re-run failed jobs, cancel runs and upload repository secrets."),
    "pages": ("Releases and Pages", "Manage GitHub Releases and GitHub Pages, including custom domains."),
    "security": ("Secret Guard", "Scans commits for likely credentials and sensitive files, can block the commit and masks what it finds. Never post tokens, passwords or `.env` values in Discord."),
    "presence": ("Rich Presence (experimental)", "Shows your editor, terminal, GitHub and build activity on Discord. It has not been verified on a device yet, so expect problems."),
    "profiles": ("Profiles and backups (preview)", "Local profiles and ZIP backup/restore with optional encrypted secrets are in development and may differ between builds. Google Drive backup needs a release build and never includes secrets."),
    "limitations": ("Known limitations", "Files over 2 MB and binary files do not open in the editor. Highlighting turns off above 200k characters. No debugger, code folding or LSP. Bot hosting and advanced Git tools (hunk staging, conflict resolver, diff review) are not built yet."),
    "links": ("Links", "[Website](https://guyincrown.github.io/BloomCode)\n[Android repository](https://github.com/guyincrown/BloomCode)\n[Discord community](https://discord.gg/a5MYaZCCdk)\nDeveloper: guyincrown (isdivreal)"),
}

PANEL_SECTIONS = {
    "overview": ("Staff panel", "Pick a section below, or use a quick action."),
    "general": ("General", "Welcome and goodbye messages, feedback channel and autorole."),
    "moderation": ("Moderation", "Warnings, timeouts, kicks, bans and channel controls."),
    "protection": ("Protection", "Anti-nuke monitoring, trusted users and automod."),
    "tickets": ("Tickets", "Set the category, support role and transcript channel, then publish the panel."),
    "community": ("Community", "Welcome, autorole, feedback, showcases and partnerships."),
    "logging": ("Logging", "Choose where audit messages are sent. Message content is never copied."),
    "partnerships": ("Partnerships", "Review pending partnership requests."),
    "configuration": ("Setup", "Every channel and role setting in one place."),
}


def v2_view(title: str, body: str, *, footer: str | None = None, timeout=180) -> LayoutView:
    view = LayoutView(timeout=timeout)
    header = f"# {title}\n"
    footer_text = f"\n\n-# {footer}" if footer else ""
    available = max(0, 3900 - len(header) - len(footer_text))
    if len(body) > available:
        body = body[:max(0, available - 24)].rstrip() + "\n\n[Content truncated]"
    items = [TextDisplay(header + body)]
    if footer:
        items.extend([Separator(), TextDisplay(f"-# {footer}")])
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
            discord.SelectOption(label=title, value=key, description=body.split(".")[0].replace("`", "")[:95])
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
            TextDisplay(f"# BloomCode\n**{title}**\n{body}"),
            Separator(),
            ActionRow(InfoSelect()),
            ActionRow(
                Button(label="Website", url="https://guyincrown.github.io/BloomCode"),
                Button(label="GitHub", url="https://github.com/guyincrown/BloomCode"),
            ),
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
            TextDisplay(
                f"# {title}\n{body}"
            ),
            Separator(),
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
        text_only = [discord.ChannelType.text]
        if kind == "ticket_setup":
            self.category = ChannelSelect(channel_types=[discord.ChannelType.category])
            self.role = RoleSelect()
            self.transcript = ChannelSelect(channel_types=text_only, required=False, min_values=0)
            self.add_item(Label(text="Ticket category", component=self.category))
            self.add_item(Label(text="Support role", component=self.role))
            self.add_item(Label(text="Transcript channel", description="Optional. Without it, transcripts go to the opener by DM.", component=self.transcript))
        elif kind == "autorole":
            self.role = RoleSelect(required=False, min_values=0)
            self.add_item(Label(text="Role for new members", description="Leave empty to turn autorole off.", component=self.role))
        else:
            self.channel = ChannelSelect(channel_types=text_only)
            self.add_item(Label(text="Channel", component=self.channel))

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not _can_configure(interaction.user):
            return await interaction.response.send_message("Manage Server is required.", ephemeral=True)
        db, guild = self.bot.db, interaction.guild

        async def reply(text):
            await interaction.response.send_message(text, ephemeral=True)

        if self.kind == "autorole":
            if not interaction.user.guild_permissions.manage_roles:
                return await reply("Manage Roles is required.")
            if not self.role.values:
                db.set_config(guild.id, autorole_id=None)
                return await reply("Autorole turned off.")
            role = guild.get_role(self.role.values[0].id)
            me = guild.me
            if not me or not me.guild_permissions.manage_roles:
                return await reply("I need Manage Roles to assign an autorole.")
            if not role or role.is_default() or role.managed or role >= me.top_role:
                return await reply("I can't assign that role. Pick a normal role below my highest role.")
            if interaction.user.id != guild.owner_id and role >= interaction.user.top_role:
                return await reply("That role must be below your highest role.")
            db.set_config(guild.id, autorole_id=role.id)
            return await reply(f"New members will get {role.mention}.")

        if self.kind == "ticket_setup":
            category = guild.get_channel(self.category.values[0].id)
            role = guild.get_role(self.role.values[0].id)
            transcript = guild.get_channel(self.transcript.values[0].id) if self.transcript.values else None
            if not isinstance(category, discord.CategoryChannel) or not role or role.is_default() or role.managed:
                return await reply("Pick a ticket category and a normal support role.")
            db.set_config(
                guild.id,
                ticket_category_id=category.id,
                ticket_staff_role_id=role.id,
                ticket_transcript_channel_id=transcript.id if transcript else None,
            )
            return await reply("Ticket settings saved. You can publish the ticket panel now.")

        channel = guild.get_channel(self.channel.values[0].id)
        if not isinstance(channel, discord.TextChannel):
            return await reply("Pick a text channel.")
        field = {
            "welcome": "welcome_channel_id",
            "goodbye": "goodbye_channel_id",
            "logs": "log_channel_id",
            "feedback": "feedback_channel_id",
            "showcase": "showcase_channel_id",
        }[self.kind]
        db.set_config(guild.id, **{field: channel.id})
        await reply(f"{self.kind.title()} channel set to {channel.mention}.")


class StaffActionButton(Button):
    def __init__(self, bot, label: str, custom_id: str):
        style = discord.ButtonStyle.primary if custom_id in {"bc:ticket_setup", "bc:ticket_publish"} else discord.ButtonStyle.secondary
        super().__init__(label=label, custom_id=custom_id, style=style)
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
        children = [TextDisplay("# Partnership review queue\n" + body)]
        if options:
            children.extend([Separator(), ActionRow(PartnershipSelect(bot, guild_id, options))])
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
            TextDisplay(f"# Partnership request #{request_id}\n{body}"),
            Separator(),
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
        if not self.bot.db.review_partnership(self.request_id, self.decision, interaction.user.id):
            return await interaction.response.send_message("This request has already been reviewed.", ephemeral=True)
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
            TextDisplay(
                "# BloomCode Support\n"
                "Open a private support ticket for the Android IDE, editor, Termux runtime, Git/GitHub workflows, "
                "project tools, Rich Presence, bug reports or feature requests.\n\n"
                "Choose the closest category in the next step. Do not include passwords, access tokens, private keys or `.env` contents."
            ),
            Separator(),
            ActionRow(TicketOpenButton(bot)),
        ))


class TicketOpenButton(Button):
    def __init__(self, bot):
        super().__init__(label="Open Ticket", style=discord.ButtonStyle.primary, custom_id="bc:ticket:open")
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
        self.subject = TextInput(
            placeholder="What do you need help with?",
            max_length=100,
        )
        self.details = TextInput(
            style=discord.TextStyle.paragraph,
            placeholder="Include steps, expected behaviour and relevant error text. Redact secrets.",
            max_length=1800,
        )
        self.add_item(Label(text="Support category", component=self.category_select))
        self.add_item(Label(text="Short subject", component=self.subject))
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
            safe_subject = redact_sensitive(self.subject.value.strip())
            safe_details = redact_sensitive(self.details.value.strip())
            if not safe_subject or not safe_details:
                return await interaction.followup.send("Add a short subject and enough details for staff to help.", ephemeral=True)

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
                    channel.id, guild.id, member.id, selected_category, safe_subject, safe_details,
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
                        safe_subject, safe_details,
                    ),
                    allowed_mentions=discord.AllowedMentions(users=[member.id], roles=[staff_role.id]),
                )
                await interaction.followup.send(f"Your private ticket is ready: {channel.mention}", ephemeral=True)
                await send_log(
                    guild, self.bot.db, "Ticket opened",
                    f"{channel.mention} · {selected_category} · opened by {member.mention}",
                )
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


class TicketMessageView(LayoutView):
    def __init__(
        self, bot, opener_mention: str, staff_mention: str, category: str,
        summary: str, details: str, claimed_by: int | None = None,
    ):
        super().__init__(timeout=None)
        claim_line = f"\n**Claimed by:** <@{claimed_by}>" if claimed_by else "\n**Status:** Waiting for staff claim"
        body = (
            f"{opener_mention} · {staff_mention}\n# BloomCode Support Ticket\n"
            f"**Category:** {discord.utils.escape_markdown(category)}\n"
            f"**Subject:** {discord.utils.escape_markdown(summary)}"
            f"{claim_line}\n\n{redact_sensitive(details)}\n\n"
            "-# Do not share passwords, tokens, private keys or `.env` values."
        )
        self.add_item(Container(
            TextDisplay(body),
            Separator(),
            ActionRow(
                TicketControlButton(bot, "Claim", "bc:ticket:claim", discord.ButtonStyle.success),
                TicketControlButton(bot, "Unclaim", "bc:ticket:unclaim"),
                TicketControlButton(bot, "Close", "bc:ticket:close", discord.ButtonStyle.primary),
            ),
        ))


class TicketCloseConfirmView(ExpiringLayoutView):
    def __init__(self, bot):
        super().__init__(timeout=90)
        self.add_item(Container(
            TextDisplay("# Close this ticket?\nA transcript is saved first. If it cannot be delivered, the ticket stays open."),
            ActionRow(
                TicketControlButton(bot, "Confirm close", "bc:ticket:confirm_close", discord.ButtonStyle.danger),
                TicketControlButton(bot, "Cancel", "bc:ticket:cancel_close", discord.ButtonStyle.secondary),
            ),
        ))


class TicketControlsView(LayoutView):
    """Persistent routing view for existing ticket messages after a process restart."""
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.add_item(Container(ActionRow(
            TicketControlButton(bot, "Claim", "bc:ticket:claim", discord.ButtonStyle.success),
            TicketControlButton(bot, "Unclaim", "bc:ticket:unclaim"),
            TicketControlButton(bot, "Close", "bc:ticket:close", discord.ButtonStyle.primary),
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
                    row["category"] or "General Support", row["subject"] or "Support request",
                    row["details"] or "", claimed_by,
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
                    f"{delivery_message} The ticket has been left open. Fix the transcript destination or DM settings and try again.",
                    ephemeral=True,
                )

            try:
                await channel.delete(reason=f"BloomCode ticket closed by {interaction.user}")
            except discord.NotFound:
                pass
            except (discord.Forbidden, discord.HTTPException):
                self.bot.db.reopen_ticket(channel.id)
                return await interaction.followup.send(
                    "The transcript was saved, but I couldn't delete this channel. Check Manage Channels.",
                    ephemeral=True,
                )

            self.bot.db.close_ticket(channel.id)
            await send_log(
                guild, self.bot.db, "Ticket closed",
                f"`#{channel.name}` · opener <@{row['opener_id']}> · closed by {interaction.user.mention} · transcript delivered.",
            )
        except Exception:
            logging.exception("Ticket closure failed for channel %s", channel.id)
            self.bot.db.reopen_ticket(channel.id)
            try:
                await interaction.followup.send("Closing failed. The ticket is still open; please try again.", ephemeral=True)
            except discord.HTTPException:
                pass
