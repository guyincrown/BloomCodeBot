from __future__ import annotations
import discord
from discord.ext import commands
from discord import app_commands
from ..checks import staff_only
from ..views import StaffPanelView

class General(commands.Cog):
    def __init__(self, bot): self.bot = bot

    @commands.hybrid_command(name="panel", description="Open the BloomCode staff control panel.")
    @staff_only()
    async def panel(self, ctx: commands.Context):
        embed = discord.Embed(
            title="BloomCode Bot · Staff panel",
            description="Manage the BloomCode developer community from one place. Choose a section or use the setup controls below.\n\n**Community areas**\nEditor help · Languages · Termux · GitHub · Rich Presence · Projects · Bug reports",
        )
        embed.set_footer(text="Staff-only controls · ?panel or /panel")
        await ctx.send(embed=embed, view=StaffPanelView(self.bot))

    @commands.hybrid_command(name="ping", description="Check BloomCode Bot latency.")
    async def ping(self, ctx):
        await ctx.send(f"Pong · {round(self.bot.latency * 1000)} ms")

    @commands.hybrid_command(name="help", description="Show BloomCode Bot commands.")
    async def help(self, ctx):
        embed = discord.Embed(title="BloomCode Bot · Help", description="Official community utilities for BloomCode.")
        embed.add_field(name="General", value="`?help` `?ping` `?panel`", inline=False)
        embed.add_field(name="Moderation", value="`?warn` `?warnings` `?timeout` `?kick` `?ban` `?purge` `?role` `?lock` `?unlock` `?slowmode`", inline=False)
        embed.add_field(name="Community", value="`?welcome` `?goodbye` `?autorole` `?ticket-panel` `?feedback bug/idea ...` `?partner`", inline=False)
        embed.add_field(name="Protection", value="`?antinuke` `?automod`", inline=False)
        embed.add_field(name="Voice", value="`?vcstatus`", inline=False)
        embed.add_field(name="BloomCode", value="[Website](https://guyincrown.github.io/BloomCode/) · [Community Discord](https://discord.gg/a5MYaZCCdk)", inline=False)
        embed.set_footer(text="Slash command equivalents are available for supported commands.")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="vcstatus", description="Set a voice channel status.")
    @commands.has_permissions(manage_channels=True)
    @app_commands.describe(status="The status text to display")
    async def vcstatus(self, ctx, status: str):
        if not ctx.guild or not isinstance(ctx.channel, discord.abc.GuildChannel):
            return await ctx.send("Use this command in a server.")
        if len(status) > 500:
            return await ctx.send("Status must be 500 characters or fewer.")
        voice = getattr(ctx.author, "voice", None)
        channel = voice.channel if voice else None
        if not isinstance(channel, (discord.VoiceChannel, discord.StageChannel)):
            return await ctx.send("Join a voice or stage channel first.")
        try:
            await channel.edit(status=status)
            await ctx.send(f"Voice status updated for {channel.mention}.")
        except discord.Forbidden:
            await ctx.send("I need Manage Channels to change voice channel status.")
        except discord.HTTPException:
            await ctx.send("Discord could not update the voice status.")

async def setup(bot): await bot.add_cog(General(bot))
