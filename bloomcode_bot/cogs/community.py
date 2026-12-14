from __future__ import annotations
import re
import time
from urllib.parse import urlsplit
from datetime import timedelta
import discord
from discord.ext import commands
from discord import app_commands
from ..checks import send_log
from ..views import TicketPanelView, v2_view
from ..security import redact_sensitive

INVITE_RE = re.compile(r"(?:discord\.gg/|discord(?:app)?\.com/invite/)([A-Za-z0-9-]+)", re.I)
ALLOWED_INVITES = {"a5MYaZCCdk"}  # Official BloomCode community invite

class Community(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.recent_messages: dict[tuple[int,int], tuple[str,int,float]] = {}

    @commands.hybrid_command(name="welcome", description="Set the welcome channel.")
    @app_commands.default_permissions(manage_guild=True)
    @commands.has_permissions(manage_guild=True)
    async def welcome(self, ctx, channel: discord.TextChannel):
        self.bot.db.set_config(ctx.guild.id, welcome_channel_id=channel.id)
        await ctx.send(f"Welcome messages will be sent to {channel.mention}.")

    @commands.hybrid_command(name="goodbye", description="Set the goodbye channel.")
    @app_commands.default_permissions(manage_guild=True)
    @commands.has_permissions(manage_guild=True)
    async def goodbye(self, ctx, channel: discord.TextChannel):
        self.bot.db.set_config(ctx.guild.id, goodbye_channel_id=channel.id)
        await ctx.send(f"Goodbye messages will be sent to {channel.mention}.")

    @commands.hybrid_command(name="autorole", description="Set or disable the automatic member role.")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.describe(role="Role to assign to new members; omit to disable autorole")
    async def autorole(self, ctx, role: discord.Role | None = None):
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.manage_roles:
            return await ctx.send("You need Manage Roles to configure autorole.")
        if role is None:
            self.bot.db.set_config(ctx.guild.id, autorole_id=None)
            return await ctx.send("Autorole disabled.")
        if not ctx.guild.me or not ctx.guild.me.guild_permissions.manage_roles:
            return await ctx.send("I need Manage Roles before an autorole can be configured.")
        if role.is_default() or role.managed or role >= ctx.guild.me.top_role:
            return await ctx.send("I cannot assign that role. Choose a normal role below my highest role.")
        if ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role:
            return await ctx.send("Your highest role must be above the autorole you configure.")
        self.bot.db.set_config(ctx.guild.id, autorole_id=role.id)
        await ctx.send(f"Autorole set to {role.mention}.")

    @commands.hybrid_command(name="ticket-panel", description="Publish the BloomCode support ticket panel.")
    @app_commands.default_permissions(manage_guild=True)
    @commands.has_permissions(manage_guild=True)
    async def ticket_panel(self, ctx):
        cfg = self.bot.db.config(ctx.guild.id)
        category = ctx.guild.get_channel(cfg.get("ticket_category_id") or 0)
        staff_role = ctx.guild.get_role(cfg.get("ticket_staff_role_id") or 0)
        if not isinstance(category, discord.CategoryChannel) or not staff_role:
            return await ctx.send("Configure the ticket category and staff role using `?panel` first.")
        await ctx.send(view=TicketPanelView(self.bot))


    @commands.hybrid_command(name="feedback", description="Submit a BloomCode bug report or feature idea.")
    @commands.cooldown(1, 60, commands.BucketType.user)
    @app_commands.describe(kind="Choose bug or idea", details="Describe the issue or suggestion")
    @app_commands.choices(kind=[app_commands.Choice(name="Bug report", value="bug"), app_commands.Choice(name="Feature idea", value="idea")])
    async def feedback(self, ctx, kind: str, *, details: str):
        if not ctx.guild: return await ctx.send("Use this command in the BloomCode community server.")
        kind = kind.lower()
        if kind not in {"bug", "idea"}:
            return await ctx.send("Choose `bug` or `idea`.")
        if not 20 <= len(details) <= 1500:
            return await ctx.send("Details must be between 20 and 1500 characters.")
        cfg = self.bot.db.config(ctx.guild.id)
        channel = ctx.guild.get_channel(cfg.get("feedback_channel_id") or 0)
        if not isinstance(channel, discord.TextChannel):
            return await ctx.send("The feedback channel has not been configured yet. Please contact staff.")
        try:
            await channel.send(view=v2_view(f"BloomCode {('bug report' if kind == 'bug' else 'feature idea')}",
                f"{redact_sensitive(details)}\n\nSubmitted by: {ctx.author.mention} (`{ctx.author.id}`)"), allowed_mentions=discord.AllowedMentions.none())
            await ctx.send("Your feedback was submitted. Please do not include passwords, tokens, private keys or `.env` values.")
        except discord.Forbidden:
            await ctx.send("I cannot post in the configured feedback channel. Staff should check my channel permissions.")
        except discord.HTTPException:
            await ctx.send("Discord could not submit your feedback right now.")

    @commands.hybrid_command(name="partner", description="Submit a community partnership request.")
    @commands.cooldown(1, 300, commands.BucketType.user)
    @app_commands.describe(invite="A permanent Discord invite URL", description="Tell staff about your community")
    async def partner(self, ctx, invite: str, *, description: str):
        if not ctx.guild: return await ctx.send("Use this command in a server.")
        parsed_invite = urlsplit(invite.strip())
        segments = parsed_invite.path.strip("/").split("/")
        if parsed_invite.hostname == "discord.gg":
            invite_code = segments[0]
        else:
            invite_code = segments[1] if len(segments) == 2 and segments[0] == "invite" else ""
        if (
            len(invite) > 200
            or parsed_invite.scheme != "https"
            or parsed_invite.hostname not in {"discord.gg", "discord.com", "www.discord.com", "discordapp.com", "www.discordapp.com"}
            or not re.fullmatch(r"[A-Za-z0-9-]{2,64}", invite_code)
        ):
            return await ctx.send("Provide a valid HTTPS Discord invite URL.")
        invite = redact_sensitive(invite.strip())
        if not 10 <= len(description) <= 1000:
            return await ctx.send("Description must be between 10 and 1000 characters.")
        description = redact_sensitive(description)
        item_id = self.bot.db.add_partnership(ctx.guild.id, ctx.author.id, invite, description)
        cfg = self.bot.db.config(ctx.guild.id)
        log_channel = ctx.guild.get_channel(cfg.get("log_channel_id") or 0)
        if isinstance(log_channel, discord.TextChannel):
            try:
                await log_channel.send(
                    view=v2_view(f"Partnership request #{item_id}",
                                 f"Applicant: {ctx.author.mention}\nInvite: {invite}\nDescription: {description}"),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except (discord.Forbidden, discord.HTTPException):
                pass
        await ctx.send(f"Partnership request **#{item_id}** submitted for staff review.")

    @commands.hybrid_command(name="partners", description="List pending partnership requests.")
    @app_commands.default_permissions(manage_guild=True)
    @commands.has_permissions(manage_guild=True)
    async def partners(self, ctx):
        rows = self.bot.db.pending_partnerships(ctx.guild.id)
        if not rows: return await ctx.send("There are no pending partnership requests.", ephemeral=ctx.interaction is not None)
        body = "\n\n".join(f"**#{row['id']}** · <@{row['applicant_id']}>\n{row['invite_url']}\n{redact_sensitive(row['description'])[:300]}\nReview: `?partner-review {row['id']} approve/reject`" for row in rows[:10])
        view = v2_view("Pending partnerships", body)
        if ctx.interaction is not None:
            return await ctx.send(view=view, ephemeral=True)
        try:
            await ctx.author.send(view=view)
            await ctx.send("I sent the pending partnership queue to your DMs.")
        except discord.Forbidden:
            await ctx.send("I could not DM the partnership queue. Enable DMs and try again.")

    @commands.hybrid_command(name="partner-review", description="Approve or reject a partnership request.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(request_id="Request number", decision="approve or reject")
    @commands.has_permissions(manage_guild=True)
    @app_commands.choices(decision=[app_commands.Choice(name="Approve", value="approve"), app_commands.Choice(name="Reject", value="reject")])
    async def partner_review(self, ctx, request_id: int, decision: str):
        decision = decision.lower()
        if decision not in {"approve", "reject"}: return await ctx.send("Decision must be `approve` or `reject`.")
        row = self.bot.db.conn.execute("SELECT * FROM partnerships WHERE id=? AND guild_id=? AND status='pending'",
                                       (request_id, ctx.guild.id)).fetchone()
        if not row: return await ctx.send("Pending request not found.")
        if not self.bot.db.review_partnership(request_id, decision, ctx.author.id):
            return await ctx.send("That request has already been reviewed.")
        outcome = "approved" if decision == "approve" else "rejected"
        try:
            applicant = ctx.guild.get_member(row["applicant_id"]) or await self.bot.fetch_user(row["applicant_id"])
            await applicant.send(f"Your BloomCode community partnership request #{request_id} was {outcome}.")
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            pass
        await send_log(ctx.guild, self.bot.db, "Partnership reviewed",
                       f"Request: #{request_id}\nDecision: {outcome}\nReviewer: {ctx.author.mention}")
        await ctx.send(f"Partnership request **#{request_id}** {outcome}.")

    @commands.hybrid_command(name="showcase", description="Share a GitHub project with the BloomCode community.")
    @commands.cooldown(1, 180, commands.BucketType.user)
    @app_commands.describe(title="Project name", repository_url="Public GitHub repository URL", description="What does the project do?")
    async def showcase(self, ctx, title: str, repository_url: str, *, description: str):
        if not ctx.guild:
            return await ctx.send("Use this command in the BloomCode community server.")
        if not 3 <= len(title.strip()) <= 80:
            return await ctx.send("Project title must be between 3 and 80 characters.")
        if not 20 <= len(description) <= 1000:
            return await ctx.send("Project description must be between 20 and 1000 characters.")
        parsed = urlsplit(repository_url.strip())
        if parsed.scheme != "https" or parsed.hostname not in {"github.com", "www.github.com"} or not parsed.path.strip("/"):
            return await ctx.send("Provide a public HTTPS GitHub repository URL.")
        safe_url = redact_sensitive(repository_url.strip())
        cfg = self.bot.db.config(ctx.guild.id)
        channel = ctx.guild.get_channel(cfg.get("showcase_channel_id") or 0)
        if not isinstance(channel, discord.TextChannel):
            return await ctx.send("The project showcase channel has not been configured yet. Please contact staff.")
        body = (
            f"**Creator:** {ctx.author.mention}\n"
            f"**Repository:** <{safe_url}>\n\n"
            f"{redact_sensitive(description)}"
        )
        try:
            await channel.send(
                view=v2_view(f"Project showcase · {discord.utils.escape_markdown(title.strip())}", body),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            await ctx.send("Your project was submitted to the showcase channel.", ephemeral=ctx.interaction is not None)
        except discord.Forbidden:
            await ctx.send("I cannot post in the configured showcase channel. Staff should check my channel permissions.")
        except discord.HTTPException:
            await ctx.send("Discord could not publish the project showcase entry.")

    @commands.hybrid_command(name="announce", description="Publish a BloomCode community announcement in this channel.")
    @app_commands.default_permissions(manage_guild=True)
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(title="Announcement heading", message="Announcement content")
    async def announce(self, ctx, title: str, *, message: str):
        if not ctx.guild or not isinstance(ctx.channel, (discord.TextChannel, discord.Thread)):
            return await ctx.send("Use this command in a server text channel.")
        if not 3 <= len(title.strip()) <= 80 or not 10 <= len(message) <= 2500:
            return await ctx.send("Use a 3–80 character title and a 10–2500 character message.")
        content = redact_sensitive(message)
        try:
            await ctx.channel.send(
                view=v2_view(f"BloomCode announcement · {discord.utils.escape_markdown(title.strip())}", content),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            await send_log(ctx.guild, self.bot.db, "Community announcement",
                           f"Published by {ctx.author.mention} in {ctx.channel.mention}.")
            await ctx.send("Announcement published.", ephemeral=ctx.interaction is not None)
        except discord.Forbidden:
            await ctx.send("I cannot publish in this channel. Check Send Messages permissions.")
        except discord.HTTPException:
            await ctx.send("Discord could not publish the announcement.")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        cfg = self.bot.db.config(member.guild.id)
        role = member.guild.get_role(cfg.get("autorole_id") or 0)
        if role and member.guild.me and role < member.guild.me.top_role:
            try: await member.add_roles(role, reason="BloomCode autorole")
            except discord.HTTPException: pass
        channel = member.guild.get_channel(cfg.get("welcome_channel_id") or 0)
        if isinstance(channel, discord.TextChannel):
            try: await channel.send(view=v2_view("Welcome to BloomCode",
                f"Welcome {member.mention}! This is the community for the BloomCode Android IDE.\n\nGet help with the editor, Termux, GitHub and Discord Rich Presence. Please keep tokens and private credentials out of public channels.\n\nMember count: {member.guild.member_count}"))
            except discord.HTTPException: pass
        await send_log(member.guild, self.bot.db, "Member joined",
                       f"{member.mention} joined the BloomCode community.")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        cfg = self.bot.db.config(member.guild.id)
        channel = member.guild.get_channel(cfg.get("goodbye_channel_id") or 0)
        if isinstance(channel, discord.TextChannel):
            try: await channel.send(view=v2_view("Member left", f"**{discord.utils.escape_markdown(str(member))}** has left the BloomCode community."))
            except discord.HTTPException: pass
        await send_log(member.guild, self.bot.db, "Member left",
                       f"{discord.utils.escape_markdown(str(member))} (`{member.id}`) left the server.")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or not isinstance(message.author, discord.Member): return
        # Only a real ?partner command may carry an invite; a bare "?" must not skip automod.
        ctx = await self.bot.get_context(message)
        is_partner = ctx.valid and ctx.command is not None and ctx.command.name == "partner"
        cfg = self.bot.db.config(message.guild.id)
        if not cfg["automod_enabled"]: return
        if message.author.guild_permissions.manage_messages or message.author.guild_permissions.administrator: return
        content = message.content
        key = (message.guild.id, message.author.id)
        previous, count, last_seen = self.recent_messages.get(key, ("", 0, 0.0))
        now = time.monotonic()
        count = count + 1 if content and content == previous and now - last_seen <= 8 else 1
        self.recent_messages[key] = (content, count, now)
        if len(self.recent_messages) > 2000:
            self.recent_messages = {k: v for k, v in self.recent_messages.items() if now - v[2] <= 8}
        reason = None
        if count >= 5: reason = "repeated message spam"
        elif len(message.mentions) >= 8 or message.mention_everyone: reason = "mass mentions"
        else:
            allowed = {code.lower() for code in ALLOWED_INVITES}
            unknown = any(code.lower() not in allowed for code in INVITE_RE.findall(content))
            if unknown and not is_partner and not message.author.guild_permissions.manage_guild:
                reason = "unapproved Discord invite"
        if reason:
            deleted = False
            timed_out = False
            try:
                await message.delete()
                deleted = True
            except discord.HTTPException:
                pass
            try:
                await message.author.timeout(timedelta(minutes=2), reason=f"BloomCode automod: {reason}")
                timed_out = True
            except discord.HTTPException:
                pass
            if deleted or timed_out:
                try:
                    await message.channel.send(f"{message.author.mention}, your message was flagged for {reason}.", delete_after=6)
                except discord.HTTPException:
                    pass
                await send_log(message.guild, self.bot.db, "Automod action",
                               f"Member: {message.author.mention}\nChannel: {message.channel.mention}\nRule: {reason}\nMessage deleted: {deleted} · timeout applied: {timed_out}")

async def setup(bot): await bot.add_cog(Community(bot))
