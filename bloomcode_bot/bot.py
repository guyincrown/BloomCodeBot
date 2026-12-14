from __future__ import annotations

import asyncio
import logging

import discord
from discord import app_commands
from discord.ext import commands

from .config import Config, DATA_DIR
from .db import Database
from .services.ticket_service import TicketService
from .views import InfoView, StaffPanelView, TicketControlsView, TicketPanelView


INTENTS = discord.Intents.default()
INTENTS.guilds = True
INTENTS.guild_messages = True
INTENTS.members = True
INTENTS.message_content = True
INTENTS.moderation = True
INTENTS.voice_states = True


class BloomCodeBot(commands.Bot):
    def __init__(self, config: Config):
        super().__init__(
            command_prefix="?",
            intents=INTENTS,
            help_command=None,
            case_insensitive=True,
            allowed_contexts=app_commands.AppCommandContext(guild=True, dm_channel=False, private_channel=False),
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False),
        )
        self.config = config
        self.db = Database(DATA_DIR / "bloomcode.sqlite3")
        self.ticket_service = TicketService(self)
        self.ticket_locks: dict[tuple[int, int], asyncio.Lock] = {}
        self._reconciled = False
        self._extension_names = [
            "bloomcode_bot.cogs.general",
            "bloomcode_bot.cogs.moderation",
            "bloomcode_bot.cogs.community",
            "bloomcode_bot.cogs.protection",
            "bloomcode_bot.cogs.logging",
        ]

    async def setup_hook(self):
        self.tree.on_error = self.on_app_command_error
        for extension in self._extension_names:
            await self.load_extension(extension)

        # Persistent views use stable custom IDs and are registered once per process.
        self.add_view(TicketPanelView(self))
        self.add_view(TicketControlsView(self))
        for section in StaffPanelView.SECTION_ACTIONS:
            self.add_view(StaffPanelView(self, section))
        self.add_view(InfoView())

        if self.config.guild_id:
            guild = discord.Object(id=self.config.guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            logging.info(
                "Synced %s application commands to development guild %s",
                len(synced), self.config.guild_id,
            )
        else:
            synced = await self.tree.sync()
            logging.info("Synced %s global application commands", len(synced))

    async def on_ready(self):
        logging.info("Logged in as %s (%s)", self.user, self.user.id if self.user else "unknown")
        if not self._reconciled:
            self._reconciled = True
            for row in self.db.closing_tickets():
                guild = self.get_guild(row["guild_id"])
                channel = guild.get_channel(row["channel_id"]) if guild else None
                if channel is None:
                    self.db.close_ticket(row["channel_id"])
                else:
                    self.db.reopen_ticket(row["channel_id"])
        await self.change_presence(activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="developers build with BloomCode",
        ))

    async def on_app_command_error(self, interaction, error):
        logging.error(
            "Application command failed: %s", error,
            exc_info=(type(error), error, error.__traceback__),
        )
        if isinstance(error, app_commands.MissingPermissions):
            message = "You do not have permission to use that command."
        elif isinstance(error, app_commands.CommandOnCooldown):
            message = f"Try again in {error.retry_after:.1f} seconds."
        elif isinstance(error, app_commands.CheckFailure):
            message = "You are not allowed to use that command."
        else:
            message = "Something went wrong while running that command."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            pass

    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, commands.MissingPermissions):
            message = "You do not have permission to use that command."
        elif isinstance(error, commands.CheckFailure):
            message = str(error) or "You are not allowed to use that command."
        elif isinstance(error, commands.MissingRequiredArgument):
            message = f"Missing argument: `{error.param.name}`. Use `?help` for command usage."
        elif isinstance(error, commands.BadArgument):
            message = "I could not understand one of the supplied arguments. Check the command usage."
        elif isinstance(error, commands.CommandOnCooldown):
            message = f"Try again in {error.retry_after:.1f} seconds."
        else:
            logging.error(
                "Unhandled command error: %s", error,
                exc_info=(type(error), error, error.__traceback__),
            )
            message = "Something went wrong while running that command."
        try:
            await ctx.send(message, ephemeral=ctx.interaction is not None)
        except discord.HTTPException:
            pass

    async def close(self):
        await super().close()
        self.db.close()
