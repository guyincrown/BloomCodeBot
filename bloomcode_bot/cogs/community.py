from __future__ import annotations

import re
import time
from urllib.parse import urlsplit
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from ..checks import send_log
from ..security import redact_sensitive
from ..views import TicketPanelView, v2_view
from ..services.welcome_image import create_welcome_image


INVITE_RE = re.compile(r"(?:discord\.gg/|discord(?:app)?\.com/invite/)([A-Za-z0-9-]+)", re.I)
ALLOWED_INVITES = {"a5MYaZCCdk"}  # Official BloomCode community invite


class Community(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.recent_messages: dict[tuple[int, int], tuple[str, int, float]] = {}
        self.recent_actions: dict[tuple[int, int], float] = {}

    @commands.hybrid_command(name="welcome", description="Set the welcome channel.")
    @commands.has_permissions(manage_guild=True)
    async def welcome(self, ctx, channel: discord.TextChannel):
        self.bot.db.set_config(ctx.guild.id, welcome_channel_id=channel.id)
        await ctx.send(f"Welcome messages will be sent to {channel.mention}.")

    @commands.hybrid_command(name="goodbye", description="Set the goodbye channel.")
    @commands.has_permissions(manage_guild=True)
    async def goodbye(self, ctx, channel: discord.TextChannel):
        self.bot.db.set_config(ctx.guild.id, goodbye_channel_id=channel.id)
        await ctx.send(f"Goodbye messages will be sent to {channel.mention}.")

    @commands.hybrid_command(name="autorole", description="Set or disable the automatic member role.")
    @app_commands.describe(role="Role to assign to new members; omit to disable autorole")
    async def autorole(self, ctx, role: discord.Role | None = None):
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.manage_roles:
            return await ctx.send("You need Manage Roles to configure autorole.")
        if role is None:
            self.bot.db.set_config(ctx.guild.id, autorole_id=None)
            return await ctx.send("Autorole disabled.")
        if not ctx.guild.me or not ctx.guild.me.guild_permissions.manage_roles:
            return await ctx.send("I need Manage Roles before an autorole can be configured.")
        if role.is_default() or role.managed or role >= ctx.guild.me.top_role:
            return await ctx.send("I cannot assign that role. Choose a normal role below my highest role.")
        if ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role:
            return await ctx.send("Your highest role must be above the autorole you configure.")
        self.bot.db.set_config(ctx.guild.id, autorole_id=role.id)
        await ctx.send(f"Autorole set to {role.mention}.")

    @commands.hybrid_command(name="ticket-panel", description="Publish the BloomCode support ticket panel.")
    @commands.has_permissions(manage_guild=True)
    async def ticket_panel(self, ctx):
        cfg = self.bot.db.config(ctx.guild.id)
        category = ctx.guild.get_channel(cfg.get("ticket_category_id") or 0)
        staff_role = ctx.guild.get_role(cfg.get("ticket_staff_role_id") or 0)
        if not isinstance(category, discord.CategoryChannel) or not staff_role:
            return await ctx.send("Configure the ticket category and staff role using `?panel` first.")
        await ctx.send(view=TicketPanelView(self.bot))

    @commands.hybrid_command(name="feedback", description="Submit a BloomCode bug report or feature idea.")
    @commands.cooldown(1, 60, commands.BucketType.user)
    @app_commands.describe(kind="Choose bug or idea", details="Describe the issue or suggestion")
    async def feedback(self, ctx, kind: str, *, details: str):
        if not ctx.guild:
            return await ctx.send("Use this command in the BloomCode community server.")
        kind = kind.lower()
        if kind not in {"bug", "idea"}:
            return await ctx.send("Choose `bug` or `idea`.")
        if not 20 <= len(details) <= 1500:
            return await ctx.send("Details must be between 20 and 1500 characters.")
        cfg = self.bot.db.config(ctx.guild.id)
        channel = ctx.guild.get_channel(cfg.get("feedback_channel_id") or 0)
        if not isinstance(channel, discord.TextChannel):
            return await ctx.send("The feedback channel has not been configured yet. Please contact staff.")
        try:
            await channel.send(
                view=v2_view(
                    f"BloomCode {('bug report' if kind == 'bug' else 'feature idea')}",
                    f"{redact_sensitive(details)}\n\nSubmitted by: {ctx.author.mention} (`{ctx.author.id}`)",
                ),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            await ctx.send("Your feedback was submitted. Please do not include passwords, tokens, private keys or `.env` values.")
        except discord.Forbidden:
            await ctx.send("I cannot post in the configured feedback channel. Staff should check my channel permissions.")
        except discord.HTTPException:
            await ctx.send("Discord could not submit your feedback right now.")

    @commands.hybrid_command(name="partner", description="Submit a community partnership request.")
    @commands.cooldown(1, 300, commands.BucketType.user)
    @app_commands.describe(invite="A permanent Discord invite URL", description="Tell staff about your community")
    async def partner(self, ctx, invite: str, *, description: str):
        if not ctx.guild:
            return await ctx.send("Use this command in a server.")
        parsed_invite = urlsplit(invite.strip())
        invite_code = parsed_invite.path.strip("/").split("/")[0]
        if (
            len(invite) > 200
            or parsed_invite.scheme != "https"
            or parsed_invite.hostname not in {
                "discord.gg", "discord.com", "www.discord.com",
                "discordapp.com", "www.discordapp.com",
            }
            or not re.fullmatch(r"[A-Za-z0-9-]{2,64}", invite_code)
        ):
            return await ctx.send("Provide a valid HTTPS Discord invite URL.")
        invite = redact_sensitive(invite.strip())
        if not 10 <= len(description) <= 1000:
            return await ctx.send("Description must be between 10 and 1000 characters.")
        description = redact_sensitive(description)
        item_id = self.bot.db.add_partnership(ctx.guild.id, ctx.author.id, invite, description)
        cfg = self.bot.db.config(ctx.guild.id)
        log_channel = ctx.guild.get_channel(cfg.get("log_channel_id") or 0)
        if isinstance(log_channel, discord.TextChannel):
            try:
                await log_channel.send(
                    view=v2_view(
                        f"Partnership request #{item_id}",
                        f"Applicant: {ctx.author.mention}\nInvite: {invite}\nDescription: {description}",
                    ),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except (discord.Forbidden, discord.HTTPException):
                pass
        await ctx.send(f"Partnership request **#{item_id}** submitted for staff review.")

    @commands.hybrid_command(name="partners", description="List pending partnership requests.")
    @commands.has_permissions(manage_guild=True)
    async def partners(self, ctx):
        rows = self.bot.db.pending_partnerships(ctx.guild.id)
        if not rows:
            return await ctx.send("There are no pending partnership requests.", ephemeral=ctx.interaction is not None)
        body = "\n\n".join(
            f"**#{row['id']}** · <@{row['applicant_id']}>\n{row['invite_url']}\n"
            f"{redact_sensitive(row['description'])[:300]}\n"
            f"Review: `?partner-review {row['id']} approve/reject`"
            for row in rows[:10]
        )
        view = v2_view("Pending partnerships", body)
        if ctx.interaction is not None:
            return await ctx.send(view=view, ephemeral=True)
        try:
            await ctx.author.send(view=view)
            await ctx.send("I sent the pending partnership queue to your DMs.")
        except discord.Forbidden:
            await ctx.send("I could not DM the partnership queue. Enable DMs and try again.")

    @commands.hybrid_command(name="partner-review", description="Approve or reject a partnership request.")
    @app_commands.describe(request_id="Request number", decision="approve or reject")
    @commands.has_permissions(manage_guild=True)
    async def partner_review(self, ctx, request_id: int, decision: str):
        decision = decision.lower()
        if decision not in {"approve", "reject"}:
            return await ctx.send("Decision must be `approve` or `reject`.")
        row = self.bot.db.conn.execute(
            "SELECT * FROM partnerships WHERE id=? AND guild_id=? AND status='pending'",
            (request_id, ctx.guild.id),
        ).fetchone()
        if not row:
            return await ctx.send("Pending request not found.")
        self.bot.db.review_partnership(request_id, decision, ctx.author.id)
        outcome = "approved" if decision == "approve" else "rejected"
        try:
            applicant = ctx.guild.get_member(row["applicant_id"]) or await self.bot.fetch_user(row["applicant_id"])
            await applicant.send(f"Your BloomCode community partnership request #{request_id} was {outcome}.")
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            pass
        await send_log(
            ctx.guild, self.bot.db, "Partnership reviewed",
            f"Request: #{request_id}\nDecision: {outcome}\nReviewer: {ctx.author.mention}",
        )
        await ctx.send(f"Partnership request **#{request_id}** {outcome}.")

    @commands.hybrid_command(name="showcase", description="Share a GitHub project with the BloomCode community.")
    @commands.cooldown(1, 180, commands.BucketType.user)
    @app_commands.describe(
        title="Project name",
        repository_url="Public GitHub repository URL",
        description="What does the project do?",
    )
    async def showcase(self, ctx, title: str, repository_url: str, *, description: str):
        if not ctx.guild:
            return await ctx.send("Use this command in the BloomCode community server.")
        if not 3 <= len(title.strip()) <= 80:
            return await ctx.send("Project title must be between 3 and 80 characters.")
        if not 20 <= len(description) <= 1000:
            return await ctx.send("Project description must be between 20 and 1000 characters.")
        parsed = urlsplit(repository_url.strip())
        if parsed.scheme != "https" or parsed.hostname not in {"github.com", "www.github.com"} or not parsed.path.strip("/"):
            return await ctx.send("Provide a public HTTPS GitHub repository URL.")
        safe_url = redact_sensitive(repository_url.strip())
        cfg = self.bot.db.config(ctx.guild.id)
        channel = ctx.guild.get_channel(cfg.get("showcase_channel_id") or 0)
        if not isinstance(channel, discord.TextChannel):
            return await ctx.send("The project showcase channel has not been configured yet. Please contact staff.")
        body = (
            f"**Creator:** {ctx.author.mention}\n"
            f"**Repository:** <{safe_url}>\n\n"
            f"{redact_sensitive(description)}"
        )
        try:
            await channel.send(
                view=v2_view(f"Project showcase · {discord.utils.escape_markdown(title.strip())}", body),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            await ctx.send("Your project was submitted to the showcase channel.", ephemeral=ctx.interaction is not None)
        except discord.Forbidden:
            await ctx.send("I cannot post in the configured showcase channel. Staff should check my channel permissions.")
        except discord.HTTPException:
            await ctx.send("Discord could not publish the project showcase entry.")

    @commands.hybrid_command(name="announce", description="Publish a community announcement in this channel.")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(title="Optional announcement heading", message="Announcement content")
    async def announce(self, ctx, *, message: str, title: str | None = None):
        if not ctx.guild or not isinstance(ctx.channel, (discord.TextChannel, discord.Thread)):
            return await ctx.send("Use this command in a server text channel.")
        if not 10 <= len(message) <= 2500:
            return await ctx.send("The announcement message must be between 10 and 2500 characters.")
        if title is not None and not 1 <= len(title.strip()) <= 80:
            return await ctx.send("The title must be between 1 and 80 characters.")
        content = redact_sensitive(message)
        try:
            if title and title.strip():
                await ctx.channel.send(
                    view=v2_view(discord.utils.escape_markdown(title.strip()), content),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            else:
                await ctx.channel.send(content, allowed_mentions=discord.AllowedMentions.none())
            await send_log(
                ctx.guild, self.bot.db, "Community announcement",
                f"Published by {ctx.author.mention} in {ctx.channel.mention}.",
            )
            await ctx.send("Announcement published.", ephemeral=ctx.interaction is not None)
        except discord.Forbidden:
            await ctx.send("I cannot publish in this channel. Check Send Messages permissions.")
        except discord.HTTPException:
            await ctx.send("Discord could not publish the announcement.")

    @app_commands.command(name="embed", description="Publish a Components v2 message or a traditional embed.")
    @app_commands.describe(
        description="Main text to display",
        mode="Choose Components v2 or a traditional embed",
        title="Optional heading",
        color="Optional embed color as a hex value, such as #5865F2",
        footer="Optional footer text (traditional embeds)",
        image="Optional image file to attach",
        thumbnail="Optional thumbnail file to attach",
    )
    @app_commands.choices(mode=[
        app_commands.Choice(name="Components v2", value="v2"),
        app_commands.Choice(name="Traditional embed", value="embed"),
    ])
    @app_commands.checks.has_permissions(manage_messages=True)
    async def embed(
        self,
        interaction: discord.Interaction,
        description: str,
        mode: app_commands.Choice[str] | None = None,
        title: str | None = None,
        color: str | None = None,
        footer: str | None = None,
        image: discord.Attachment | None = None,
        thumbnail: discord.Attachment | None = None,
    ):
        if not interaction.guild or not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
            return await interaction.response.send_message(
                "Use this command in a server text channel.", ephemeral=True,
            )
        if not 1 <= len(description) <= 4000:
            return await interaction.response.send_message(
                "Description must be between 1 and 4000 characters.", ephemeral=True,
            )
        if title is not None and len(title) > 256:
            return await interaction.response.send_message("Title must be 256 characters or fewer.", ephemeral=True)
        if footer is not None and len(footer) > 2048:
            return await interaction.response.send_message("Footer must be 2048 characters or fewer.", ephemeral=True)

        chosen_mode = mode.value if mode else "v2"
        embed_color = None
        if chosen_mode == "embed" and color:
            raw_color = color.strip().removeprefix("#")
            if not re.fullmatch(r"[0-9A-Fa-f]{6}", raw_color):
                return await interaction.response.send_message(
                    "Color must be a six-digit hex value, such as `#5865F2`.", ephemeral=True,
                )
            embed_color = discord.Colour(int(raw_color, 16))

        await interaction.response.defer(ephemeral=True, thinking=True)

        files: list[discord.File] = []
        try:
            image_file = await self._image_attachment(image, "image") if image else None
            thumbnail_file = await self._image_attachment(thumbnail, "thumbnail") if thumbnail else None
            if image_file:
                files.append(image_file)
            if thumbnail_file:
                files.append(thumbnail_file)

            safe_description = redact_sensitive(description)
            safe_title = redact_sensitive(title.strip()) if title and title.strip() else None

            if chosen_mode == "v2":
                # Components V2 layout: large image first, divider, then the
                # message text. The optional thumbnail is the Section accessory
                # so Discord renders it compactly at the upper-right of the text.
                view = discord.ui.LayoutView(timeout=None)
                content = f"# {discord.utils.escape_markdown(safe_title)}\n{safe_description}" if safe_title else safe_description
                content = content[:4000]
                components = []

                if image_file:
                    components.append(discord.ui.MediaGallery(
                        discord.MediaGalleryItem(media=f"attachment://{image_file.filename}")
                    ))
                    components.append(discord.ui.Separator())

                text_display = discord.ui.TextDisplay(content)
                if thumbnail_file:
                    text_section = discord.ui.Section(
                        text_display,
                        accessory=discord.ui.Thumbnail(
                            media=f"attachment://{thumbnail_file.filename}"
                        ),
                    )
                    components.append(text_section)
                else:
                    components.append(text_display)

                view.add_item(discord.ui.Container(*components))

                await interaction.channel.send(
                    view=view,
                    files=files or None,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            else:
                rich_embed = discord.Embed(
                    title=safe_title,
                    description=safe_description,
                    colour=embed_color,
                )
                if footer:
                    rich_embed.set_footer(text=redact_sensitive(footer))
                if image_file:
                    rich_embed.set_image(url=f"attachment://{image_file.filename}")
                if thumbnail_file:
                    rich_embed.set_thumbnail(url=f"attachment://{thumbnail_file.filename}")

                await interaction.channel.send(
                    embed=rich_embed,
                    files=files or None,
                    allowed_mentions=discord.AllowedMentions.none(),
                )

            await interaction.edit_original_response(content="Embed published anonymously.")
        except ValueError as error:
            await interaction.edit_original_response(content=str(error))
        except discord.Forbidden:
            await interaction.edit_original_response(content="I cannot publish in this channel.")
        except discord.HTTPException:
            await interaction.edit_original_response(content="Discord could not publish that message.")
        finally:
            for file in files:
                file.close()

    @staticmethod
    async def _image_attachment(attachment: discord.Attachment, label: str) -> discord.File:
        content_type = attachment.content_type or ""
        if not content_type.lower().startswith("image/"):
            raise ValueError(f"The {label} attachment must be an image file.")
        return await attachment.to_file(filename=f"{label}-{attachment.filename}")

    @commands.hybrid_command(name="say", description="Send a message as BloomCode Bot.")
    @commands.has_permissions(manage_messages=True)
    @app_commands.describe(
        message="Message to send",
        webhook="Send through a webhook using the BloomCode Bot name and logo",
    )
    async def say(self, ctx, message: str, webhook: bool = False):
        if not ctx.guild or not isinstance(ctx.channel, discord.TextChannel):
            return await ctx.send("Use this command in a server text channel.")
        if not 1 <= len(message) <= 2000:
            return await ctx.send("Message must be between 1 and 2000 characters.")

        safe_message = redact_sensitive(message)
        try:
            if not webhook:
                await ctx.channel.send(
                    safe_message,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            else:
                webhooks = await ctx.channel.webhooks()
                hook = next(
                    (
                        item for item in webhooks
                        if item.user and self.bot.user and item.user.id == self.bot.user.id
                    ),
                    None,
                )
                if hook is None:
                    hook = await ctx.channel.create_webhook(name="BloomCode Bot")

                bot_user = self.bot.user
                await hook.send(
                    safe_message,
                    username=bot_user.name if bot_user else "BloomCode Bot",
                    avatar_url=bot_user.display_avatar.url if bot_user else None,
                    allowed_mentions=discord.AllowedMentions.none(),
                )

            await ctx.send("Message sent.", ephemeral=ctx.interaction is not None)
        except discord.Forbidden:
            await ctx.send(
                "I cannot send that message. Webhook mode also requires Manage Webhooks.",
                ephemeral=ctx.interaction is not None,
            )
        except discord.HTTPException:
            await ctx.send("Discord could not send that message.", ephemeral=ctx.interaction is not None)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        cfg = self.bot.db.config(member.guild.id)
        role = member.guild.get_role(cfg.get("autorole_id") or 0)
        if role and member.guild.me and role < member.guild.me.top_role:
            try:
                await member.add_roles(role, reason="BloomCode autorole")
            except discord.HTTPException:
                pass
        channel = member.guild.get_channel(cfg.get("welcome_channel_id") or 0)
        if isinstance(channel, discord.TextChannel):
            try:
                from io import BytesIO
                from discord.ui import Container, LayoutView, MediaGallery, Separator, TextDisplay

                avatar_bytes = None
                try:
                    avatar_bytes = await member.display_avatar.with_size(256).read()
                except (discord.HTTPException, OSError):
                    pass

                username = member.display_name
                banner = create_welcome_image(
                    username=username,
                    member_number=member.guild.member_count or member.guild._member_count or 1,
                    avatar_bytes=avatar_bytes,
                )
                def channel_mention(slug: str) -> str:
                    # Match channels named either "rules" or "┃rules" and
                    # render a real Discord channel mention instead of plain text.
                    for text_channel in member.guild.text_channels:
                        normalized = re.sub(r"^[^a-z0-9]+", "", text_channel.name.casefold())
                        if normalized == slug.casefold():
                            return text_channel.mention
                    return f"#┃{slug}"

                body = (
                    "# Welcome to BloomCode <3\n\n"
                    f"Hey {member.mention}, glad you're here!\n\n"
                    "Welcome to BloomCode — a free Android IDE that brings development straight to your phone. "
                    "Write, run, and ship code with a full-featured editor, built-in terminal, Git and GitHub "
                    "integration, and support for running Node.js and Discord.js bots through Termux.\n\n"
                    "We're an indie project with a growing community. Whether you're here to learn, ask questions, "
                    "share something you've built, exchange ideas, or simply meet other developers, you're in the "
                    "right place. Be respectful, help each other out, and make yourself at home.\n\n"
                    "**Getting Started**\n\n"
                    f"First, read {channel_mention('rules')} and introduce yourself in "
                    f"{channel_mention('introductions')}. You can get the app from {channel_mention('downloads')}, "
                    f"ask for help in {channel_mention('code-help')}, report issues in "
                    f"{channel_mention('bug-reports')}, or share suggestions in "
                    f"{channel_mention('feature-requests')}. Have a project to show? Post it in "
                    f"{channel_mention('showcase')}. For general conversations, head to "
                    f"{channel_mention('general')}. If you need assistance from the staff team, open a ticket in "
                    f"{channel_mention('create-ticket')}.\n\n"
                    "**Explore BloomCode**\n\n"
                    "[Website](https://bloomcodeapp.vercel.app) · "
                    "[Latest Download](https://github.com/guyincrown/BloomCode/releases/latest) · "
                    "[Source Code](https://github.com/guyincrown/BloomCode) · "
                    "[Meet the Developer](https://crownwtf.vercel.app)\n\n"
                    "Thanks for joining us. Now, go build something real.\n"
                    "-# Made with <3"
                )
                view = LayoutView(timeout=None)
                view.add_item(Container(
                    MediaGallery(discord.MediaGalleryItem(media="attachment://bloomcode-welcome.png")),
                    Separator(),
                    TextDisplay(body),
                ))
                await channel.send(
                    file=discord.File(BytesIO(banner), filename="bloomcode-welcome.png"),
                    view=view,
                    allowed_mentions=discord.AllowedMentions(users=[member], roles=False, everyone=False),
                )
            except (discord.HTTPException, OSError, ValueError):
                pass
        await send_log(member.guild, self.bot.db, "Member joined", f"{member.mention} joined the BloomCode community.")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        cfg = self.bot.db.config(member.guild.id)
        channel = member.guild.get_channel(cfg.get("goodbye_channel_id") or 0)
        if isinstance(channel, discord.TextChannel):
            try:
                await channel.send(view=v2_view(
                    "Member left",
                    f"**{discord.utils.escape_markdown(str(member))}** has left the BloomCode community.",
                ))
            except discord.HTTPException:
                pass
        await send_log(
            member.guild, self.bot.db, "Member left",
            f"{discord.utils.escape_markdown(str(member))} (`{member.id}`) left the server.",
        )

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or not isinstance(message.author, discord.Member):
            return
        if message.content.startswith("?"):
            return
        cfg = self.bot.db.config(message.guild.id)
        if not cfg["automod_enabled"]:
            return
        if message.author.guild_permissions.manage_messages or message.author.guild_permissions.administrator:
            return

        content = message.content
        key = (message.guild.id, message.author.id)
        previous, count, last_seen = self.recent_messages.get(key, ("", 0, 0.0))
        now = time.monotonic()
        count = count + 1 if content and content == previous and now - last_seen <= 8 else 1
        self.recent_messages[key] = (content, count, now)
        if len(self.recent_messages) > 5000:
            cutoff = now - 300
            self.recent_messages = {k: v for k, v in self.recent_messages.items() if v[2] >= cutoff}
            self.recent_actions = {k: v for k, v in self.recent_actions.items() if v >= cutoff}

        reason = None
        if count >= 5:
            reason = "repeated message spam"
        elif len(message.mentions) >= 8 or message.mention_everyone:
            reason = "mass mentions"
        else:
            invite = INVITE_RE.search(content)
            if invite and invite.group(1).lower() not in {code.lower() for code in ALLOWED_INVITES} and not message.author.guild_permissions.manage_guild:
                reason = "unapproved Discord invite"

        if reason:
            deleted = False
            timed_out = False
            try:
                await message.delete()
                deleted = True
            except discord.HTTPException:
                pass
            if now - self.recent_actions.get(key, 0.0) >= 60:
                try:
                    await message.author.timeout(timedelta(minutes=2), reason=f"BloomCode automod: {reason}")
                    timed_out = True
                    self.recent_actions[key] = now
                except discord.HTTPException:
                    pass
            if deleted or timed_out:
                self.recent_messages[key] = (content, 0, now)
                try:
                    await message.channel.send(
                        f"{message.author.mention}, your message was flagged for {reason}.",
                        delete_after=6,
                        allowed_mentions=discord.AllowedMentions(users=[message.author]),
                    )
                except discord.HTTPException:
                    pass
                await send_log(
                    message.guild, self.bot.db, "Automod action",
                    f"Member: {message.author.mention}\nChannel: {message.channel.mention}\n"
                    f"Rule: {reason}\nMessage deleted: {deleted} · timeout applied: {timed_out}",
                )


async def setup(bot):
    await bot.add_cog(Community(bot))
