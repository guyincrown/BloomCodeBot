from __future__ import annotations
import discord
from discord.ext import commands
from discord import app_commands
from ..checks import staff_only
from ..views import StaffPanelView, InfoView, v2_view

class General(commands.Cog):
    def __init__(self, bot): self.bot = bot

    @commands.hybrid_command(name="panel", description="Open the BloomCode staff control centre.")
    @staff_only()
    async def panel(self, ctx: commands.Context):
        await ctx.send(view=StaffPanelView(self.bot), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="info", description="Explore BloomCode product information.")
    async def info(self, ctx: commands.Context):
        await ctx.send(view=InfoView(), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="ping", description="Check BloomCode Bot latency.")
    async def ping(self, ctx):
        await ctx.send(view=v2_view("BloomCode Bot · Status", f"Gateway latency: **{round(self.bot.latency * 1000)} ms**"), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="help", description="Show BloomCode Bot commands.")
    async def help(self, ctx):
        body = (
            "**General**\n`?info` · `/info` · `?help` · `?ping` · `?panel`\n\n"
            "**Moderation**\n`warn` · `warnings` · `timeout` · `kick` · `ban` · `unban` · `purge` · `lock` · `unlock` · `slowmode`\n\n"
            "**Community**\n`welcome` · `goodbye` · `autorole` · `ticket-panel` · `feedback` · `partner`\n\n"
            "**Protection**\n`antinuke` · `automod`\n\n"
            "Website: https://GuyInCrown.github.io/BloomCode\nRepository: https://github.com/guyincrown/BloomCode"
        )
        await ctx.send(view=v2_view("BloomCode Bot · Commands", body), ephemeral=ctx.interaction is not None)

    @commands.hybrid_command(name="vcstatus", description="Set a voice channel status.")
    @commands.has_permissions(manage_channels=True)
    @app_commands.describe(status="The status text to display")
    async def vcstatus(self, ctx, status: str):
        if not ctx.guild or len(status) > 500:
            return await ctx.send("Use this in a server; status must be 500 characters or fewer.")
        voice = getattr(ctx.author, "voice", None)
        channel = voice.channel if voice else None
        if not isinstance(channel, (discord.VoiceChannel, discord.StageChannel)):
            return await ctx.send("Join a voice or stage channel first.")
        try:
            await channel.edit(status=status)
            await ctx.send("Voice channel status updated.")
        except discord.Forbidden:
            await ctx.send("I need Manage Channels to change voice channel status.")
        except discord.HTTPException:
            await ctx.send("Discord could not update the voice status.")

async def setup(bot): await bot.add_cog(General(bot))
