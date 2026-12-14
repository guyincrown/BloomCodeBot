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

        async def dm_opener() -> tuple[bool, str]:
            try:
                opener = guild.get_member(ticket_row["opener_id"]) or await self.bot.fetch_user(ticket_row["opener_id"])
                from ..views import v2_view
                await opener.send(
                    file=discord.File(io.BytesIO(payload), filename=filename),
                    view=v2_view(
                        "Your BloomCode ticket is closed",
                        "Your support conversation has been closed and its transcript is attached. "
                        "Keep the HTML file if you need to refer to the discussion later.\n"
                        f"**Server:** {discord.utils.escape_markdown(guild.name)}\n"
                        f"**Ticket:** `#{channel.name}`\n"
                        f"**Category:** {discord.utils.escape_markdown(ticket_row['category'] or 'General Support')}\n"
                        f"**Closed by:** {discord.utils.escape_markdown(str(closed_by))}",
                        footer="BloomCode Support",
                    ),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                return True, "The transcript was also sent to the ticket opener."
            except discord.Forbidden:
                return False, "Discord blocked the transcript DM. Enable server-member DMs, then try closing the ticket again."
            except discord.NotFound:
                return False, "The ticket opener's Discord account could not be found, so the transcript DM was not delivered."
            except discord.HTTPException as exc:
                return False, f"Discord failed to deliver the transcript DM (HTTP {exc.status}, code {getattr(exc, 'code', 'unknown')}). The ticket has been left open."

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

            dm_sent, dm_status = await dm_opener()
            if dm_sent:
                return True, "Transcript delivered to both the staff transcript channel and the ticket opener's DMs."
            # A staff-channel copy alone is not enough: the user explicitly expects
            # the transcript in their DM. Keep the ticket open until that succeeds.
            return False, f"The staff transcript channel has a copy, but {dm_status}"

        # Without a transcript destination, the opener DM is the only durable delivery route.
        dm_sent, _ = await dm_opener()
        if dm_sent:
            return True, "Transcript delivered to the ticket opener."
        return False, "The transcript DM failed and no transcript channel is configured. Ask the opener to enable DMs or configure a transcript channel."
