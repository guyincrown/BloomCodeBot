from __future__ import annotations

import discord
from discord.ui import LayoutView, Container, TextDisplay, Separator, ActionRow, Button, Select, Modal, TextInput
from .checks import is_staff, send_log
from .security import redact_sensitive
from .services.transcript_service import build_html_transcript
from .security import redact_sensitive

INFO_SECTIONS = {
    "overview": ("About BloomCode", "BloomCode is an Android coding IDE. This bot supports its developer community; it is a separate Discord service, not part of the Android application."),
    "editor": ("Code editor", "The supplied BloomCode 1.0.0 APK contains the editor module and syntax-highlighting implementation. The app package also contains editor search and completion-related components."),
    "languages": ("Languages and editing", "BloomCode's APK includes syntax/highlighting infrastructure. The supplied APK strings do not provide a complete authoritative list of supported programming languages, so this bot does not publish an invented list."),
    "runtime": ("JavaScript and Termux", "The APK contains a Termux execution integration and Termux Run implementation. JavaScript execution depends on the Termux environment; Termux must be installed and configured on the device."),
    "html": ("HTML preview", "The supplied APK includes a JavaScript/HTML preview example. This information centre does not claim browser compatibility or preview capabilities beyond what can be verified in the supplied build."),
    "files": ("Projects and files", "The APK includes project and file-tree management, project templates, file operations and archive/backup components. It also includes an offline commit queue. Use the app's project and file interfaces for local work."),
    "git": ("Git and GitHub", "The APK contains Git management, repository authentication, remote file operations, branch/status and commit-related components, plus GitHub repository management flows."),
    "actions": ("GitHub Actions", "The APK contains GitHub Actions workflow/job components and repository Actions secrets management. Actions secrets are encrypted on-device with the repository public key before upload; GitHub does not return existing secret values. Availability depends on repository permissions and GitHub configuration."),
    "pages": ("Releases and GitHub Pages", "The APK contains release and Pages-related screens and operations. GitHub Pages can be unavailable for a repository; the app itself surfaces that state."),
    "security": ("Secret Guard", "The APK contains SecretGuard and SecretStore components. It can block commits that appear to contain secrets, keeps .env/key files out of the Termux project copy, and provides encrypted secret handling. Never share access tokens, passwords, private keys or .env contents in public channels or tickets."),
    "rpc": ("Discord Rich Presence", "The APK includes Discord Rich Presence modules and a native Bloom Discord library. Presence behaviour depends on the relevant Discord/device integration being available."),
    "backups": ("Backups", "The APK describes backups containing profiles, settings, Hub preferences, the offline commit queue and project files, while excluding node_modules, .env and key files. Google cloud backups do not include secrets. The APK also describes optional passphrase-encrypted secrets in a local backup. Keep independent copies of important projects."),
    "profiles": ("Profiles and preferences", "The APK contains profile data and Hub preferences, including watched repositories and notification toggles. These preferences are also referenced by the backup system."),
    "developer": ("Developer and project links", "Website: https://GuyInCrown.github.io/BloomCode\nRepository: https://github.com/guyincrown/BloomCode\nCommunity: https://discord.gg/a5MYaZCCdk\nThese links were supplied by the developer or found in the provided APK."),
}

PANEL_SECTIONS = {
    "overview": ("Staff control centre", "Manage the BloomCode community from Discord. Every action is checked again when its component is used; opening this panel does not grant permissions."),
    "general": ("General", "Configure welcome/goodbye channels, feedback routing and autorole."),
    "moderation": ("Moderation", "Use warn, warnings, timeout, kick, ban, unban, purge, lock, unlock and slowmode. Role hierarchy is enforced."),
    "protection": ("Server protection", "Configure audit-log based anti-nuke monitoring and basic automod. Detection is reactive and cannot guarantee prevention or restore deleted objects."),
    "tickets": ("Support tickets", "Configure a private ticket category, support role and transcript destination, then publish the support panel."),
    "community": ("Community", "Welcome, goodbye, autorole, feedback and member activity settings."),
    "logging": ("Logging", "Set the destination for moderation and community audit messages. Secrets are redacted from transcript output."),
    "partnerships": ("Partnerships", "Review pending community partnership requests."),
    "staff": ("Staff tools", "Staff-only controls use server permissions and configured support roles."),
    "configuration": ("Configuration", "Setup changes require Manage Server; role assignment configuration requires Manage Roles."),
}


def v2_view(title: str, body: str, *, footer: str | None = None, timeout=180) -> LayoutView:
    view = LayoutView(timeout=timeout)
    container = Container()
    container.add_item(TextDisplay(f"# {title}\n{body}"))
    if footer:
        container.add_item(Separator())
        container.add_item(TextDisplay(f"-# {footer}"))
    view.add_item(container)
    return view


class InfoSelect(Select):
    def __init__(self):
        super().__init__(placeholder="Explore BloomCode", min_values=1, max_values=1,
            custom_id="bc:info:select", options=[
                discord.SelectOption(label=title, value=key, description=body.split(".")[0][:95])
                for key, (title, body) in INFO_SECTIONS.items()
            ])

    async def callback(self, interaction: discord.Interaction):
        title, body = INFO_SECTIONS[self.values[0]]
        view = InfoView(selected=self.values[0])
        await interaction.response.edit_message(view=view)


class InfoView(LayoutView):
    def __init__(self, selected="overview"):
        super().__init__(timeout=300)
        self.add_item(Container(TextDisplay(
            f"# BloomCode\nAn Android coding IDE and its developer community.\n\n**{INFO_SECTIONS[selected][0]}**\n{INFO_SECTIONS[selected][1]}\n\n[Website](https://GuyInCrown.github.io/BloomCode) · [GitHub repository](https://github.com/guyincrown/BloomCode)"
        ), Separator(), ActionRow(InfoSelect())))


class StaffPanelView(LayoutView):
    def __init__(self, bot, section="overview"):
        super().__init__(timeout=None)
        self.bot = bot
        title, body = PANEL_SECTIONS[section]
        self.add_item(Container(
            TextDisplay(f"# BloomCode Bot · {title}\n{body}\n\nSelect a section or use a control below. Commands and component actions enforce permissions independently."),
            Separator(),
            ActionRow(StaffSectionSelect()),
            ActionRow(
                StaffActionButton(bot, "Welcome", "bc:welcome"),
                StaffActionButton(bot, "Goodbye", "bc:goodbye"),
                StaffActionButton(bot, "Logs", "bc:logs"),
                StaffActionButton(bot, "Feedback", "bc:feedback"),
            ),
            ActionRow(
                StaffActionButton(bot, "Autorole", "bc:autorole"),
                StaffActionButton(bot, "Ticket setup", "bc:ticket_setup"),
                StaffActionButton(bot, "Publish tickets", "bc:ticket_publish"),
            ),
            ActionRow(
                StaffActionButton(bot, "Protection", "bc:protection"),
                StaffActionButton(bot, "Partnerships", "bc:partnerships"),
            ),
        ))


class StaffSectionSelect(Select):
    def __init__(self):
        super().__init__(placeholder="Select a staff section", min_values=1, max_values=1,
            custom_id="bc:staff:section", options=[discord.SelectOption(label=v[0], value=k) for k, v in PANEL_SECTIONS.items()])

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user):
            return await interaction.response.send_message("Staff access is required.", ephemeral=True)
        view = StaffPanelView(self.view.bot, self.values[0])
        await interaction.response.edit_message(view=view)


class SetupModal(Modal):
    def __init__(self, bot, kind: str):
        self.bot, self.kind = bot, kind
        titles = {"welcome":"Welcome channel", "goodbye":"Goodbye channel", "logs":"Log channel", "feedback":"Feedback channel", "autorole":"Autorole configuration", "ticket_setup":"Ticket configuration"}
        super().__init__(title=titles[kind])
        if kind == "ticket_setup":
            self.category = TextInput(label="Ticket category ID", max_length=22)
            self.role = TextInput(label="Support staff role ID", max_length=22)
            self.transcript = TextInput(label="Transcript channel ID (optional)", required=False, max_length=22)
            self.add_item(self.category); self.add_item(self.role); self.add_item(self.transcript)
        elif kind == "autorole":
            self.role = TextInput(label="Autorole ID or off", max_length=22)
            self.add_item(self.role)
        else:
            self.channel = TextInput(label="Text channel ID", max_length=22)
            self.add_item(self.channel)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member) or not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("Manage Server is required.", ephemeral=True)
        db, guild = self.bot.db, interaction.guild
        if self.kind == "autorole":
            if not interaction.user.guild_permissions.manage_roles:
                return await interaction.response.send_message("Manage Roles is required.", ephemeral=True)
            if self.role.value.strip().lower() == "off":
                db.set_config(guild.id, autorole_id=None)
                return await interaction.response.send_message("Autorole disabled.", ephemeral=True)
            try: role_id = int(self.role.value)
            except ValueError: return await interaction.response.send_message("Enter a valid role ID or `off`.", ephemeral=True)
            role = guild.get_role(role_id)
            if not role or role.is_default() or role.managed or not guild.me or role >= guild.me.top_role:
                return await interaction.response.send_message("Role not found or bot role hierarchy prevents assignment.", ephemeral=True)
            db.set_config(guild.id, autorole_id=role_id)
            return await interaction.response.send_message(f"Autorole set to {role.mention}.", ephemeral=True)
        if self.kind == "ticket_setup":
            try:
                category_id, role_id = int(self.category.value), int(self.role.value)
                transcript_id = int(self.transcript.value) if self.transcript.value.strip() else None
            except ValueError: return await interaction.response.send_message("Enter valid numeric IDs.", ephemeral=True)
            category, role = guild.get_channel(category_id), guild.get_role(role_id)
            transcript = guild.get_channel(transcript_id) if transcript_id else None
            if not isinstance(category, discord.CategoryChannel) or not role:
                return await interaction.response.send_message("Ticket category or staff role not found.", ephemeral=True)
            if transcript_id and not isinstance(transcript, discord.TextChannel):
                return await interaction.response.send_message("Transcript destination must be a text channel.", ephemeral=True)
            db.set_config(guild.id, ticket_category_id=category_id, ticket_staff_role_id=role_id, ticket_transcript_channel_id=transcript_id)
            return await interaction.response.send_message("Ticket configuration saved.", ephemeral=True)
        try: channel_id = int(self.channel.value)
        except ValueError: return await interaction.response.send_message("Enter a valid channel ID.", ephemeral=True)
        channel = guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("That text channel was not found.", ephemeral=True)
        field = {"welcome":"welcome_channel_id", "goodbye":"goodbye_channel_id", "logs":"log_channel_id", "feedback":"feedback_channel_id"}[self.kind]
        db.set_config(guild.id, **{field: channel_id})
        await interaction.response.send_message(f"{self.kind.title()} channel set to {channel.mention}.", ephemeral=True)


class StaffActionButton(Button):
    def __init__(self, bot, label, custom_id):
        super().__init__(label=label, custom_id=custom_id, style=discord.ButtonStyle.secondary)
        self.bot = bot

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user):
            return await interaction.response.send_message("Staff access is required.", ephemeral=True)
        kind = self.custom_id.split(":")[-1]
        if kind == "autorole" and not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message("Manage Roles is required.", ephemeral=True)
        if kind not in {"autorole"} and not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("Manage Server is required for this setup action.", ephemeral=True)
        if kind in {"welcome", "goodbye", "logs", "feedback", "autorole", "ticket_setup"}:
            return await interaction.response.send_modal(SetupModal(self.bot, kind))
        if kind == "ticket_publish":
            cfg = self.bot.db.config(interaction.guild.id)
            if not cfg.get("ticket_category_id") or not cfg.get("ticket_staff_role_id"):
                return await interaction.response.send_message("Configure the ticket category and staff role first.", ephemeral=True)
            await interaction.response.defer(ephemeral=True)
            await interaction.channel.send(view=TicketPanelView(self.bot))
            return await interaction.followup.send("Support panel published.", ephemeral=True)
        if kind == "protection":
            cfg = self.bot.db.config(interaction.guild.id)
            return await interaction.response.send_message(view=v2_view("Protection settings", f"Anti-nuke: **{'ON' if cfg['anti_nuke_enabled'] else 'OFF'}**\nAutomod: **{'ON' if cfg['automod_enabled'] else 'OFF'}**\n\nUse `?antinuke true 3` or `/antinuke` to configure monitoring."), ephemeral=True)
        if kind == "partnerships":
            rows = self.bot.db.pending_partnerships(interaction.guild.id)
            text = "\n".join(f"**Request #{r['id']}** · <@{r['applicant_id']}>\n{r['invite_url']}\n{r['description'][:240]}" for r in rows[:8]) or "No pending partnership requests."
            return await interaction.response.send_message(view=v2_view("Partnership queue", text), ephemeral=True)


class TicketPanelView(LayoutView):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.add_item(Container(
            TextDisplay("# BloomCode Support\nGet help with the BloomCode IDE, editor, Termux runtime, Git/GitHub workflows, project tools or report a verified app issue. Select a category to open a private ticket.\n\nPlease do not include passwords, access tokens, private keys or `.env` contents."),
            Separator(), ActionRow(TicketOpenButton(bot))))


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
        await interaction.response.send_message(view=TicketCategoryView(self.bot), ephemeral=True)


class TicketCategoryView(LayoutView):
    def __init__(self, bot):
        super().__init__(timeout=120)
        self.add_item(Container(TextDisplay("# New support ticket\nChoose the area that best describes your request."), ActionRow(TicketCategorySelect(bot))))


class TicketCategorySelect(Select):
    def __init__(self, bot):
        self.bot = bot
        options = [
            discord.SelectOption(label="General Support", value="General Support"),
            discord.SelectOption(label="Bug Report", value="Bug Report"),
            discord.SelectOption(label="Feature Request", value="Feature Request"),
            discord.SelectOption(label="Termux / Runtime", value="Termux / Runtime"),
            discord.SelectOption(label="Git & GitHub", value="Git & GitHub"),
            discord.SelectOption(label="Project & File Management", value="Project & File Management"),
            discord.SelectOption(label="Discord Rich Presence", value="Discord Rich Presence"),
        ]
        super().__init__(placeholder="Choose a ticket category", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(TicketDetailsModal(self.bot, self.values[0]))


class TicketDetailsModal(Modal):
    def __init__(self, bot, category):
        self.bot, self.category = bot, category
        super().__init__(title="Open BloomCode support ticket")
        self.summary = TextInput(label="Short subject", placeholder="What do you need help with?", max_length=100)
        self.details = TextInput(label="Details", style=discord.TextStyle.paragraph, placeholder="Include steps, expected behaviour and relevant error text. Redact secrets.", max_length=1800)
        self.add_item(self.summary); self.add_item(self.details)

    async def on_submit(self, interaction: discord.Interaction):
        guild, member = interaction.guild, interaction.user
        if not guild or not isinstance(member, discord.Member):
            return await interaction.response.send_message("This form must be submitted in a server.", ephemeral=True)
        cfg = self.bot.db.config(guild.id)
        category = guild.get_channel(cfg.get("ticket_category_id") or 0)
        staff_role = guild.get_role(cfg.get("ticket_staff_role_id") or 0)
        if not isinstance(category, discord.CategoryChannel) or not staff_role:
            return await interaction.response.send_message("Ticket configuration is missing or was deleted. Please contact staff.", ephemeral=True)
        existing = self.bot.db.open_ticket_for(guild.id, member.id)
        if existing:
            old = guild.get_channel(existing["channel_id"])
            if old: return await interaction.response.send_message(f"You already have an open ticket: {old.mention}", ephemeral=True)
        me = guild.me
        if not me or not me.guild_permissions.manage_channels:
            return await interaction.response.send_message("The bot needs Manage Channels to create tickets.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        safe_name = ''.join(c.lower() if c.isalnum() else '-' for c in member.display_name).strip('-')[:16] or 'member'
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True),
            staff_role: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_messages=True),
            me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_channels=True, manage_messages=True),
        }
        channel = None
        try:
            channel = await guild.create_text_channel(f"ticket-{safe_name}", category=category, overwrites=overwrites,
                topic=f"BloomCode ticket | opener={member.id} | category={self.category}", reason=f"Support ticket opened by {member}")
            safe_subject = redact_sensitive(self.summary.value)
            safe_details = redact_sensitive(self.details.value)
            self.bot.db.add_ticket(channel.id, guild.id, member.id, self.category, safe_subject, safe_details)
            await channel.send(view=TicketMessageView(self.bot, member.mention, staff_role.mention, self.category, safe_subject, safe_details), allowed_mentions=discord.AllowedMentions.none())
            await interaction.followup.send(f"Your private ticket is ready: {channel.mention}", ephemeral=True)
            await send_log(guild, self.bot.db, "Ticket opened", f"{channel.mention} · {self.category} · opened by {member.mention}")
        except discord.Forbidden:
            if channel:
                try: await channel.delete(reason="Ticket setup failed; permission rollback")
                except discord.HTTPException: pass
            await interaction.followup.send("I could not create the ticket. Check Manage Channels and category permissions.", ephemeral=True)
        except discord.HTTPException:
            if channel:
                try: await channel.delete(reason="Ticket setup failed; permission rollback")
                except discord.HTTPException: pass
            await interaction.followup.send("Discord returned an error while creating the ticket. No ticket was registered.", ephemeral=True)


class TicketMessageView(LayoutView):
    def __init__(self, bot, opener_mention, staff_mention, category, summary, details):
        super().__init__(timeout=None)
        from .security import redact_sensitive
        body = redact_sensitive(details)
        self.add_item(Container(TextDisplay(
            f"{opener_mention} · {staff_mention}\n# BloomCode Support Ticket\n**Category:** {discord.utils.escape_markdown(category)}\n**Subject:** {discord.utils.escape_markdown(summary)}\n\n{body}\n\n-# Do not share passwords, tokens, private keys or `.env` values."
        ), Separator(), ActionRow(
            TicketControlButton(bot, "Claim", "bc:ticket:claim"),
            TicketControlButton(bot, "Unclaim", "bc:ticket:unclaim"),
            TicketControlButton(bot, "Close", "bc:ticket:close", discord.ButtonStyle.danger),
        )))


class TicketCloseConfirmView(LayoutView):
    def __init__(self, bot):
        super().__init__(timeout=60)
        self.add_item(Container(
            TextDisplay("# Close this ticket?\nA transcript must be delivered before the ticket channel is removed."),
            ActionRow(
                TicketControlButton(bot, "Confirm close", "bc:ticket:confirm_close", discord.ButtonStyle.danger),
                TicketControlButton(bot, "Cancel", "bc:ticket:cancel_close", discord.ButtonStyle.secondary),
            )
        ))


class TicketControlsView(LayoutView):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot
        self.add_item(Container(ActionRow(
            TicketControlButton(bot, "Claim", "bc:ticket:claim"),
            TicketControlButton(bot, "Unclaim", "bc:ticket:unclaim"),
            TicketControlButton(bot, "Close", "bc:ticket:close", discord.ButtonStyle.danger),
        )))


class TicketControlButton(Button):
    def __init__(self, bot, label, custom_id, style=discord.ButtonStyle.secondary):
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
        role = guild.get_role(cfg.get("ticket_staff_role_id") or 0)
        member = interaction.user if isinstance(interaction.user, discord.Member) else None
        staff = bool(member and (is_staff(member) or (role and role in member.roles)))
        action = self.custom_id.rsplit(":", 1)[-1]
        if action == "close":
            return await interaction.response.send_message(view=TicketCloseConfirmView(self.bot), ephemeral=True)
        if action == "cancel_close":
            return await interaction.response.send_message("Ticket closure cancelled.", ephemeral=True)
        if action in {"claim", "unclaim"}:
            if not staff:
                return await interaction.response.send_message("Only configured support staff can claim tickets.", ephemeral=True)
            claimed_by = row["claimed_by"] if "claimed_by" in row.keys() else None
            if action == "claim":
                if claimed_by and claimed_by != interaction.user.id:
                    return await interaction.response.send_message(f"This ticket is already claimed by <@{claimed_by}>.", ephemeral=True)
                self.bot.db.claim_ticket(channel.id, interaction.user.id)
                await interaction.response.send_message(f"Ticket claimed by {interaction.user.mention}.", ephemeral=True)
                await send_log(guild, self.bot.db, "Ticket claimed", f"#{channel.name} claimed by {interaction.user.mention}.")
                return
            if not claimed_by:
                return await interaction.response.send_message("This ticket is not claimed.", ephemeral=True)
            if claimed_by != interaction.user.id and not interaction.user.guild_permissions.manage_guild:
                return await interaction.response.send_message("Only the claimant or a server manager can unclaim this ticket.", ephemeral=True)
            self.bot.db.claim_ticket(channel.id, None)
            await interaction.response.send_message("Ticket unclaimed.", ephemeral=True)
            await send_log(guild, self.bot.db, "Ticket unclaimed", f"#{channel.name} unclaimed by {interaction.user.mention}.")
            return
        if action != "confirm_close":
            return await interaction.response.send_message("This ticket control is no longer valid.", ephemeral=True)
        if interaction.user.id != row["opener_id"] and not staff:
            return await interaction.response.send_message("Only the ticket opener or support staff can close this ticket.", ephemeral=True)
        if not staff and interaction.user.id != row["opener_id"]:
            return await interaction.response.send_message("You cannot close this ticket.", ephemeral=True)
        await interaction.response.send_message("Preparing the transcript and closing this ticket…", ephemeral=True)
        try:
            html = await build_html_transcript(channel)
            import io
            transcript_channel = guild.get_channel(cfg.get("ticket_transcript_channel_id") or 0)
            channel_configured = isinstance(transcript_channel, discord.TextChannel)
            channel_delivered = False
            dm_delivered = False
            if channel_configured:
                try:
                    channel_file = discord.File(io.BytesIO(html.encode("utf-8")), filename=f"ticket-{channel.id}.html")
                    await transcript_channel.send(
                        f"Transcript · #{channel.name} · opener <@{row['opener_id']}> · closed by {interaction.user.mention}",
                        file=channel_file, allowed_mentions=discord.AllowedMentions.none())
                    channel_delivered = True
                except (discord.Forbidden, discord.HTTPException):
                    channel_delivered = False
            opener = guild.get_member(row["opener_id"])
            try:
                if opener is None:
                    opener = await self.bot.fetch_user(row["opener_id"])
                dm_file = discord.File(io.BytesIO(html.encode("utf-8")), filename=f"ticket-{channel.id}.html")
                await opener.send("Your BloomCode support ticket transcript is attached.", file=dm_file)
                dm_delivered = True
            except (discord.Forbidden, discord.NotFound, discord.HTTPException):
                dm_delivered = False
            if (channel_configured and not channel_delivered) or (not channel_configured and not dm_delivered):
                return await interaction.followup.send("Transcript delivery failed. The ticket has been left open. Check the transcript channel permissions or allow ticket-opener DMs, then try again.", ephemeral=True)
            delivered = channel_delivered or dm_delivered
            await channel.delete(reason=f"Ticket closed by {interaction.user}")
            self.bot.db.close_ticket(channel.id)
            await send_log(guild, self.bot.db, "Ticket closed", f"#{channel.name} closed by {interaction.user.mention}. Transcript delivery: complete.")
            await interaction.followup.send("Ticket closed. The transcript was delivered.", ephemeral=True)
        except discord.Forbidden:
            return await interaction.followup.send("Transcript delivery or channel deletion was denied. The ticket was not intentionally removed; check bot permissions.", ephemeral=True)
        except discord.HTTPException as exc:
            return await interaction.followup.send(f"Discord failed to complete ticket closure ({exc.status}). The channel has been retained where possible.", ephemeral=True)

