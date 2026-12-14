from __future__ import annotations
import html
from ..security import redact_sensitive


def _attachment_links(message) -> str:
    if not message.attachments:
        return ""
    items = []
    for attachment in message.attachments:
        name = html.escape(attachment.filename)
        url = html.escape(attachment.url, quote=True)
        items.append(f'<li><a href="{url}">{name}</a> ({attachment.size:,} bytes)</li>')
    return "<ul>" + "".join(items) + "</ul>"


async def build_html_transcript(channel, limit: int = 500) -> str:
    records = []
    async for message in channel.history(limit=limit, oldest_first=True):
        author = html.escape(str(message.author))
        timestamp = message.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
        content = html.escape(redact_sensitive(message.clean_content)).replace("\n", "<br>")
        if message.embeds:
            content += "<p><em>Message contained an embed (not fully archived).</em></p>"
        content += _attachment_links(message)
        records.append(f'<article><header><strong>{author}</strong> <time>{timestamp}</time></header><div>{content or "<em>(no text content)</em>"}</div></article>')
    title = html.escape(channel.name)
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>""" + title + """ transcript</title><style>
body{font:15px/1.55 system-ui,sans-serif;background:#f4f4f5;color:#18181b;margin:0;padding:24px}main{max-width:900px;margin:auto}h1{font-size:22px}article{background:white;border:1px solid #e4e4e7;border-radius:10px;padding:14px 16px;margin:12px 0;overflow-wrap:anywhere}header{display:flex;gap:12px;align-items:baseline;margin-bottom:8px}time{font-size:12px;color:#71717a}a{color:#2563eb}ul{margin-bottom:0}
</style></head><body><main><h1>BloomCode support transcript · #""" + title + """</h1><p>Latest """ + str(limit) + """ messages. Attachment links point to Discord-hosted files; embeds and attachment contents are not mirrored.</p>""" + "".join(records) + "</main></body></html>"
