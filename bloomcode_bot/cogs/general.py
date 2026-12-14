from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from ..checks import staff_only
from ..views import InfoView, StaffPanelView, v2_view


class General(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="panel", description="Open the BloomCode staff control centre.")
    @app_commands.default_permissions(manage_guild=True)
    @staff_only()
    async def panel(self, ctx: commands.Context):
        await ctx.send(view=StaffPanelView(self.bot), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="info", description="Explore BloomCode product information.")
    async def info(self, ctx: commands.Context):
        await ctx.send(view=InfoView(), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="ping", description="Check BloomCode Bot latency.")
    async def ping(self, ctx: commands.Context):
        await ctx.send(
            view=v2_view("BloomCode Bot · Status", f"Gateway latency: **{round(self.bot.latency * 1000)} ms**"),
            ephemeral=ctx.interaction is not None,
        )

    @commands.hybrid_command(name="help", description="Show BloomCode Bot commands.")
    async def help(self, ctx: commands.Context):
        body = (
            "Every command works with `?` or `/`.\n\n"
            "**For everyone**\n"
            "`info` about the app · `feedback` report a bug or idea\n"
            "`showcase` share a project · `partner` request a partnership · `ping`"
        )
        member = ctx.author
        if isinstance(member, discord.Member) and (member.guild_permissions.moderate_members or member.guild_permissions.manage_guild):
            body += (
                "\n\n**Moderation**\n`warn` `warnings` `timeout` `kick` `ban` `unban` `purge` `lock` `unlock` `slowmode` `role`"
                "\n\n**Server management**\n`panel` `welcome` `goodbye` `autorole` `ticket-panel` `announce` `partners` `partner-review` `vcstatus`"
                "\n\n**Protection**\n`antinuke` `automod` `trust`"
            )
        await ctx.send(view=v2_view("Commands", body), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="vcstatus", description="Set a voice channel status.")
    @app_commands.default_permissions(manage_channels=True)
    @commands.has_permissions(manage_channels=True)
    @app_commands.describe(status="The status text to display")
    async def vcstatus(self, ctx: commands.Context, status: str):
        if not ctx.guild or len(status) > 500:
            return await ctx.send("Use this in a server; status must be 500 characters or fewer.")
        voice = getattr(ctx.author, "voice", None)
        channel = voice.channel if voice else None
        if not isinstance(channel, discord.VoiceChannel):
            return await ctx.send("Join a voice channel first.")
        try:
            await channel.edit(status=status)
            await ctx.send("Voice channel status updated.")
        except discord.Forbidden:
            await ctx.send("I need Manage Channels to change the voice status.")
        except discord.HTTPException:
            await ctx.send("Discord could not update the voice status.")


async def setup(bot):
    await bot.add_cog(General(bot))
