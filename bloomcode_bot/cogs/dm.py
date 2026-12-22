from __future__ import annotations

import asyncio
import re
from io import BytesIO

import discord
from discord import app_commands
from discord.ext import commands

from ..checks import send_log
from ..security import redact_sensitive


MAX_FILE_BYTES = 10 * 1024 * 1024  # Discord's default upload limit
SEND_DELAY = 1.5  # pause between DMs during a broadcast
STOP_CODES = {20026, 40003}  # Discord anti-spam responses: stop sending


class ConfirmBroadcast(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=60)
        self.author_id = author_id
        self.interaction: discord.Interaction | None = None
        self.timed_out = False

    async def on_timeout(self):
        self.timed_out = True

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author_id

    @discord.ui.button(label="Send to all", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.interaction = interaction
        await interaction.response.edit_message(content="Sending…", view=None)
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Cancelled. Nothing was sent.", view=None)
        self.stop()


class DirectMessages(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.broadcasting: set[int] = set()

    @app_commands.command(name="dm", description="Send a direct message to one member or all members.")
    @app_commands.describe(
        user="Member to message",
        all_members="Message every member in this server (requires Manage Server)",
        text="Normal text message (cannot be combined with embed options)",
        embed="Traditional embed or Components v2",
        color="Hex color, such as #5865F2",
        title="Embed heading",
        description="Embed main text",
        image="Upload an image from your device",
        thumbnail="Upload a thumbnail from your device",
    )
    @app_commands.choices(embed=[
        app_commands.Choice(name="Traditional", value="embed"),
        app_commands.Choice(name="Components v2", value="v2"),
    ])
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def dm(
        self,
        interaction: discord.Interaction,
        user: discord.Member | None = None,
        all_members: bool = False,
        text: app_commands.Range[str, 1, 2000] | None = None,
        embed: app_commands.Choice[str] | None = None,
        color: str | None = None,
        title: app_commands.Range[str, 1, 256] | None = None,
        description: app_commands.Range[str, 1, 3700] | None = None,
        image: discord.Attachment | None = None,
        thumbnail: discord.Attachment | None = None,
    ):
        async def fail(message: str):
            await interaction.response.send_message(message, ephemeral=True)

        guild = interaction.guild
        if not guild:
            return await fail("Use this command in a server.")
        if (user is None) == (not all_members):
            return await fail("Choose either `user` or `all_members: True`.")
        if user is not None and user.bot:
            return await fail("I cannot DM bots.")
        if all_members and not interaction.user.guild_permissions.manage_guild:
            return await fail("You need Manage Server to message all members.")

        title = title.strip() if title else None
        is_embed = any(value is not None for value in (embed, color, title, description, thumbnail))
        mode = (embed.value if embed else "v2") if is_embed else "text"

        if is_embed and text:
            return await fail("`text` is only for normal messages. Use `description` for embeds.")
        if not (text or title or description or image or thumbnail):
            return await fail("There is nothing to send. Add `text`, `title`, `description` or an image.")
        if mode == "v2" and thumbnail and not (title or description):
            return await fail("A Components v2 thumbnail needs a `title` or `description` beside it.")

        colour = None
        if color:
            raw = color.strip().removeprefix("#")
            if not re.fullmatch(r"[0-9A-Fa-f]{6}", raw):
                return await fail("Color must be a six-digit hex value, such as `#5865F2`.")
            colour = discord.Colour(int(raw, 16))

        attachments = [(label, item) for label, item in (("image", image), ("thumbnail", thumbnail)) if item]
        for label, item in attachments:
            if not (item.content_type or "").lower().startswith("image/"):
                return await fail(f"The {label} attachment must be an image file.")
        if sum(item.size for _, item in attachments) > MAX_FILE_BYTES:
            return await fail("The images must total 10 MB or less.")

        await interaction.response.defer(ephemeral=True, thinking=True)

        # Read uploads once; a fresh discord.File is needed for every send.
        uploads: dict[str, tuple[str, bytes]] = {}
        try:
            for label, item in attachments:
                extension = re.sub(r"[^a-z0-9]", "", item.filename.rsplit(".", 1)[-1].lower()) or "png"
                uploads[label] = (f"{label}.{extension}", await item.read())
        except discord.HTTPException:
            return await interaction.edit_original_response(content="I could not download that upload.")

        def payload() -> dict:
            return self._build_message(
                mode,
                text=redact_sensitive(text) if text else None,
                title=redact_sensitive(title) if title else None,
                description=redact_sensitive(description) if description else None,
                colour=colour,
                uploads=uploads,
            )

        if user is not None:
            try:
                await user.send(**payload())
            except discord.Forbidden:
                return await interaction.edit_original_response(
                    content=f"I could not DM {user.mention}. Their DMs may be closed.",
                )
            except discord.HTTPException:
                return await interaction.edit_original_response(content="Discord could not send that DM.")
            await interaction.edit_original_response(content=f"DM sent to {user.mention}.")
            return await send_log(
                guild, self.bot.db, "Direct message sent",
                f"Sent by {interaction.user.mention} to {user.mention}.",
            )

        await self._broadcast(interaction, payload)

    async def _broadcast(self, interaction: discord.Interaction, payload):
        guild = interaction.guild
        if guild.id in self.broadcasting:
            return await interaction.edit_original_response(content="A mass DM is already running in this server.")
        self.broadcasting.add(guild.id)
        try:
            if not guild.chunked:
                await guild.chunk()
            members = [member for member in guild.members if not member.bot]

            confirm = ConfirmBroadcast(interaction.user.id)
            await interaction.edit_original_response(
                content=(
                    f"Send this DM to **{len(members)}** members? Discord may restrict bots that "
                    "send unwanted bulk DMs."
                ),
                view=confirm,
            )
            await confirm.wait()
            if confirm.interaction is None:
                if confirm.timed_out:
                    await interaction.edit_original_response(content="Timed out. Nothing was sent.", view=None)
                return

            await send_log(
                guild, self.bot.db, "Mass DM started",
                f"Started by {interaction.user.mention} for {len(members)} members.",
            )
            sent = failed = 0
            stopped = False
            for index, member in enumerate(members, 1):
                try:
                    await member.send(**payload())
                    sent += 1
                except discord.Forbidden as error:
                    failed += 1
                    stopped = error.code in STOP_CODES
                except discord.HTTPException as error:
                    failed += 1
                    # 400 means the message itself is invalid, so every send would fail.
                    stopped = error.code in STOP_CODES or error.status in (400, 429)
                if stopped:
                    break
                if index % 20 == 0:
                    await self._update_status(confirm.interaction, f"Sending… {index}/{len(members)}")
                if index < len(members):
                    await asyncio.sleep(SEND_DELAY)

            summary = f"Sent: {sent} · Failed: {failed} · Not attempted: {len(members) - sent - failed}"
            if stopped:
                summary = f"Stopped early because Discord rejected the send.\n{summary}"
            await self._update_status(confirm.interaction, summary)
            await send_log(guild, self.bot.db, "Mass DM finished", summary)
        finally:
            self.broadcasting.discard(guild.id)

    @staticmethod
    async def _update_status(interaction: discord.Interaction, content: str):
        try:
            await interaction.edit_original_response(content=content)
        except discord.HTTPException:
            pass  # Interaction tokens expire after 15 minutes; the log still gets the result.

    @staticmethod
    def _build_message(mode, *, text, title, description, colour, uploads) -> dict:
        message: dict = {"allowed_mentions": discord.AllowedMentions.none()}
        files = [discord.File(BytesIO(data), filename=name) for name, data in uploads.values()]
        if files:
            message["files"] = files
        urls = {label: f"attachment://{name}" for label, (name, _) in uploads.items()}

        if mode == "text":
            if text:
                message["content"] = text
        elif mode == "embed":
            rich_embed = discord.Embed(title=title, description=description, colour=colour)
            if "image" in urls:
                rich_embed.set_image(url=urls["image"])
            if "thumbnail" in urls:
                rich_embed.set_thumbnail(url=urls["thumbnail"])
            message["embed"] = rich_embed
        else:
            components = []
            if "image" in urls:
                components.append(discord.ui.MediaGallery(discord.MediaGalleryItem(media=urls["image"])))
            heading = f"# {discord.utils.escape_markdown(title)}" if title else None
            content = "\n".join(part for part in (heading, description) if part)[:4000]
            if content:
                if components:
                    components.append(discord.ui.Separator())
                body = discord.ui.TextDisplay(content)
                if "thumbnail" in urls:
                    body = discord.ui.Section(body, accessory=discord.ui.Thumbnail(media=urls["thumbnail"]))
                components.append(body)
            view = discord.ui.LayoutView(timeout=None)
            view.add_item(discord.ui.Container(*components, accent_colour=colour))
            message["view"] = view
        return message


async def setup(bot):
    await bot.add_cog(DirectMessages(bot))
