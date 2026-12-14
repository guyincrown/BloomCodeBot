from __future__ import annotations
from datetime import timedelta
import discord
from discord.ext import commands
from discord import app_commands
from ..checks import send_log

PROTECTED_ACTIONS = {
    discord.AuditLogAction.channel_create: "channel creation",
    discord.AuditLogAction.channel_delete: "channel deletion",
    discord.AuditLogAction.role_create: "role creation",
    discord.AuditLogAction.role_delete: "role deletion",
    discord.AuditLogAction.kick: "member kick",
    discord.AuditLogAction.ban: "member ban",
}

class Protection(commands.Cog):
    def __init__(self, bot): self.bot = bot

    @commands.hybrid_command(name="antinuke", description="Configure anti-nuke monitoring.")
    @app_commands.describe(enabled="Enable or disable monitoring", threshold="Actions in the detection window (2-10)")
    async def antinuke(self, ctx, enabled: bool | None = None,
                       threshold: app_commands.Range[int, 2, 10] | None = None):
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.manage_guild:
            return await ctx.send("You need Manage Server to configure anti-nuke.")
        cfg = self.bot.db.config(ctx.guild.id)
        changes = {}
        if enabled is not None: changes["anti_nuke_enabled"] = int(enabled)
        if threshold is not None: changes["anti_nuke_threshold"] = threshold
        if changes: self.bot.db.set_config(ctx.guild.id, **changes)
        cfg = self.bot.db.config(ctx.guild.id)
        await ctx.send(f"Anti-nuke monitoring: **{'ON' if cfg['anti_nuke_enabled'] else 'OFF'}** · threshold: **{cfg['anti_nuke_threshold']} actions / {cfg['anti_nuke_window']} seconds**. Use `?antinuke true 3` to configure.")

    @commands.hybrid_command(name="automod", description="Enable or disable basic automatic moderation.")
    async def automod(self, ctx, enabled: bool):
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.manage_guild:
            return await ctx.send("You need Manage Server to configure automod.")
        self.bot.db.set_config(ctx.guild.id, automod_enabled=int(enabled))
        await ctx.send(f"Automod {'enabled' if enabled else 'disabled'}.")

    async def inspect_audit(self, guild: discord.Guild, action: discord.AuditLogAction, target_id: int | None = None):
        cfg = self.bot.db.config(guild.id)
        if not cfg["anti_nuke_enabled"]: return
        if not guild.me or not guild.me.guild_permissions.view_audit_log: return
        try:
            async for entry in guild.audit_logs(limit=10, action=action):
                if (discord.utils.utcnow() - entry.created_at).total_seconds() > 8: continue
                if target_id is not None and getattr(entry.target, "id", None) != target_id:
                    continue
                executor = entry.user
                if not isinstance(executor, discord.Member): return
                if executor.bot or executor.id == guild.owner_id: return
                count = self.bot.db.record_anti_event(guild.id, executor.id,
                    PROTECTED_ACTIONS[action], int(cfg["anti_nuke_window"]))
                await send_log(guild, self.bot.db, "Anti-nuke event",
                    f"Action: {PROTECTED_ACTIONS[action]}\nExecutor: {executor.mention}\nThreshold progress: {count}/{cfg['anti_nuke_threshold']}")
                if count >= int(cfg["anti_nuke_threshold"]):
                    action_mode = cfg["anti_nuke_action"]
                    if action_mode == "timeout" and guild.me.guild_permissions.moderate_members:
                        try:
                            await executor.timeout(timedelta(hours=1),
                                reason="BloomCode anti-nuke: action threshold exceeded")
                            await send_log(guild, self.bot.db, "Anti-nuke response",
                                f"{executor.mention} was timed out for one hour after repeated destructive actions.")
                        except discord.HTTPException: pass
                    return
                return
        except (discord.Forbidden, discord.HTTPException):
            return

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        await self.inspect_audit(channel.guild, discord.AuditLogAction.channel_create, channel.id)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        await self.inspect_audit(channel.guild, discord.AuditLogAction.channel_delete, channel.id)

    @commands.Cog.listener()
    async def on_guild_role_create(self, role):
        await self.inspect_audit(role.guild, discord.AuditLogAction.role_create, role.id)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role):
        await self.inspect_audit(role.guild, discord.AuditLogAction.role_delete, role.id)

    @commands.Cog.listener()
    async def on_member_ban(self, guild, user):
        await self.inspect_audit(guild, discord.AuditLogAction.ban, user.id)

async def setup(bot): await bot.add_cog(Protection(bot))
