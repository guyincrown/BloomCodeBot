from __future__ import annotations
import re
import discord
from discord.ui import View, Select, Button, Modal, TextInput
from .checks import is_staff, send_log
from .security import redact_sensitive

SECTIONS = {
    "overview": ("BloomCode community", "Developer-focused support and community management for the BloomCode Android IDE. Use the sections below to manage moderation, support, protection and community settings."),
    "moderation": ("Moderation", "Use moderation commands such as `?warn`, `?timeout`, `?kick`, `?ban` and `?purge`. Actions respect role hierarchy and are written to the configured log channel."),
    "community": ("Community", "Configure welcome and goodbye messages, automatic member roles, and the server's moderation log destination. BloomCode topics include editor help, languages, Termux, GitHub, Rich Presence and project showcases."),
    "tickets": ("Support tickets", "Set a private ticket category, staff role and optional transcript channel. Publish the ticket entry point after configuring the system."),
    "protection": ("Server protection", "Configure anti-nuke event thresholds and basic automod. Anti-nuke is reactive: Discord audit logs arrive after an action, so this is not a guarantee against the first destructive action."),
    "partnerships": ("Partnerships", "Review partnership submissions from the community. Approve or reject requests from the pending queue.")
}

class StaffPanelView(View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot
        self.add_item(StaffSectionSelect())
        for label, custom, style in [
            ("Set welcome channel", "bc:welcome", discord.ButtonStyle.secondary),
            ("Set goodbye channel", "bc:goodbye", discord.ButtonStyle.secondary),
            ("Set log channel", "bc:logs", discord.ButtonStyle.secondary),
            ("Set feedback channel", "bc:feedback", discord.ButtonStyle.secondary),
            ("Set autorole", "bc:autorole", discord.ButtonStyle.secondary),
            ("Ticket setup", "bc:ticket_setup", discord.ButtonStyle.secondary),
            ("Publish ticket panel", "bc:ticket_publish", discord.ButtonStyle.primary),
            ("Protection settings", "bc:protection", discord.ButtonStyle.secondary),
            ("Partnership queue", "bc:partnerships", discord.ButtonStyle.secondary),
        ]:
            self.add_item(StaffActionButton(bot, label, custom, style))

class StaffSectionSelect(Select):
    def __init__(self):
        super().__init__(placeholder="Choose a panel section", min_values=1, max_values=1,
            custom_id="bc:staff_section", options=[
                discord.SelectOption(label="Overview", value="overview", description="Panel introduction"),
                discord.SelectOption(label="Moderation", value="moderation", description="Warnings, timeouts, bans and cleanup"),
                discord.SelectOption(label="Community", value="community", description="Welcome, goodbye, autoroles and logs"),
                discord.SelectOption(label="Tickets", value="tickets", description="Private support ticket setup"),
                discord.SelectOption(label="Protection", value="protection", description="Anti-nuke and automod"),
                discord.SelectOption(label="Partnerships", value="partnerships", description="Review community submissions"),
            ])

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user):
            return await interaction.response.send_message("Staff access is required.", ephemeral=True)
        title, description = SECTIONS[self.values[0]]
        embed = discord.Embed(title=f"BloomCode Bot · {title}", description=description)
        embed.set_footer(text="Staff controls are restricted by server permissions.")
        await interaction.response.edit_message(embed=embed, view=self.view)

class SetupModal(Modal):
    def __init__(self, bot, kind: str):
        self.bot, self.kind = bot, kind
        titles = {"welcome":"Welcome channel", "goodbye":"Goodbye channel", "logs":"Log channel", "feedback":"Feedback channel", "autorole":"Autorole configuration", "ticket_setup":"Ticket configuration"}
        super().__init__(title=titles[kind])
        if kind == "ticket_setup":
            self.category = TextInput(label="Ticket category ID", placeholder="Category channel ID", max_length=22)
            self.role = TextInput(label="Support staff role ID", placeholder="Role ID", max_length=22)
            self.transcript = TextInput(label="Transcript channel ID (optional)", required=False, max_length=22)
            self.add_item(self.category); self.add_item(self.role); self.add_item(self.transcript)
        elif kind == "autorole":
            self.role = TextInput(label="Autorole ID (or 'off')", placeholder="Right-click role → Copy Role ID", max_length=22)
            self.add_item(self.role)
        else:
            self.channel = TextInput(label="Text channel ID", placeholder="Right-click channel → Copy Channel ID", max_length=22)
            self.add_item(self.channel)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user):
            return await interaction.response.send_message("Staff access is required.", ephemeral=True)
        if self.kind == "autorole" and not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message("Manage Roles is required to configure autorole.", ephemeral=True)
        if self.kind != "autorole" and not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("Manage Server is required for this setup action.", ephemeral=True)
        db = self.bot.db
        if self.kind == "autorole":
            if self.role.value.strip().lower() == "off":
                db.set_config(interaction.guild.id, autorole_id=None)
                return await interaction.response.send_message("Autorole disabled.", ephemeral=True)
            try:
                role_id = int(self.role.value)
            except ValueError:
                return await interaction.response.send_message("Enter a valid role ID or `off`.", ephemeral=True)
            role = interaction.guild.get_role(role_id)
            if not role or role.is_default() or role.managed or not interaction.guild.me or role >= interaction.guild.me.top_role:
                return await interaction.response.send_message("That role is missing or cannot be assigned by the bot's current role hierarchy.", ephemeral=True)
            db.set_config(interaction.guild.id, autorole_id=role_id)
            return await interaction.response.send_message(f"Autorole set to {role.mention}.", ephemeral=True)
        if self.kind == "ticket_setup":
            try:
                category_id, role_id = int(self.category.value), int(self.role.value)
                transcript_id = int(self.transcript.value) if self.transcript.value.strip() else None
            except ValueError:
                return await interaction.response.send_message("Enter valid numeric Discord IDs.", ephemeral=True)
            category = interaction.guild.get_channel(category_id)
            role = interaction.guild.get_role(role_id)
            transcript = interaction.guild.get_channel(transcript_id) if transcript_id else None
            if not isinstance(category, discord.CategoryChannel) or not role:
                return await interaction.response.send_message("The category or staff role could not be found in this server.", ephemeral=True)
            if transcript_id and not isinstance(transcript, discord.TextChannel):
                return await interaction.response.send_message("Transcript channel must be a text channel in this server.", ephemeral=True)
            db.set_config(interaction.guild.id, ticket_category_id=category_id,
                          ticket_staff_role_id=role_id, ticket_transcript_channel_id=transcript_id)
            return await interaction.response.send_message("Ticket settings saved.", ephemeral=True)
        try:
            channel_id = int(self.channel.value)
        except ValueError:
            return await interaction.response.send_message("Enter a valid numeric channel ID.", ephemeral=True)
        channel = interaction.guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("That text channel was not found in this server.", ephemeral=True)
        field = {"welcome":"welcome_channel_id","goodbye":"goodbye_channel_id","logs":"log_channel_id","feedback":"feedback_channel_id"}[self.kind]
        db.set_config(interaction.guild.id, **{field: channel_id})
        await interaction.response.send_message(f"{self.kind.title()} channel set to {channel.mention}.", ephemeral=True)

class StaffActionButton(Button):
    def __init__(self, bot, label, custom_id, style):
        super().__init__(label=label, custom_id=custom_id, style=style)
        self.bot = bot

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user):
            return await interaction.response.send_message("Staff access is required.", ephemeral=True)
        kind = self.custom_id.split(":")[1]
        if kind == "autorole":
            if not interaction.user.guild_permissions.manage_roles:
                return await interaction.response.send_message("Manage Roles is required to configure autorole.", ephemeral=True)
        elif not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("Manage Server is required for this setup action.", ephemeral=True)
        if kind in {"welcome","goodbye","logs","feedback","autorole","ticket_setup"}:
            return await interaction.response.send_modal(SetupModal(self.bot, kind))
        if kind == "ticket_publish":
            cfg = self.bot.db.config(interaction.guild.id)
            if not cfg.get("ticket_category_id") or not cfg.get("ticket_staff_role_id"):
                return await interaction.response.send_message("Configure the ticket category and staff role first.", ephemeral=True)
            await interaction.response.defer(ephemeral=True, thinking=True)
            await interaction.channel.send(embed=discord.Embed(
                title="BloomCode support", description="Need help with the editor, Termux, GitHub, Rich Presence or another BloomCode feature? Open a private support ticket."
            ), view=TicketPanelView(self.bot))
            return await interaction.followup.send("Ticket panel published.", ephemeral=True)
        if kind == "protection":
            cfg = self.bot.db.config(interaction.guild.id)
            embed = discord.Embed(title="BloomCode · Protection settings",
                description=f"Anti-nuke: **{'ON' if cfg['anti_nuke_enabled'] else 'OFF'}**\nAutomod: **{'ON' if cfg['automod_enabled'] else 'OFF'}**\n\nAnti-nuke monitors destructive audit-log actions. It is reactive, not a guarantee of prevention. Use `?antinuke true 3` to change its threshold.")
            return await interaction.response.send_message(embed=embed, view=ProtectionSettingsView(self.bot), ephemeral=True)
        if kind == "partnerships":
            rows = self.bot.db.pending_partnerships(interaction.guild.id)
            if not rows:
                return await interaction.response.send_message("There are no pending partnership requests.", ephemeral=True)
            embed = discord.Embed(title="Pending partnership requests")
            for row in rows[:10]:
                embed.add_field(name=f"Request #{row['id']} · applicant {row['applicant_id']}",
                    value=f"{row['invite_url']}\n{row['description'][:300]}\nReview with `?partner-review {row['id']} approve` or `reject`.", inline=False)
            return await interaction.response.send_message(embed=embed, ephemeral=True)


class ProtectionSettingsView(View):
    def __init__(self, bot):
        super().__init__(timeout=300)
        self.bot = bot
        self.add_item(ProtectionToggleButton(bot, "Toggle anti-nuke", "antinuke"))
        self.add_item(ProtectionToggleButton(bot, "Toggle automod", "automod"))

class ProtectionToggleButton(Button):
    def __init__(self, bot, label, setting):
        super().__init__(label=label, style=discord.ButtonStyle.secondary)
        self.bot, self.setting = bot, setting

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not isinstance(interaction.user, discord.Member) or not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("Manage Server is required to change protection settings.", ephemeral=True)
        cfg = self.bot.db.config(interaction.guild.id)
        field = "anti_nuke_enabled" if self.setting == "antinuke" else "automod_enabled"
        enabled = not bool(cfg[field])
        self.bot.db.set_config(interaction.guild.id, **{field: int(enabled)})
        await interaction.response.send_message(f"{self.setting.title()} {'enabled' if enabled else 'disabled'}.", ephemeral=True)


class TicketPanelView(View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot
        self.add_item(TicketOpenButton(bot))

class TicketOpenButton(Button):
    def __init__(self, bot):
        super().__init__(label="Open a support ticket", style=discord.ButtonStyle.primary,
                         custom_id="bc:ticket_open", emoji="🛠️")
        self.bot = bot

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        if not guild or not isinstance(interaction.user, discord.Member):
            return await interaction.response.send_message("Tickets can only be opened in a server.", ephemeral=True)
        cfg = self.bot.db.config(guild.id)
        category = guild.get_channel(cfg.get("ticket_category_id") or 0)
        staff_role = guild.get_role(cfg.get("ticket_staff_role_id") or 0)
        if not isinstance(category, discord.CategoryChannel) or not staff_role:
            return await interaction.response.send_message("The ticket system is not configured yet. Please contact staff.", ephemeral=True)
        existing = self.bot.db.conn.execute(
            "SELECT channel_id FROM tickets WHERE guild_id=? AND opener_id=? AND status='open'",
            (guild.id, interaction.user.id)).fetchone()
        if existing:
            channel = guild.get_channel(existing["channel_id"])
            if channel:
                return await interaction.response.send_message(f"You already have an open ticket: {channel.mention}", ephemeral=True)
        if not guild.me:
            return await interaction.response.send_message("I could not resolve the bot's server member. Please try again.", ephemeral=True)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
            staff_role: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_messages=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_channels=True),
        }
        slug = re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "-", interaction.user.name.lower())).strip("-")[:12]
        name = f"support-{slug or 'member'}"
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            channel = await guild.create_text_channel(name, category=category, overwrites=overwrites,
                topic=f"BloomCode support ticket | opener_id={interaction.user.id}")
            self.bot.db.add_ticket(channel.id, guild.id, interaction.user.id)
            await channel.send(
                content=f"{interaction.user.mention} · {staff_role.mention}",
                embed=discord.Embed(title="BloomCode support ticket",
                    description="Describe your issue and include relevant details. For security, never post passwords, bot tokens, GitHub tokens or private keys."),
                view=TicketCloseView(self.bot))
            await interaction.followup.send(f"Your private ticket is ready: {channel.mention}", ephemeral=True)
            await send_log(guild, self.bot.db, "Ticket opened", f"{channel.mention} opened by {interaction.user.mention}.")
        except discord.Forbidden:
            await interaction.followup.send("I need Manage Channels and permission to view the configured category.", ephemeral=True)
        except discord.HTTPException:
            await interaction.followup.send("Discord could not create the ticket. Please try again later.", ephemeral=True)

class TicketCloseView(View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot
        self.add_item(TicketCloseButton(bot))

class TicketCloseButton(Button):
    def __init__(self, bot):
        super().__init__(label="Close ticket", style=discord.ButtonStyle.danger, custom_id="bc:ticket_close")
        self.bot = bot

    async def callback(self, interaction: discord.Interaction):
        channel = interaction.channel
        if not interaction.guild or not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("This is not a ticket channel.", ephemeral=True)
        row = self.bot.db.ticket(channel.id)
        if not row or row["status"] != "open":
            return await interaction.response.send_message("This ticket is already closed or is not registered.", ephemeral=True)
        cfg = self.bot.db.config(interaction.guild.id)
        staff_role = interaction.guild.get_role(cfg.get("ticket_staff_role_id") or 0)
        staff = isinstance(interaction.user, discord.Member) and (
            is_staff(interaction.user) or (staff_role is not None and staff_role in interaction.user.roles))
        if interaction.user.id != row["opener_id"] and not staff:
            return await interaction.response.send_message("Only the ticket opener or server staff can close this ticket.", ephemeral=True)
        await interaction.response.send_message("Ticket closed. This channel will be removed in a few seconds.", ephemeral=True)
        transcript_channel = interaction.guild.get_channel(cfg.get("ticket_transcript_channel_id") or 0)
        if isinstance(transcript_channel, discord.TextChannel):
            try:
                lines = []
                async for msg in channel.history(limit=500, oldest_first=True):
                    safe_content = redact_sensitive(msg.clean_content)
                    lines.append(f"[{msg.created_at.isoformat()}] {msg.author} ({msg.author.id}): {safe_content}")
                import io
                data = "\n".join(lines).encode("utf-8", "replace")
                await transcript_channel.send(
                    content=f"Transcript for #{channel.name} · opened by <@{row['opener_id']}> · closed by {interaction.user.mention}",
                    file=discord.File(io.BytesIO(data), filename=f"{channel.id}-transcript.txt"))
            except discord.HTTPException:
                pass
        try:
            await channel.delete(reason=f"Ticket closed by {interaction.user}")
        except discord.HTTPException:
            return await interaction.followup.send("I could not delete this ticket channel. Check my Manage Channels permission and try again.", ephemeral=True)
        self.bot.db.close_ticket(channel.id)
        await send_log(interaction.guild, self.bot.db, "Ticket closed",
                       f"#{channel.name} closed by {interaction.user.mention}.")
