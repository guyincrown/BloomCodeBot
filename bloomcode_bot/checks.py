from __future__ import annotations

import discord
from discord.ext import commands


def is_staff(member: discord.Member) -> bool:
    permissions = member.guild_permissions
    return bool(permissions.administrator or permissions.manage_guild)


def staff_only():
    async def predicate(ctx: commands.Context):
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            raise commands.CheckFailure("The staff control centre is only available in a server.")
        if not is_staff(ctx.author):
            raise commands.CheckFailure("Manage Server is required to access the staff control centre.")
        return True
    return commands.check(predicate)


def hierarchy_check(actor: discord.Member, target: discord.Member) -> str | None:
    if target.id == actor.guild.owner_id:
        return "The server owner cannot be moderated."
    if actor.id != actor.guild.owner_id and target.top_role >= actor.top_role:
        return "Your highest role must be above the target's highest role."
    me = actor.guild.me
    if me and target.top_role >= me.top_role:
        return "My highest role must be above the target's highest role."
    if target.id == actor.id:
        return "You cannot moderate yourself."
    return None


async def send_log(guild: discord.Guild, db, title: str, description: str):
    config = db.config(guild.id)
    channel_id = config.get("log_channel_id")
    if not channel_id:
        return
    channel = guild.get_channel(int(channel_id))
    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        return
    try:
        from .views import v2_view
        from .security import redact_sensitive
        await channel.send(
            view=v2_view(title, redact_sensitive(description)),
            allowed_mentions=discord.AllowedMentions.none(),
        )
    except (discord.Forbidden, discord.HTTPException):
        return
