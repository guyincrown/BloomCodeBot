from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps


WIDTH, HEIGHT = 1024, 450


def _font(size: int, bold: bool = False):
    paths = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]
        if bold else
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"]
    )
    for path in paths:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _fit_font(text: str, max_width: int, start: int, minimum: int = 22, bold: bool = True):
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for size in range(start, minimum - 1, -2):
        font = _font(size, bold)
        if probe.textbbox((0, 0), text, font=font)[2] <= max_width:
            return font
    return _font(minimum, bold)


def _avatar_image(avatar_bytes: bytes | None) -> Image.Image:
    if avatar_bytes:
        try:
            return ImageOps.fit(Image.open(BytesIO(avatar_bytes)).convert("RGB"), (270, 270))
        except (OSError, ValueError):
            pass
    avatar = Image.new("RGB", (270, 270), (30, 31, 34))
    d = ImageDraw.Draw(avatar)
    d.ellipse((94, 54, 176, 136), fill=(155, 157, 164))
    d.pieslice((57, 145, 213, 295), 180, 360, fill=(155, 157, 164))
    return avatar


def create_welcome_image(username: str, member_number: int, avatar_bytes: bytes | None = None) -> bytes:
    """Render the BloomCode member welcome banner as a PNG."""
    base = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    px = base.load()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            # Subtle green glow at lower left and plum glow behind the avatar.
            gl = max(0.0, 1.0 - (((x - 25) / 440) ** 2 + ((y - 430) / 360) ** 2) ** 0.5)
            gr = max(0.0, 1.0 - (((x - 850) / 430) ** 2 + ((y - 215) / 380) ** 2) ** 0.5)
            px[x, y] = (int(1 + 4 * gl), int(1 + 31 * gl), int(4 + 17 * gl)) if gl > gr else (int(2 + 24 * gr), int(1 + 2 * gr), int(8 + 14 * gr))

    draw = ImageDraw.Draw(base)
    muted = (151, 152, 163)
    draw.text((55, 70), "BLOOMCODE · NEW MEMBER", font=_font(20, True), fill=muted, stroke_width=0)
    draw.text((50, 105), "Welcome", font=_font(100, True), fill=(255, 255, 255))
    name = str(username or "new member").strip()
    draw.text((56, 216), name, font=_fit_font(name, 535, 38, 25), fill=(255, 255, 255))
    draw.text((56, 271), f"you're member #{max(1, int(member_number))}", font=_font(21, True), fill=muted)

    # Small welcome chips matching the supplied reference.
    labels = [(56, "say hi", 86), (154, "keep it chill", 131), (297, "build something", 172), (480, "<3", 61)]
    for x, label, width in labels:
        draw.rounded_rectangle((x, 334, x + width, 376), radius=21, fill=(24, 24, 27), outline=(70, 70, 76), width=1)
        box = draw.textbbox((0, 0), label, font=_font(16, True))
        tw, th = box[2] - box[0], box[3] - box[1]
        draw.text((x + (width - tw) / 2, 345 - box[1]), label, font=_font(16, True), fill=(255, 255, 255))

    # Rainbow avatar ring.
    cx, cy, radius = 800, 225, 147
    ring = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    rp = ring.load()
    stops = [(0.00, (255, 40, 111)), (0.20, (183, 61, 238)), (0.40, (62, 179, 255)),
             (0.58, (74, 224, 95)), (0.76, (255, 218, 39)), (0.90, (255, 119, 30)), (1.00, (255, 40, 111))]
    import math
    for yy in range(cy - radius - 3, cy + radius + 4):
        for xx in range(cx - radius - 3, cx + radius + 4):
            dx, dy = xx - cx, yy - cy
            dist = math.hypot(dx, dy)
            if radius - 4 <= dist <= radius + 4:
                angle = (math.atan2(dy, dx) + math.pi / 2) % (2 * math.pi) / (2 * math.pi)
                for i in range(len(stops) - 1):
                    if stops[i][0] <= angle <= stops[i + 1][0]:
                        t = (angle - stops[i][0]) / (stops[i + 1][0] - stops[i][0])
                        c1, c2 = stops[i][1], stops[i + 1][1]
                        color = tuple(int(c1[k] * (1 - t) + c2[k] * t) for k in range(3))
                        rp[xx, yy] = (*color, 255)
                        break
    base = Image.alpha_composite(base.convert("RGBA"), ring)

    avatar = _avatar_image(avatar_bytes)
    mask = Image.new("L", (270, 270), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 269, 269), fill=255)
    avatar_layer = Image.new("RGBA", (270, 270), (0, 0, 0, 0))
    avatar_layer.paste(avatar, (0, 0), mask)
    base.alpha_composite(avatar_layer, (cx - 135, cy - 135))
    ImageDraw.Draw(base).ellipse((cx - 135, cy - 135, cx + 135, cy + 135), outline=(8, 8, 10), width=6)

    # BloomCode flower mark, overlapping the lower-right of the avatar ring.
    logo = Image.new("RGBA", (104, 104), (0, 0, 0, 0))
    ld = ImageDraw.Draw(logo)
    ld.ellipse((0, 0, 103, 103), fill=(0, 0, 0, 255))
    colors = [(255, 62, 111), (255, 137, 36), (255, 220, 56), (117, 226, 81),
              (50, 207, 177), (57, 153, 255), (149, 89, 255), (226, 66, 206)]
    for i, color in enumerate(colors):
        angle = i * math.pi / 4 - math.pi / 2
        x = 52 + math.cos(angle) * 21
        y = 48 + math.sin(angle) * 21
        ld.ellipse((x - 9, y - 15, x + 9, y + 15), outline=color, width=7)
    ld.ellipse((43, 40, 61, 58), outline=(255, 255, 255), width=3)
    ld.text((42, 62), "</>", font=_font(13, True), fill=(255, 255, 255))
    base.alpha_composite(logo, (870, 292))

    output = BytesIO()
    base.convert("RGB").save(output, format="PNG", optimize=True)
    return output.getvalue()
