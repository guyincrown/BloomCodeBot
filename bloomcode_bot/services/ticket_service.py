from __future__ import annotations

import io

import discord

from .transcript_service import build_html_transcript


class TicketService:
    def __init__(self, bot):
        self.bot = bot

    async def deliver_transcript(
        self,
        guild: discord.Guild,
        channel: discord.TextChannel,
        ticket_row,
        closed_by: discord.abc.User,
        transcript_channel_id: int | None,
    ) -> tuple[bool, str]:
        """Deliver a complete HTML transcript before the caller removes the ticket channel."""
        html = await build_html_transcript(channel, limit=None)
        payload = html.encode("utf-8")
        # Discord upload limits vary by server/account. Respect the guild limit and
        # retain a conservative fallback for environments that do not expose it.
        upload_limit = int(getattr(guild, "filesize_limit", 8 * 1024 * 1024) or 8 * 1024 * 1024)
        upload_limit = min(upload_limit, 24 * 1024 * 1024)
        if len(payload) > upload_limit:
            return False, (
                f"The transcript is {len(payload) / (1024 * 1024):.1f} MiB, "
                f"above this server's {upload_limit / (1024 * 1024):.1f} MiB upload limit."
            )

        filename = f"bloomcode-ticket-{channel.id}.html"
        if transcript_channel_id:
            destination = guild.get_channel(transcript_channel_id)
            if not isinstance(destination, discord.TextChannel):
                return False, "The configured transcript channel is missing or invalid."
            try:
                await destination.send(
                    f"BloomCode support transcript · #{channel.name} · opener <@{ticket_row['opener_id']}> · closed by {closed_by.mention}",
                    file=discord.File(io.BytesIO(payload), filename=filename),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except (discord.Forbidden, discord.HTTPException):
                return False, "The transcript could not be delivered to the configured transcript channel."

            # DM is best-effort when a staff transcript channel is configured.
            try:
                opener = guild.get_member(ticket_row["opener_id"]) or await self.bot.fetch_user(ticket_row["opener_id"])
                await opener.send(
                    "Your BloomCode support ticket transcript is attached.",
                    file=discord.File(io.BytesIO(payload), filename=filename),
                )
            except (discord.Forbidden, discord.NotFound, discord.HTTPException):
                pass
            return True, "Transcript delivered to the configured channel."

        # Without a transcript destination, the opener DM is the only durable delivery route.
        try:
            opener = guild.get_member(ticket_row["opener_id"]) or await self.bot.fetch_user(ticket_row["opener_id"])
            await opener.send(
                "Your BloomCode support ticket transcript is attached.",
                file=discord.File(io.BytesIO(payload), filename=filename),
            )
            return True, "Transcript delivered to the ticket opener."
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            return False, "The transcript DM failed and no transcript channel is configured."
