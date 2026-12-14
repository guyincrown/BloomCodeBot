from __future__ import annotations

import html
from datetime import datetime, timezone
from urllib.parse import urlsplit
from ..security import redact_sensitive


def _safe_url(value: str) -> str:
    value = redact_sensitive(value or "")
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return ""
    return html.escape(value, quote=True)


def _attachment_links(message) -> str:
    attachments = getattr(message, "attachments", None) or []
    if not attachments:
        return ""
    items = []
    for attachment in attachments:
        name = html.escape(getattr(attachment, "filename", "Attachment"))
        url = _safe_url(getattr(attachment, "url", ""))
        size = int(getattr(attachment, "size", 0) or 0)
        if url:
            items.append(f'<li><a href="{url}" target="_blank" rel="noopener noreferrer">{name}</a> ({size:,} bytes)</li>')
        else:
            items.append(f"<li>{name} (link omitted by safety filter)</li>")
    return "<ul>" + "".join(items) + "</ul>"


def _embed_summary(message) -> str:
    blocks = []
    for embed in getattr(message, "embeds", None) or []:
        title = html.escape(getattr(embed, "title", "") or "Embed")
        description = redact_sensitive(getattr(embed, "description", "") or "")
        description = html.escape(description).replace("\n", "<br>")
        fields = []
        for field in getattr(embed, "fields", []) or []:
            fields.append(
                "<p><strong>" + html.escape(str(getattr(field, "name", "Field"))) +
                "</strong><br>" + html.escape(redact_sensitive(str(getattr(field, "value", "")))).replace("\n", "<br>") +
                "</p>"
            )
        blocks.append(
            '<section class="embed"><strong>' + title + "</strong>" +
            ("<p>" + description + "</p>" if description else "") +
            "".join(fields) + "</section>"
        )
    return "".join(blocks)


def _component_text(components) -> list[str]:
    texts = []
    for component in components or []:
        content = getattr(component, "content", None)
        if isinstance(content, str):
            texts.append(content)
        texts.extend(_component_text(getattr(component, "children", None)))
    return texts


async def build_html_transcript(channel, limit: int | None = None) -> str:
    """Fetch messages oldest-first. `limit=None` includes the full available channel history."""
    records = []
    async for message in channel.history(limit=limit, oldest_first=True):
        author_obj = getattr(message, "author", "Unknown user")
        display = getattr(getattr(message, "author", None), "display_name", None)
        author = html.escape(str(display or author_obj))
        created_at = getattr(message, "created_at", None)
        if created_at is None:
            timestamp = "Unknown timestamp"
            iso = ""
        else:
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            created_at = created_at.astimezone(timezone.utc)
            timestamp = created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
            iso = created_at.isoformat()
        content_source = getattr(message, "clean_content", None)
        if content_source is None:
            content_source = getattr(message, "content", "")
        content = html.escape(redact_sensitive(str(content_source or ""))).replace("\n", "<br>")
        if getattr(message, "edited_at", None):
            content += '<span class="edited"> (edited)</span>'
        panel = "\n".join(_component_text(getattr(message, "components", None)))
        if panel:
            content += "<div>" + html.escape(redact_sensitive(panel)).replace("\n", "<br>") + "</div>"
        content += _embed_summary(message)
        content += _attachment_links(message)
        if not content:
            content = '<em class="muted">(no text content)</em>'
        is_bot = bool(getattr(author_obj, "bot", False))
        bot_tag = '<span class="tag">BOT</span>' if is_bot else ""
        records.append(
            '<article><header><strong>' + author + "</strong>" + bot_tag +
            '<time datetime="' + html.escape(iso, quote=True) + '">' + timestamp +
            "</time></header><div class=\"content\">" + content + "</div></article>"
        )

    title = html.escape(str(getattr(channel, "name", "ticket")))
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    count = len(records)
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BloomCode support transcript · """ + title + """</title>
<style>
:root{color-scheme:light dark}*{box-sizing:border-box}
body{font:14px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;padding:24px;background:Canvas;color:CanvasText}
main{max-width:960px;margin:auto}.header{padding:20px 22px;border:1px solid color-mix(in srgb,CanvasText 16%,transparent);border-radius:14px}
h1{font-size:22px;margin:0 0 8px}.muted,time{opacity:.68;font-size:12px}
article{padding:16px 18px;margin:12px 0;border:1px solid color-mix(in srgb,CanvasText 14%,transparent);border-radius:12px;overflow-wrap:anywhere}
header{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:8px}
time{margin-left:auto}.content{white-space:normal;overflow-wrap:anywhere}
a{color:LinkText}.embed{margin-top:10px;padding:12px;border:1px solid color-mix(in srgb,CanvasText 18%,transparent);border-radius:8px}
.tag{font-size:10px;border:1px solid currentColor;border-radius:4px;padding:1px 5px;opacity:.7}
.edited{font-size:11px;opacity:.6}
</style></head><body><main>
<div class="header"><h1>BloomCode support transcript</h1>
<div>#""" + title + """ · """ + str(count) + """ messages</div>
<div class="muted">Generated """ + generated + """ · Times shown in UTC</div>
</div>
""" + "".join(records) + """
</main></body></html>"""
