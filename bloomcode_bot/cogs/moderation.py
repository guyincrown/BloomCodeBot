from __future__ import annotations

import discord
from discord.ext import commands
from discord import app_commands

from ..checks import hierarchy_check, send_log
from ..security import redact_sensitive
from ..services.moderation_service import parse_duration
from ..views import v2_view


class Moderation(commands.Cog):
    def __init__(self, bot): self.bot = bot

    async def _moderator(self, ctx, permission: str) -> bool:
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.send("This command can only be used in a server."); return False
        if not getattr(ctx.author.guild_permissions, permission):
            await ctx.send(f"You need the **{permission.replace('_',' ').title()}** permission."); return False
        return True


    @commands.hybrid_command(name="role", description="Assign a role to a member.")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.describe(member="Member receiving the role", role="Role to assign")
    async def role(self, ctx, member: discord.Member, role: discord.Role):
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.manage_roles:
            return await ctx.send("You need Manage Roles to assign roles.")
        if role.is_default() or role.managed:
            return await ctx.send("That role cannot be assigned manually.")
        if ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role:
            return await ctx.send("Your highest role must be above the role you are assigning.")
        if not ctx.guild.me or role >= ctx.guild.me.top_role:
            return await ctx.send("My highest role must be above the role you are assigning.")
        issue = hierarchy_check(ctx.author, member)
        if issue: return await ctx.send(issue)
        try:
            await member.add_roles(role, reason=f"Assigned by {ctx.author}")
            await ctx.send(view=v2_view("Role assigned", f"{role.mention} was assigned to {member.mention}."), ephemeral=ctx.interaction is not None)
            await send_log(ctx.guild, self.bot.db, "Role assigned",
                f"Role: {role.mention}\nMember: {member.mention}\nModerator: {ctx.author.mention}")
        except discord.Forbidden:
            await ctx.send("I cannot assign that role. Check Manage Roles and role hierarchy.")
        except discord.HTTPException:
            await ctx.send("Discord could not assign that role.")

    @commands.hybrid_command(name="warn", description="Record a warning for a member.")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(member="Member to warn", reason="Reason for the warning")
    async def warn(self, ctx, member: discord.Member, *, reason: str = "No reason provided"):
        if not await self._moderator(ctx, "moderate_members"): return
        issue = hierarchy_check(ctx.author, member)
        if issue: return await ctx.send(issue)
        if len(reason) > 1000: return await ctx.send("Reason must be 1000 characters or fewer.")
        reason = redact_sensitive(reason)
        warn_id = self.bot.db.add_warning(ctx.guild.id, member.id, ctx.author.id, reason)
        await ctx.send(view=v2_view("Warning recorded", f"Warning **#{warn_id}** was recorded for {member.mention}."), ephemeral=ctx.interaction is not None)
        await send_log(ctx.guild, self.bot.db, "Member warned",
                       f"Member: {member.mention}\nModerator: {ctx.author.mention}\nReason: {reason}")

    @commands.hybrid_command(name="warnings", description="View a member's recent warnings.")
    @app_commands.default_permissions(moderate_members=True)
    async def warnings(self, ctx, member: discord.Member):
        if not await self._moderator(ctx, "moderate_members"): return
        rows = self.bot.db.warnings(ctx.guild.id, member.id)
        if not rows: return await ctx.send(f"{member.mention} has no recorded warnings.")
        body = "\n".join(
            f"**#{r['id']}** · {discord.utils.escape_markdown(redact_sensitive(r['reason']))[:180]} · <@{r['moderator_id']}>" for r in rows)
        await ctx.send(view=v2_view(f"Warnings · {member}", body), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="timeout", description="Temporarily timeout a member.")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.describe(member="Member to timeout", duration="Examples: 30s, 10m, 2h, 1d", reason="Reason")
    async def timeout(self, ctx, member: discord.Member, duration: str, *, reason: str = "No reason provided"):
        if not await self._moderator(ctx, "moderate_members"): return
        reason = redact_sensitive(reason)
        delta = parse_duration(duration)
        if not delta: return await ctx.send("Use a duration from `1s` to `28d`, such as `10m` or `2h`.")
        issue = hierarchy_check(ctx.author, member)
        if issue: return await ctx.send(issue)
        try:
            await member.timeout(delta, reason=f"{ctx.author}: {reason}"[:512])
            await ctx.send(view=v2_view("Member timed out", f"{member.mention} was timed out for **{duration}**."), ephemeral=ctx.interaction is not None)
            await send_log(ctx.guild, self.bot.db, "Member timed out",
                           f"Member: {member.mention}\nModerator: {ctx.author.mention}\nDuration: {duration}\nReason: {reason}")
        except discord.Forbidden: await ctx.send("I cannot timeout that member. Check my Moderate Members permission and role position.")
        except discord.HTTPException: await ctx.send("Discord could not apply the timeout.")

    @commands.hybrid_command(name="kick", description="Kick a member.")
    @app_commands.default_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason: str = "No reason provided"):
        if not await self._moderator(ctx, "kick_members"): return
        issue = hierarchy_check(ctx.author, member)
        if issue: return await ctx.send(issue)
        reason = redact_sensitive(reason)
        try:
            await member.kick(reason=f"{ctx.author}: {reason}"[:512])
            await ctx.send(view=v2_view("Member kicked", f"**{discord.utils.escape_markdown(str(member))}** was removed from the server."), ephemeral=ctx.interaction is not None)
            await send_log(ctx.guild, self.bot.db, "Member kicked", f"Member: {member} ({member.id})\nModerator: {ctx.author.mention}\nReason: {reason}")
        except discord.Forbidden: await ctx.send("I cannot kick that member. Check my Kick Members permission and role position.")
        except discord.HTTPException: await ctx.send("Discord could not kick that member.")

    @commands.hybrid_command(name="ban", description="Ban a member.")
    @app_commands.default_permissions(ban_members=True)
    async def ban(self, ctx, member: discord.Member, *, reason: str = "No reason provided"):
        if not await self._moderator(ctx, "ban_members"): return
        issue = hierarchy_check(ctx.author, member)
        if issue: return await ctx.send(issue)
        reason = redact_sensitive(reason)
        try:
            await member.ban(reason=f"{ctx.author}: {reason}"[:512], delete_message_seconds=0)
            await ctx.send(view=v2_view("Member banned", f"**{discord.utils.escape_markdown(str(member))}** was banned from the server."), ephemeral=ctx.interaction is not None)
            await send_log(ctx.guild, self.bot.db, "Member banned", f"Member: {member} ({member.id})\nModerator: {ctx.author.mention}\nReason: {reason}")
        except discord.Forbidden: await ctx.send("I cannot ban that member. Check my Ban Members permission and role position.")
        except discord.HTTPException: await ctx.send("Discord could not ban that member.")

    @commands.hybrid_command(name="unban", description="Remove a server ban using a user ID.")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(user_id="Discord user ID", reason="Reason for the unban")
    async def unban(self, ctx, user_id: str, *, reason: str = "No reason provided"):
        if not await self._moderator(ctx, "ban_members"): return
        reason = redact_sensitive(reason)
        try:
            target_id = int(user_id)
            if target_id <= 0: raise ValueError
        except ValueError:
            return await ctx.send("Enter a valid numeric Discord user ID.")
        try:
            user = await self.bot.fetch_user(target_id)
            await ctx.guild.unban(user, reason=f"{ctx.author}: {reason}"[:512])
            await ctx.send(view=v2_view("Member unbanned", f"**{discord.utils.escape_markdown(str(user))}** was unbanned."), ephemeral=ctx.interaction is not None)
            await send_log(ctx.guild, self.bot.db, "Member unbanned", f"User: {user} ({user.id})\nModerator: {ctx.author.mention}\nReason: {reason}")
        except discord.NotFound:
            await ctx.send("That user is not currently banned, or the account could not be found.")
        except discord.Forbidden:
            await ctx.send("I need Ban Members permission to unban users.")
        except discord.HTTPException:
            await ctx.send("Discord could not complete the unban.")

    @commands.hybrid_command(name="purge", description="Delete 1–100 recent messages.")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(amount="Number of messages to delete (1-100)")
    async def purge(self, ctx, amount: app_commands.Range[int, 1, 100]):
        if not await self._moderator(ctx, "manage_messages"): return
        await ctx.defer(ephemeral=True)
        if not isinstance(ctx.channel, (discord.TextChannel, discord.Thread)):
            return await ctx.send("Use this in a text channel.")
        try:
            prefix_message = 0 if ctx.interaction is not None else 1
            deleted = await ctx.channel.purge(limit=amount + prefix_message, reason=f"Requested by {ctx.author}")
            deleted_count = max(0, len(deleted) - prefix_message)
            await ctx.send(view=v2_view("Messages purged", f"Deleted **{deleted_count}** messages."), ephemeral=ctx.interaction is not None, delete_after=5)
            await send_log(ctx.guild, self.bot.db, "Messages purged",
                           f"{ctx.author.mention} deleted {deleted_count} messages in {ctx.channel.mention}.")
        except discord.Forbidden: await ctx.send("I need Manage Messages and Read Message History.")
        except discord.HTTPException: await ctx.send("Discord could not delete those messages.")

    @commands.hybrid_command(name="lock", description="Lock the current text channel.")
    @app_commands.default_permissions(manage_channels=True)
    @commands.has_permissions(manage_channels=True)
    async def lock(self, ctx):
        if not isinstance(ctx.channel, discord.TextChannel):
            return await ctx.send("Use this in a text channel.")
        overwrite = ctx.channel.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = False
        try:
            await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=overwrite, reason=f"Locked by {ctx.author}")
            await ctx.send(view=v2_view("Channel locked", f"{ctx.channel.mention} is now locked for @everyone."), ephemeral=ctx.interaction is not None)
            await send_log(ctx.guild, self.bot.db, "Channel locked", f"{ctx.channel.mention} locked by {ctx.author.mention}.")
        except discord.Forbidden: await ctx.send("I need Manage Channels.")
        except discord.HTTPException: await ctx.send("Discord could not lock this channel.")

    @commands.hybrid_command(name="unlock", description="Unlock the current text channel.")
    @app_commands.default_permissions(manage_channels=True)
    @commands.has_permissions(manage_channels=True)
    async def unlock(self, ctx):
        if not isinstance(ctx.channel, discord.TextChannel):
            return await ctx.send("Use this in a text channel.")
        overwrite = ctx.channel.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = None
        try:
            await ctx.channel.set_permissions(ctx.guild.default_role, overwrite=overwrite, reason=f"Unlocked by {ctx.author}")
            await ctx.send(view=v2_view("Channel unlocked", f"{ctx.channel.mention} is now unlocked for @everyone."), ephemeral=ctx.interaction is not None)
            await send_log(ctx.guild, self.bot.db, "Channel unlocked", f"{ctx.channel.mention} unlocked by {ctx.author.mention}.")
        except discord.Forbidden: await ctx.send("I need Manage Channels.")
        except discord.HTTPException: await ctx.send("Discord could not unlock this channel.")

    @commands.hybrid_command(name="slowmode", description="Set channel slowmode in seconds (0-21600).")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.describe(seconds="Slowmode delay in seconds")
    @commands.has_permissions(manage_channels=True)
    async def slowmode(self, ctx, seconds: app_commands.Range[int, 0, 21600]):
        if not isinstance(ctx.channel, discord.TextChannel):
            return await ctx.send("Use this in a text channel.")
        try:
            await ctx.channel.edit(slowmode_delay=seconds, reason=f"Slowmode set by {ctx.author}")
            await ctx.send(view=v2_view("Slowmode updated", f"Slowmode is now **{seconds} seconds**."), ephemeral=ctx.interaction is not None)
        except discord.Forbidden: await ctx.send("I need Manage Channels.")
        except discord.HTTPException: await ctx.send("Discord could not update slowmode.")

async def setup(bot): await bot.add_cog(Moderation(bot))
