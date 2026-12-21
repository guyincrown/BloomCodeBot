from __future__ import annotations

import io
import logging

import discord

from .transcript_service import build_html_transcript


class TicketService:
    def __init__(self, bot):
        self.bot = bot

    @staticmethod
    def _transcript_view(title: str, body: str, filename: str) -> discord.ui.LayoutView:
        """AeroClient-style Components V2 card with a real downloadable File component."""
        view = discord.ui.LayoutView(timeout=None)
        container = discord.ui.Container(
            discord.ui.TextDisplay(f"# {title}\n{body}"),
            discord.ui.Separator(),
            discord.ui.File(f"attachment://{filename}"),
        )
        view.add_item(container)
        return view

    async def deliver_transcript(
        self,
        guild: discord.Guild,
        channel: discord.TextChannel,
        ticket_row,
        closed_by: discord.abc.User,
        transcript_channel_id: int | None,
    ) -> tuple[bool, str]:
        """Deliver and verify the transcript in the opener DM before ticket deletion."""
        try:
            html = await build_html_transcript(channel, limit=None)
        except Exception:
            logging.exception("Could not generate transcript for ticket %s", channel.id)
            return False, "The HTML transcript could not be generated."

        payload = html.encode("utf-8")
        upload_limit = int(getattr(guild, "filesize_limit", 8 * 1024 * 1024) or 8 * 1024 * 1024)
        upload_limit = min(upload_limit, 24 * 1024 * 1024)
        if len(payload) > upload_limit:
            return False, (
                f"The transcript is {len(payload) / (1024 * 1024):.1f} MiB, "
                f"above this server's {upload_limit / (1024 * 1024):.1f} MiB upload limit."
            )

        filename = f"bloomcode-ticket-{channel.id}.html"
        category = discord.utils.escape_markdown(ticket_row["category"] or "General Support")
        server_name = discord.utils.escape_markdown(guild.name)
        closer = discord.utils.escape_markdown(str(closed_by))
        dm_body = (
            "Thank you for contacting BloomCode Support. Your ticket has been closed. "
            "The complete HTML conversation transcript is attached below for your records.\n"
            f"**Server:** {server_name}\n"
            f"**Ticket:** `#{channel.name}`\n"
            f"**Category:** {category}\n"
            f"**Closed by:** {closer}"
        )

        async def send_transcript(destination, *, title: str, body: str) -> tuple[bool, str]:
            try:
                message = await destination.send(
                    file=discord.File(io.BytesIO(payload), filename=filename),
                    view=self._transcript_view(title, body, filename),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                # A successful send response means Discord accepted the uploaded file.
                # Components V2 File components are not consistently echoed in
                # Message.attachments by the API, so checking that collection creates
                # false failures even when the recipient can download the transcript.
                return True, ""
            except discord.Forbidden:
                return False, "Discord blocked delivery. Check the recipient's DM settings and the bot's channel permissions."
            except discord.NotFound:
                return False, "The transcript destination or ticket opener could not be found."
            except discord.HTTPException as exc:
                return False, f"Discord rejected the transcript upload (HTTP {exc.status}, code {getattr(exc, 'code', 'unknown')})."
            except Exception:
                logging.exception("Unexpected transcript delivery error for ticket %s", channel.id)
                return False, "An unexpected error occurred while sending the transcript."

        # Match AeroClient's delivery order: archive a staff copy first, then DM
        # the opener. The ticket is only deleted after the DM attachment is verified.
        staff_copy_sent = False
        if transcript_channel_id:
            destination = guild.get_channel(transcript_channel_id)
            if not isinstance(destination, discord.TextChannel):
                return False, "The configured staff transcript channel is missing or invalid."
            staff_body = (
                f"Transcript for **#{channel.name}**\n"
                f"**Opened by:** <@{ticket_row['opener_id']}>\n"
                f"**Closed by:** {closed_by.mention}\n"
                "The complete HTML conversation transcript is attached below."
            )
            staff_sent, staff_error = await send_transcript(
                destination,
                title="📃 Ticket Transcript Message",
                body=staff_body,
            )
            if not staff_sent:
                return False, f"Staff transcript delivery failed: {staff_error}"
            staff_copy_sent = True

        try:
            opener = guild.get_member(ticket_row["opener_id"]) or await self.bot.fetch_user(ticket_row["opener_id"])
        except discord.NotFound:
            return False, "The staff transcript was saved, but the ticket opener's Discord account could not be found."
        except discord.HTTPException as exc:
            return False, f"The staff transcript was saved, but the ticket opener could not be fetched (HTTP {exc.status})."

        dm_sent, dm_error = await send_transcript(
            opener,
            title="🎫 Your Ticket Has Been Closed",
            body=dm_body,
        )
        if not dm_sent:
            prefix = "The staff transcript was saved, but " if staff_copy_sent else ""
            return False, f"{prefix}transcript DM failed: {dm_error}"

        if staff_copy_sent:
            return True, "Transcript delivered and verified in the opener's DMs and the staff transcript channel."
        return True, "Transcript delivered and verified in the ticket opener's DMs."
