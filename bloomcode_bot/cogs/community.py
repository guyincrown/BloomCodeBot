from __future__ import annotations
import re
import time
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
    @commands.has_permissions(manage_guild=True)
    async def welcome(self, ctx, channel: discord.TextChannel):
        self.bot.db.set_config(ctx.guild.id, welcome_channel_id=channel.id)
        await ctx.send(f"Welcome messages will be sent to {channel.mention}.")

    @commands.hybrid_command(name="goodbye", description="Set the goodbye channel.")
    @commands.has_permissions(manage_guild=True)
    async def goodbye(self, ctx, channel: discord.TextChannel):
        self.bot.db.set_config(ctx.guild.id, goodbye_channel_id=channel.id)
        await ctx.send(f"Goodbye messages will be sent to {channel.mention}.")

    @commands.hybrid_command(name="autorole", description="Set or disable the automatic member role.")
    @app_commands.describe(role="Role to assign to new members; omit to disable autorole")
    async def autorole(self, ctx, role: discord.Role | None = None):
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.manage_roles:
            return await ctx.send("You need Manage Roles to configure autorole.")
        if role is None:
            self.bot.db.set_config(ctx.guild.id, autorole_id=None)
            return await ctx.send("Autorole disabled.")
        if role.is_default() or role.managed or not ctx.guild.me or role >= ctx.guild.me.top_role:
            return await ctx.send("I cannot assign that role. Choose a normal role below my highest role.")
        self.bot.db.set_config(ctx.guild.id, autorole_id=role.id)
        await ctx.send(f"Autorole set to {role.mention}.")

    @commands.hybrid_command(name="ticket-panel", description="Publish the BloomCode support ticket panel.")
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
        if len(invite) > 200 or not INVITE_RE.search(invite):
            return await ctx.send("Provide a valid Discord invite URL.")
        if not 10 <= len(description) <= 1000:
            return await ctx.send("Description must be between 10 and 1000 characters.")
        description = redact_sensitive(description)
        item_id = self.bot.db.add_partnership(ctx.guild.id, ctx.author.id, invite, description)
        cfg = self.bot.db.config(ctx.guild.id)
        log_channel = ctx.guild.get_channel(cfg.get("log_channel_id") or 0)
        if isinstance(log_channel, discord.TextChannel):
            await log_channel.send(view=v2_view(f"Partnership request #{item_id}",
                f"Applicant: {ctx.author.mention}\nInvite: {invite}\nDescription: {description}"), allowed_mentions=discord.AllowedMentions.none())
        await ctx.send(f"Partnership request **#{item_id}** submitted for staff review.")

    @commands.hybrid_command(name="partners", description="List pending partnership requests.")
    @commands.has_permissions(manage_guild=True)
    async def partners(self, ctx):
        rows = self.bot.db.pending_partnerships(ctx.guild.id)
        if not rows: return await ctx.send("There are no pending partnership requests.")
        body = "\n\n".join(f"**#{row['id']}** · <@{row['applicant_id']}>\n{row['invite_url']}\n{row['description'][:300]}\nReview: `?partner-review {row['id']} approve/reject`" for row in rows[:10])
        await ctx.send(view=v2_view("Pending partnerships", body), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="partner-review", description="Approve or reject a partnership request.")
    @app_commands.describe(request_id="Request number", decision="approve or reject")
    @commands.has_permissions(manage_guild=True)
    async def partner_review(self, ctx, request_id: int, decision: str):
        decision = decision.lower()
        if decision not in {"approve", "reject"}: return await ctx.send("Decision must be `approve` or `reject`.")
        row = self.bot.db.conn.execute("SELECT * FROM partnerships WHERE id=? AND guild_id=? AND status='pending'",
                                       (request_id, ctx.guild.id)).fetchone()
        if not row: return await ctx.send("Pending request not found.")
        self.bot.db.review_partnership(request_id, decision, ctx.author.id)
        outcome = "approved" if decision == "approve" else "rejected"
        await ctx.send(f"Partnership request **#{request_id}** {outcome}.")
        try:
            user = await self.bot.fetch_user(row["applicant_id"])
            await user.send(f"Your BloomCode community partnership request in **{ctx.guild.name}** was {outcome}.")
        except (discord.HTTPException, discord.NotFound): pass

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
        protection = self.bot.get_cog("Protection")
        if protection:
            await protection.inspect_audit(member.guild, discord.AuditLogAction.kick, member.id)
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
        if message.content.startswith("?"): return
        cfg = self.bot.db.config(message.guild.id)
        if not cfg["automod_enabled"]: return
        if message.author.guild_permissions.manage_messages or message.author.guild_permissions.administrator: return
        content = message.content
        key = (message.guild.id, message.author.id)
        previous, count, last_seen = self.recent_messages.get(key, ("", 0, 0.0))
        now = time.monotonic()
        count = count + 1 if content and content == previous and now - last_seen <= 8 else 1
        self.recent_messages[key] = (content, count, now)
        reason = None
        if count >= 5: reason = "repeated message spam"
        elif len(message.mentions) >= 8 or message.mention_everyone: reason = "mass mentions"
        else:
            invite = INVITE_RE.search(content)
            if invite and invite.group(1).lower() not in {code.lower() for code in ALLOWED_INVITES} and not message.author.guild_permissions.manage_guild:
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

    @commands.Cog.listener()
    async def on_message_delete(self, message):
        if not message.guild or message.author.bot: return
        await send_log(message.guild, self.bot.db, "Message deleted",
            f"Author: {message.author.mention if hasattr(message.author,'mention') else message.author}\nChannel: {message.channel.mention}\nMessage content is not copied to logs.")

    @commands.Cog.listener()
    async def on_message_edit(self, before, after):
        if not after.guild or before.content == after.content or after.author.bot: return
        await send_log(after.guild, self.bot.db, "Message edited",
            f"Author: {after.author.mention}\nChannel: {after.channel.mention}\nMessage content is not copied to logs.")

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
        if before.name != after.name or before.permissions != after.permissions or before.position != after.position:
            await send_log(after.guild, self.bot.db, "Role updated",
                f"Role: {after.mention} (`{after.id}`)\nName: {discord.utils.escape_markdown(before.name)} → {discord.utils.escape_markdown(after.name)}\nPosition: {before.position} → {after.position}")

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before, after):
        changes = []
        if before.name != after.name: changes.append(f"Name: {before.name} → {after.name}")
        if getattr(before, "category_id", None) != getattr(after, "category_id", None): changes.append("Category changed")
        if changes:
            await send_log(after.guild, self.bot.db, "Channel updated", f"Channel: {after.mention}\n" + "\n".join(changes))

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.roles != after.roles:
            old = {r.id for r in before.roles}; new = {r.id for r in after.roles}
            added = [r.mention for r in after.roles if r.id not in old]
            removed = [r.mention for r in before.roles if r.id not in new]
            detail = f"Member: {after.mention}"
            if added: detail += "\nAdded: " + ", ".join(added)
            if removed: detail += "\nRemoved: " + ", ".join(removed)
            await send_log(after.guild, self.bot.db, "Member roles updated", detail)

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if before.channel == after.channel: return
        if before.channel is None:
            detail = f"{member.mention} joined {after.channel.mention}."
        elif after.channel is None:
            detail = f"{member.mention} left {before.channel.mention}."
        else:
            detail = f"{member.mention} moved from {before.channel.mention} to {after.channel.mention}."
        await send_log(member.guild, self.bot.db, "Voice activity", detail)

async def setup(bot): await bot.add_cog(Community(bot))
