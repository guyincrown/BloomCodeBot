from __future__ import annotations

import discord
from discord.ext import commands

from ..checks import send_log


class AuditLogging(commands.Cog):
    """Discord event logging. Message bodies are deliberately not copied to ordinary logs."""

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if not message.guild or getattr(message.author, "bot", False):
            return
        author = getattr(message.author, "mention", str(message.author))
        await send_log(
            message.guild, self.bot.db, "Message deleted",
            f"Author: {author}\nChannel: {message.channel.mention}\nMessage content is not copied to logs.",
        )

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if not after.guild or getattr(after.author, "bot", False) or before.content == after.content:
            return
        await send_log(
            after.guild, self.bot.db, "Message edited",
            f"Author: {after.author.mention}\nChannel: {after.channel.mention}\nMessage content is not copied to logs.",
        )

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        await send_log(channel.guild, self.bot.db, "Channel created", f"Channel: {channel.mention} (`{channel.id}`)")

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        await send_log(channel.guild, self.bot.db, "Channel deleted", f"Channel: `#{channel.name}` (`{channel.id}`)")

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before, after):
        changes = []
        if before.name != after.name:
            changes.append(f"Name: {before.name} → {after.name}")
        if getattr(before, "category_id", None) != getattr(after, "category_id", None):
            changes.append("Category changed")
        if getattr(before, "overwrites", None) != getattr(after, "overwrites", None):
            changes.append("Permission overwrites changed")
        if changes:
            await send_log(after.guild, self.bot.db, "Channel updated", f"Channel: {after.mention}\n" + "\n".join(changes))

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        await send_log(role.guild, self.bot.db, "Role created", f"Role: {role.mention} (`{role.id}`)")

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        await send_log(role.guild, self.bot.db, "Role deleted", f"Role: `{role.name}` (`{role.id}`)")

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
        changes = []
        if before.name != after.name:
            changes.append(f"Name: {before.name} → {after.name}")
        if before.permissions != after.permissions:
            changes.append("Permissions changed")
        if before.position != after.position:
            changes.append(f"Position: {before.position} → {after.position}")
        if changes:
            await send_log(after.guild, self.bot.db, "Role updated", f"Role: {after.mention}\n" + "\n".join(changes))

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.roles == after.roles:
            return
        old_ids = {role.id for role in before.roles}
        new_ids = {role.id for role in after.roles}
        added = [role.mention for role in after.roles if role.id not in old_ids]
        removed = [role.mention for role in before.roles if role.id not in new_ids]
        lines = [f"Member: {after.mention}"]
        if added:
            lines.append("Added: " + ", ".join(added))
        if removed:
            lines.append("Removed: " + ", ".join(removed))
        await send_log(after.guild, self.bot.db, "Member roles updated", "\n".join(lines))

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if before.channel == after.channel:
            return
        if before.channel is None:
            detail = f"{member.mention} joined {after.channel.mention}."
        elif after.channel is None:
            detail = f"{member.mention} left {before.channel.mention}."
        else:
            detail = f"{member.mention} moved from {before.channel.mention} to {after.channel.mention}."
        await send_log(member.guild, self.bot.db, "Voice activity", detail)


async def setup(bot):
    await bot.add_cog(AuditLogging(bot))
