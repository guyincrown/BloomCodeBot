from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from ..checks import send_log
from ..views import v2_view


AUDIT_ACTIONS = {
    "channel_create": discord.AuditLogAction.channel_create,
    "channel_delete": discord.AuditLogAction.channel_delete,
    "channel_update": discord.AuditLogAction.channel_update,
    "role_create": discord.AuditLogAction.role_create,
    "role_delete": discord.AuditLogAction.role_delete,
    "role_update": discord.AuditLogAction.role_update,
    "kick": discord.AuditLogAction.kick,
    "ban": discord.AuditLogAction.ban,
    "bot_add": discord.AuditLogAction.bot_add,
    "member_role_update": discord.AuditLogAction.member_role_update,
}


class Protection(commands.Cog):
    """Reactive audit-log monitoring with best-effort recovery for supported objects."""

    def __init__(self, bot):
        self.bot = bot
        self.seen_audit_ids: set[int] = set()
        self.snapshotted_guilds: set[int] = set()

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            if guild.id in self.snapshotted_guilds:
                continue
            self.snapshotted_guilds.add(guild.id)
            for role in guild.roles:
                self._remember_role(role)
            for channel in guild.channels:
                self._remember_channel(channel)

    def _remember_role(self, role: discord.Role):
        if role.is_default() or role.managed:
            return
        self.bot.db.set_snapshot(role.guild.id, "role", role.id, {
            "name": role.name,
            "colour": role.colour.value,
            "hoist": role.hoist,
            "permissions": str(role.permissions.value),
            "mentionable": role.mentionable,
            "position": role.position,
            "members": [member.id for member in role.members],
        })

    def _record_role_member(self, role: discord.Role, member_id: int, present: bool):
        if role.is_default() or role.managed:
            return
        data = self.bot.db.snapshot(role.guild.id, "role", role.id)
        if not data:
            self._remember_role(role)
            data = self.bot.db.snapshot(role.guild.id, "role", role.id) or {}
        members = set(int(value) for value in data.get("members", []))
        if present:
            members.add(member_id)
        else:
            members.discard(member_id)
        data["members"] = sorted(members)
        self.bot.db.set_snapshot(role.guild.id, "role", role.id, data)

    def _remember_channel(self, channel):
        if isinstance(channel, discord.Thread):
            return
        if isinstance(channel, discord.TextChannel):
            kind = "text"
        elif isinstance(channel, discord.VoiceChannel):
            kind = "voice"
        elif isinstance(channel, discord.CategoryChannel):
            kind = "category"
        else:
            # Forum, stage, media and other types are not recreated by this recovery module.
            return
        overwrites = []
        for target, overwrite in channel.overwrites.items():
            target_type = "role" if isinstance(target, discord.Role) else "member"
            allow, deny = overwrite.pair()
            overwrites.append({
                "id": target.id,
                "type": target_type,
                "allow": str(allow.value),
                "deny": str(deny.value),
            })
        data: dict[str, Any] = {
            "kind": kind,
            "name": channel.name,
            "position": channel.position,
            "category_id": channel.category_id,
            "overwrites": overwrites,
        }
        if isinstance(channel, discord.TextChannel):
            data.update({
                "topic": channel.topic,
                "nsfw": channel.nsfw,
                "slowmode_delay": channel.slowmode_delay,
            })
        elif isinstance(channel, discord.VoiceChannel):
            data.update({
                "bitrate": channel.bitrate,
                "user_limit": channel.user_limit,
            })
        self.bot.db.set_snapshot(channel.guild.id, "channel", channel.id, data)

    def _permission_overwrites(self, guild: discord.Guild, data: list[dict[str, Any]]):
        result = {}
        for item in data:
            target = (
                guild.get_role(int(item["id"]))
                if item.get("type") == "role"
                else guild.get_member(int(item["id"]))
            )
            if target is None:
                continue
            allow = discord.Permissions(int(item.get("allow", 0)))
            deny = discord.Permissions(int(item.get("deny", 0)))
            result[target] = discord.PermissionOverwrite.from_pair(allow, deny)
        return result

    async def _restore_role(self, guild: discord.Guild, role_id: int, data: dict[str, Any], executor_id: int) -> str:
        if not data:
            return "Role recovery unavailable: no saved snapshot exists."
        me = guild.me
        if not me or not me.guild_permissions.manage_roles:
            return "Role recovery failed: the bot needs Manage Roles."
        try:
            role = await guild.create_role(
                name=str(data["name"])[:100],
                colour=discord.Colour(int(data.get("colour", 0))),
                hoist=bool(data.get("hoist", False)),
                permissions=discord.Permissions(int(data.get("permissions", 0))),
                mentionable=bool(data.get("mentionable", False)),
                reason=f"BloomCode protection recovery after action by {executor_id}",
            )
            target_position = max(1, min(int(data.get("position", 1)), max(1, me.top_role.position - 1)))
            try:
                await role.edit(position=target_position, reason="BloomCode protection: restore role position")
            except discord.HTTPException:
                pass
            restored = 0
            failed = 0
            for member_id in list(dict.fromkeys(data.get("members", []))):
                member = guild.get_member(int(member_id))
                if member is None:
                    try:
                        member = await guild.fetch_member(int(member_id))
                    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                        failed += 1
                        continue
                try:
                    await member.add_roles(role, reason="BloomCode protection: restore deleted role assignment")
                    restored += 1
                except (discord.Forbidden, discord.HTTPException):
                    failed += 1
            self._remember_role(role)
            return (
                f"Recreated role **{discord.utils.escape_markdown(role.name)}** as {role.mention}. "
                f"Restored {restored}/{restored + failed} saved member assignments. "
                "The recreated role has a new Discord ID."
            )
        except (discord.Forbidden, discord.HTTPException, ValueError) as exc:
            return f"Role recovery failed: {type(exc).__name__}."

    async def _restore_channel(self, guild: discord.Guild, channel_id: int, data: dict[str, Any], executor_id: int) -> str:
        if not data:
            return "Channel recovery unavailable: no saved snapshot exists."
        me = guild.me
        if not me or not me.guild_permissions.manage_channels:
            return "Channel recovery failed: the bot needs Manage Channels."
        try:
            parent = guild.get_channel(data.get("category_id") or 0)
            parent = parent if isinstance(parent, discord.CategoryChannel) else None
            overwrites = self._permission_overwrites(guild, data.get("overwrites", []))
            kind = data.get("kind")
            common = {
                "name": str(data.get("name", "recovered-channel"))[:100],
                "category": parent,
                "overwrites": overwrites,
                "reason": f"BloomCode protection recovery after action by {executor_id}",
            }
            if kind == "text":
                channel = await guild.create_text_channel(
                    **common,
                    topic=data.get("topic"),
                    nsfw=bool(data.get("nsfw", False)),
                    slowmode_delay=int(data.get("slowmode_delay", 0)),
                )
            elif kind == "voice":
                channel = await guild.create_voice_channel(
                    **common,
                    bitrate=min(int(data.get("bitrate", 64000)), guild.bitrate_limit),
                    user_limit=int(data.get("user_limit", 0)),
                )
            elif kind == "category":
                channel = await guild.create_category(
                    name=common["name"],
                    overwrites=overwrites,
                    reason=common["reason"],
                )
            else:
                return "Channel recovery unsupported for this Discord channel type."
            try:
                await channel.edit(position=int(data.get("position", 0)))
            except discord.HTTPException:
                pass
            self._remember_channel(channel)
            return (
                f"Recreated **{discord.utils.escape_markdown(channel.name)}** as {channel.mention}. "
                "Discord assigned a new channel ID; deleted message history cannot be restored."
            )
        except (discord.Forbidden, discord.HTTPException, ValueError) as exc:
            return f"Channel recovery failed: {type(exc).__name__}."

    async def _recover(self, guild: discord.Guild, action: str, target_id: int, executor_id: int) -> str:
        reason = f"BloomCode protection: unauthorized {action} by {executor_id}"
        if action == "channel_create":
            channel = guild.get_channel(target_id)
            if channel is None:
                return "Unauthorized channel was already absent."
            if not guild.me or not guild.me.guild_permissions.manage_channels:
                return "Could not remove unauthorized channel: Manage Channels is missing."
            try:
                await channel.delete(reason=reason)
                return f"Removed unauthorized channel **#{channel.name}**."
            except (discord.Forbidden, discord.HTTPException):
                return "Could not remove unauthorized channel; check Manage Channels and hierarchy."
        if action == "channel_delete":
            return await self._restore_channel(
                guild, target_id, self.bot.db.snapshot(guild.id, "channel", target_id), executor_id,
            )
        if action == "channel_update":
            data = self.bot.db.snapshot(guild.id, "channel_previous", target_id)
            channel = guild.get_channel(target_id)
            if not data or channel is None:
                return "Channel update rollback unavailable: previous state or channel is missing."
            try:
                kwargs = {
                    "name": data["name"],
                    "overwrites": self._permission_overwrites(guild, data.get("overwrites", [])),
                    "reason": reason,
                }
                if isinstance(channel, discord.TextChannel):
                    kwargs.update(topic=data.get("topic"), nsfw=data.get("nsfw", False), slowmode_delay=data.get("slowmode_delay", 0))
                if isinstance(channel, discord.VoiceChannel):
                    kwargs.update(bitrate=data.get("bitrate", channel.bitrate), user_limit=data.get("user_limit", channel.user_limit))
                parent = guild.get_channel(data.get("category_id") or 0)
                kwargs["category"] = parent if isinstance(parent, discord.CategoryChannel) else None
                await channel.edit(**kwargs)
                self._remember_channel(channel)
                return f"Restored supported settings and permission overwrites for **#{channel.name}**."
            except (discord.Forbidden, discord.HTTPException):
                return "Channel update rollback failed; check Manage Channels and category permissions."
        if action == "role_create":
            role = guild.get_role(target_id)
            if role is None:
                return "Unauthorized role was already absent."
            if role.managed or role.is_default():
                return "Discord-managed roles cannot be removed by recovery."
            if not guild.me or not guild.me.guild_permissions.manage_roles or role >= guild.me.top_role:
                return "Could not remove unauthorized role: check Manage Roles and role hierarchy."
            try:
                await role.delete(reason=reason)
                return f"Removed unauthorized role **{discord.utils.escape_markdown(role.name)}**."
            except (discord.Forbidden, discord.HTTPException):
                return "Could not remove unauthorized role."
        if action == "role_delete":
            return await self._restore_role(
                guild, target_id, self.bot.db.snapshot(guild.id, "role", target_id), executor_id,
            )
        if action == "role_update":
            data = self.bot.db.snapshot(guild.id, "role_previous", target_id)
            role = guild.get_role(target_id)
            if not data or role is None:
                return "Role update rollback unavailable: previous state or role is missing."
            if role.managed or not guild.me or role >= guild.me.top_role:
                return "Role update rollback blocked by role hierarchy."
            try:
                await role.edit(
                    name=data["name"],
                    colour=discord.Colour(int(data.get("colour", 0))),
                    hoist=bool(data.get("hoist", False)),
                    permissions=discord.Permissions(int(data.get("permissions", 0))),
                    mentionable=bool(data.get("mentionable", False)),
                    reason=reason,
                )
                target_position = max(1, min(int(data.get("position", 1)), max(1, guild.me.top_role.position - 1)))
                try:
                    await role.edit(position=target_position, reason=reason)
                except discord.HTTPException:
                    pass
                self._remember_role(role)
                return f"Restored supported settings for role **{discord.utils.escape_markdown(role.name)}**."
            except (discord.Forbidden, discord.HTTPException):
                return "Role update rollback failed; check Manage Roles and hierarchy."
        if action == "ban":
            try:
                user = await self.bot.fetch_user(target_id)
                await guild.unban(user, reason=reason)
                return f"Unbanned affected member <@{target_id}>."
            except discord.NotFound:
                return "Affected user was not banned or could not be found."
            except (discord.Forbidden, discord.HTTPException):
                return "Could not reverse the ban; check Ban Members."
        if action == "bot_add":
            added_bot = guild.get_member(target_id)
            if not added_bot or not added_bot.bot:
                return "Added bot is no longer in the server."
            if not guild.me or not guild.me.guild_permissions.ban_members or added_bot.top_role >= guild.me.top_role:
                return "Could not remove the added bot; check Ban Members and role hierarchy."
            try:
                await added_bot.ban(reason=reason, delete_message_seconds=0)
                return f"Removed the newly added bot `{added_bot}`."
            except (discord.Forbidden, discord.HTTPException):
                return "Could not remove the added bot."
        if action == "member_role_update":
            if not guild.me:
                return "Member role rollback failed: bot member is unavailable."
            data = self.bot.db.snapshot(guild.id, "member_roles", target_id)
            member = guild.get_member(target_id)
            if member is None:
                try:
                    member = await guild.fetch_member(target_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    return "Member role rollback unavailable: member is no longer in the server."
            if not data:
                return "Member role rollback unavailable: no previous role snapshot exists."
            old_ids = set(data.get("role_ids", []))
            current = {role.id for role in member.roles if not role.is_default()}
            to_remove = [role for role in member.roles if role.id not in old_ids and not role.managed and role < guild.me.top_role]
            to_add = [guild.get_role(role_id) for role_id in old_ids - current]
            to_add = [role for role in to_add if role and not role.managed and role < guild.me.top_role]
            try:
                if to_remove:
                    await member.remove_roles(*to_remove, reason=reason)
                if to_add:
                    await member.add_roles(*to_add, reason=reason)
                return f"Restored previous manageable role assignments for <@{target_id}>."
            except (discord.Forbidden, discord.HTTPException):
                return "Member role rollback was partial or failed; check Manage Roles and role hierarchy."
        return "No automatic recovery is implemented for this action."

    async def inspect_audit(
        self, guild: discord.Guild, action: discord.AuditLogAction, target_id: int | None = None,
        action_key: str | None = None,
    ):
        cfg = self.bot.db.config(guild.id)
        if not cfg["anti_nuke_enabled"]:
            return False
        me = guild.me
        if not me or not me.guild_permissions.view_audit_log:
            return False
        try:
            # Audit-log entries can lag gateway events briefly.
            await asyncio.sleep(0.8)
            async for entry in guild.audit_logs(limit=10, action=action):
                age = (discord.utils.utcnow() - entry.created_at).total_seconds()
                if age < -1 or age > 12:
                    continue
                entry_target_id = getattr(entry.target, "id", None)
                if target_id is not None and entry_target_id != target_id:
                    continue
                if entry.id in self.seen_audit_ids:
                    return True
                executor_id = entry.user_id
                if not executor_id or executor_id == guild.owner_id or executor_id == self.bot.user.id:
                    return True
                if self.bot.db.is_trusted(guild.id, executor_id):
                    return True
                executor = guild.get_member(executor_id)
                if executor is None:
                    try:
                        executor = await guild.fetch_member(executor_id)
                    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                        return False
                if executor.bot and executor.id == self.bot.user.id:
                    return True

                self.seen_audit_ids.add(entry.id)
                if len(self.seen_audit_ids) > 5000:
                    self.seen_audit_ids.clear()
                key = action_key or next((k for k, v in AUDIT_ACTIONS.items() if v == action), "unknown")
                count = self.bot.db.record_anti_event(
                    guild.id, executor_id, key, int(cfg["anti_nuke_window"]),
                    audit_id=entry.id, target_id=entry_target_id,
                )
                await send_log(
                    guild, self.bot.db, "Anti-nuke event",
                    f"Action: {key}\nExecutor: {executor.mention}\nProgress: {count}/{cfg['anti_nuke_threshold']} "
                    f"within {cfg['anti_nuke_window']} seconds.",
                )
                if count < int(cfg["anti_nuke_threshold"]):
                    return True

                recent_events = self.bot.db.recent_anti_events(
                    guild.id, executor_id, key, int(cfg["anti_nuke_window"]),
                )
                self.bot.db.clear_anti_events(guild.id, executor_id)
                punishment = await self._punish(guild, executor, cfg["anti_nuke_action"], key)
                recovered = []
                seen_targets = set()
                for event in recent_events:
                    event_target = event["target_id"]
                    if event_target is None or event_target in seen_targets:
                        continue
                    seen_targets.add(event_target)
                    recovered.append(await self._recover(guild, key, int(event_target), executor_id))
                recovery = "\n".join(recovered) if recovered else "No affected target could be recovered automatically."
                await send_log(
                    guild, self.bot.db, "Anti-nuke response",
                    f"Executor: {executor.mention}\nAction: {key}\nResponse: {punishment}\nRecovery:\n{recovery}",
                )
                return True
            return False
        except (discord.Forbidden, discord.HTTPException):
            logging.exception("Could not inspect audit log for guild %s", guild.id)
            return False

    async def _punish(self, guild: discord.Guild, executor: discord.Member, mode: str, key: str) -> str:
        if executor.id == guild.owner_id:
            return "No action: server owner."
        me = guild.me
        if not me:
            return "No action: bot member unavailable."
        reason = f"BloomCode protection threshold exceeded ({key})"
        try:
            if mode == "timeout":
                if not me.guild_permissions.moderate_members:
                    return "Timeout not applied: Moderate Members permission missing."
                await executor.timeout(timedelta(hours=1), reason=reason)
                return "Executor timed out for one hour."
            if mode == "strip":
                if not me.guild_permissions.manage_roles:
                    return "Role removal not applied: Manage Roles permission missing."
                removable = [role for role in executor.roles if not role.is_default() and not role.managed and role < me.top_role]
                if not removable:
                    return "No manageable roles could be removed."
                await executor.remove_roles(*removable, reason=reason)
                return f"Removed {len(removable)} manageable role(s) from executor."
            return "Detection only; no punishment configured."
        except (discord.Forbidden, discord.HTTPException):
            return "Punishment could not be applied; check permissions and hierarchy."

    @commands.hybrid_command(name="antinuke", description="Configure audit-log based server protection.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        enabled="Enable or disable monitoring",
        threshold="Actions by one executor before response (2-10)",
        window="Detection window in seconds (5-60)",
        action="Response after threshold",
    )
    @app_commands.choices(action=[app_commands.Choice(name=n, value=v) for n, v in (("Timeout", "timeout"), ("Remove roles", "strip"), ("Log only", "none"))])
    async def antinuke(
        self, ctx: commands.Context, enabled: bool | None = None,
        threshold: app_commands.Range[int, 2, 10] | None = None,
        window: app_commands.Range[int, 5, 60] | None = None,
        action: str | None = None,
    ):
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not (
            ctx.author.guild_permissions.manage_guild or ctx.author.guild_permissions.administrator
        ):
            return await ctx.send("Manage Server is required to configure anti-nuke.")
        if action is not None:
            action = action.lower()
            if action not in {"timeout", "strip", "none"}:
                return await ctx.send("Action must be `timeout`, `strip` or `none`.")
        changes = {}
        if enabled is not None:
            changes["anti_nuke_enabled"] = int(enabled)
        if threshold is not None:
            changes["anti_nuke_threshold"] = threshold
        if window is not None:
            changes["anti_nuke_window"] = window
        if action is not None:
            changes["anti_nuke_action"] = action
        if changes:
            self.bot.db.set_config(ctx.guild.id, **changes)
        cfg = self.bot.db.config(ctx.guild.id)
        await ctx.send(view=v2_view(
            "BloomCode server protection",
            f"Monitoring: **{'ON' if cfg['anti_nuke_enabled'] else 'OFF'}**\n"
            f"Threshold: **{cfg['anti_nuke_threshold']} actions**\n"
            f"Window: **{cfg['anti_nuke_window']} seconds**\n"
            f"Response: **{cfg['anti_nuke_action']}**\n\n"
            "Example: `?antinuke true 3 12 timeout`. Monitoring requires View Audit Log. "
            "Recovery is best-effort and cannot restore deleted message history or original Discord IDs.",
        ), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="trust", description="Manage trusted anti-nuke executors.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(action="add, remove or list", member="Member to trust or untrust")
    @app_commands.choices(action=[app_commands.Choice(name=n.title(), value=n) for n in ("add", "remove", "list")])
    async def trust(self, ctx: commands.Context, action: str, member: discord.Member | None = None):
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not (
            ctx.author.guild_permissions.manage_guild or ctx.author.guild_permissions.administrator
        ):
            return await ctx.send("Manage Server is required.")
        action = action.lower()
        if action == "list":
            rows = self.bot.db.trusted_users(ctx.guild.id)
            body = "\n".join(f"<@{row['user_id']}> · added by <@{row['added_by']}>" for row in rows) or "No trusted executors configured."
            view = v2_view("Trusted executors", body)
            if ctx.interaction is not None:
                return await ctx.send(view=view, ephemeral=True)
            try:
                await ctx.author.send(view=view)
                return await ctx.send("I sent the trusted executor list to your DMs.")
            except discord.Forbidden:
                return await ctx.send("I could not DM the trusted executor list. Enable DMs and try again.")
        if action not in {"add", "remove"} or member is None:
            return await ctx.send("Use `?trust add @member`, `?trust remove @member` or `?trust list`.")
        if member.id == ctx.guild.owner_id or member.bot and member.id == self.bot.user.id:
            return await ctx.send("That member does not need a trust entry.")
        if action == "add":
            self.bot.db.set_trusted(ctx.guild.id, member.id, ctx.author.id)
            await ctx.send(f"{member.mention} is now trusted by anti-nuke monitoring.")
        else:
            removed = self.bot.db.remove_trusted(ctx.guild.id, member.id)
            await ctx.send("Trust entry removed." if removed else "That member was not in the trusted list.")

    @commands.hybrid_command(name="automod", description="Enable or disable basic automatic moderation.")
    @app_commands.default_permissions(manage_guild=True)
    async def automod(self, ctx, enabled: bool):
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not (
            ctx.author.guild_permissions.manage_guild or ctx.author.guild_permissions.administrator
        ):
            return await ctx.send("Manage Server is required to configure automod.")
        self.bot.db.set_config(ctx.guild.id, automod_enabled=int(enabled))
        await ctx.send(f"Basic automod {'enabled' if enabled else 'disabled'}.")

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        for role in guild.roles:
            self._remember_role(role)
        for channel in guild.channels:
            self._remember_channel(channel)

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        self._remember_channel(channel)
        await self.inspect_audit(channel.guild, discord.AuditLogAction.channel_create, channel.id, "channel_create")

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        await self.inspect_audit(channel.guild, discord.AuditLogAction.channel_delete, channel.id, "channel_delete")

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before, after):
        self.bot.db.set_snapshot(before.guild.id, "channel_previous", before.id, self._channel_data(before))
        self._remember_channel(after)
        for action in (
            discord.AuditLogAction.channel_update, discord.AuditLogAction.overwrite_update,
            discord.AuditLogAction.overwrite_create, discord.AuditLogAction.overwrite_delete,
        ):
            if await self.inspect_audit(after.guild, action, after.id, "channel_update"):
                break

    def _channel_data(self, channel):
        # Reuse the same serializer without writing over the current snapshot.
        if isinstance(channel, discord.TextChannel):
            kind = "text"
        elif isinstance(channel, discord.VoiceChannel):
            kind = "voice"
        elif isinstance(channel, discord.CategoryChannel):
            kind = "category"
        else:
            return {}
        overwrites = []
        for target, overwrite in channel.overwrites.items():
            allow, deny = overwrite.pair()
            overwrites.append({
                "id": target.id,
                "type": "role" if isinstance(target, discord.Role) else "member",
                "allow": str(allow.value),
                "deny": str(deny.value),
            })
        data = {
            "kind": kind, "name": channel.name, "position": channel.position,
            "category_id": channel.category_id, "overwrites": overwrites,
        }
        if isinstance(channel, discord.TextChannel):
            data.update(topic=channel.topic, nsfw=channel.nsfw, slowmode_delay=channel.slowmode_delay)
        elif isinstance(channel, discord.VoiceChannel):
            data.update(bitrate=channel.bitrate, user_limit=channel.user_limit)
        return data

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        self._remember_role(role)
        await self.inspect_audit(role.guild, discord.AuditLogAction.role_create, role.id, "role_create")

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        await self.inspect_audit(role.guild, discord.AuditLogAction.role_delete, role.id, "role_delete")

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
        if not before.is_default() and not before.managed:
            self.bot.db.set_snapshot(before.guild.id, "role_previous", before.id, {
                "name": before.name, "colour": before.colour.value, "hoist": before.hoist,
                "permissions": str(before.permissions.value), "mentionable": before.mentionable,
                "position": before.position, "members": [member.id for member in before.members],
            })
        self._remember_role(after)
        await self.inspect_audit(after.guild, discord.AuditLogAction.role_update, after.id, "role_update")

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.roles == after.roles:
            return
        self.bot.db.set_snapshot(before.guild.id, "member_roles", before.id, {
            "role_ids": [role.id for role in before.roles if not role.is_default()],
        })
        for role in set(before.roles) | set(after.roles):
            if not role.is_default() and not role.managed:
                self._remember_role(role)
        await self.inspect_audit(after.guild, discord.AuditLogAction.member_role_update, after.id, "member_role_update")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        for role in member.roles:
            self._record_role_member(role, member.id, True)
        if member.bot:
            await self.inspect_audit(member.guild, discord.AuditLogAction.bot_add, member.id, "bot_add")

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        await self.inspect_audit(guild, discord.AuditLogAction.ban, user.id, "ban")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        for role in member.roles:
            self._record_role_member(role, member.id, False)
        await self.inspect_audit(member.guild, discord.AuditLogAction.kick, member.id, "kick")


async def setup(bot):
    await bot.add_cog(Protection(bot))
