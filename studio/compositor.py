"""Compositor: burns scene art, narration captions, and the end card into frames.

This is the storytelling layer the raw shader plates lack: a sun disc for the
flare beat, a horizon for the energy wave, telegraph-pole silhouettes against
the aurora, a white radial burst at the crisis peak, plus large kinetic
captions synced to the narration lines.
"""

import numpy as np
from PIL import Image, ImageDraw, ImageFont

CAPTION_MAX_CHARS = 30
CAPTION_SIZE = 58
END_CARD_SIZE = 92


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def wrap_caption(text, max_chars=CAPTION_MAX_CHARS):
    words = text.split()
    lines, current = [], ""
    for word in words:
        candidate = ("%s %s" % (current, word)).strip()
        if len(candidate) > max_chars and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def draw_caption(img, line, progress=0.0, top_stamp=None):
    w, h = img.size
    draw = ImageDraw.Draw(img)
    if top_stamp:
        draw.text((w // 2, int(0.055 * h)), top_stamp, font=_font(int(CAPTION_SIZE * 0.8)),
                  fill=(255, 200, 60), anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0))
    lines = wrap_caption(line)
    chunk_idx = min(int(progress * len(lines)), len(lines) - 1)
    text = lines[chunk_idx]
    y = int(0.82 * h)
    draw.text((w // 2, y), text, font=_font(CAPTION_SIZE), fill=(255, 255, 255),
              anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0))
    if len(lines) > 1:
        for i in range(len(lines)):
            color = (255, 255, 255) if i == chunk_idx else (120, 120, 120)
            draw.ellipse([w // 2 - len(lines) * 14 + i * 28 - 5, y + 58,
                          w // 2 - len(lines) * 14 + i * 28 + 5, y + 68], fill=color)
    return img


def _sun_disc(draw, cx, cy, radius):
    for r, color in ((radius * 2.1, (120, 60, 10)), (radius * 1.6, (200, 110, 20)),
                     (radius * 1.25, (255, 180, 60)), (radius, (255, 245, 220))):
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    draw.ellipse([cx - radius * 0.92, cy - radius * 0.92, cx + radius * 0.92, cy + radius * 0.92],
                 fill=(255, 252, 240))


def _telegraph_poles(draw, w, h, ground_y):
    pole_w = max(6, int(w * 0.012))
    xs = [int(w * f) for f in (0.22, 0.5, 0.78)]
    tops = []
    for x in xs:
        top = ground_y - int(h * 0.16)
        tops.append((x, top))
        draw.rectangle([x - pole_w // 2, top, x + pole_w // 2, ground_y + h], fill=(8, 8, 10))
        draw.rectangle([x - int(pole_w * 2.2), top + int(h * 0.012),
                        x + int(pole_w * 2.2), top + int(h * 0.012) + max(4, pole_w // 2)], fill=(8, 8, 10))
    for (x1, y1), (x2, y2) in zip(tops, tops[1:]):
        points = []
        for step in range(25):
            f = step / 24.0
            sag = int(4 * (1 - (2 * f - 1) ** 2) * h * 0.02)
            points.append((x1 + (x2 - x1) * f, y1 + (y2 - y1) * f + sag))
        draw.line(points, fill=(10, 10, 12), width=max(2, pole_w // 3))
    return tops


def scene_overlay(img, effect, t_fraction, rng, intensity=1.0):
    w, h = img.size
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    band = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(band)
    for y in range(int(0.70 * h), h):
        alpha = int(min(160, (y - 0.70 * h) / (0.30 * h) * 190))
        bdraw.line([(0, y), (w, y)], fill=(0, 0, 0, alpha))
    overlay = Image.alpha_composite(overlay, band)
    draw = ImageDraw.Draw(overlay)

    if effect == "fire":
        _sun_disc(draw, w // 2, int(0.20 * h), int(w * 0.085 * intensity))
    elif effect == "caustics":
        hy = int(0.66 * h)
        draw.line([(0, hy), (w, hy)], fill=(210, 235, 255, 110), width=3)
        for x in range(0, w, w // 24):
            draw.line([(x, hy), (x + w // 48, hy + 3)], fill=(255, 255, 255, 70), width=2)
    elif effect == "tunnel":
        for k in range(28):
            angle = k / 28.0 * 2 * np.pi
            x2 = w // 2 + int(np.cos(angle) * w)
            y2 = h // 2 + int(np.sin(angle) * h)
            draw.line([(w // 2, h // 2), (x2, y2)], fill=(255, 255, 255, 26), width=2)
    elif effect == "aurora":
        ground = int(0.78 * h)
        draw.rectangle([0, ground, w, h], fill=(5, 6, 8, 235))
        _telegraph_poles(draw, w, h, ground)
    elif effect == "starfield":
        for _ in range(24):
            x, y = int(rng.uniform(0, w)), int(rng.uniform(0, 0.6 * h))
            draw.ellipse([x, y, x + 2, y + 2], fill=(255, 255, 255, 150))

    img_rgba = img.convert("RGBA")
    img_rgba = Image.alpha_composite(img_rgba, overlay)
    return img_rgba.convert("RGB")


def radial_burst(img, strength=1.0):
    w, h = img.size
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for k in range(36):
        angle = k / 36.0 * 2 * np.pi
        draw.line([(w // 2, h // 2),
                   (w // 2 + np.cos(angle) * w, h // 2 + np.sin(angle) * h)],
                  fill=(255, 240, 210, int(70 * strength)), width=3)
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([w // 2 - w * 0.3, h // 2 - w * 0.3, w // 2 + w * 0.3, h // 2 + w * 0.3],
                  fill=(255, 230, 190, int(90 * strength)))
    img_rgba = img.convert("RGBA")
    img_rgba = Image.alpha_composite(img_rgba, glow)
    img_rgba = Image.alpha_composite(img_rgba, overlay)
    return img_rgba.convert("RGB")


def end_card(title, subtitle, cta, width, height, t_fraction):
    img = Image.new("RGB", (width, height), (6, 6, 10))
    draw = ImageDraw.Draw(img)
    fade = min(1.0, t_fraction * 4.0, (1.0 - t_fraction) * 4.0 + 0.15)
    alpha = int(255 * max(0.0, min(1.0, fade)))
    lines = [(0.38, title.upper(), END_CARD_SIZE, (255, 255, 255)),
             (0.52, subtitle, int(END_CARD_SIZE * 0.7), (255, 110, 40)),
             (0.66, cta, int(CAPTION_SIZE * 0.85), (220, 220, 220)),
             (0.86, "AI PRODUCTION STUDIO", int(CAPTION_SIZE * 0.6), (130, 130, 140))]
    for yf, text, size, color in lines:
        draw.text((width // 2, int(yf * height)), text, font=_font(size),
                  fill=color, anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0))
    if alpha < 255:
        img = Image.blend(Image.new("RGB", img.size, (6, 6, 10)), img, alpha / 255.0)
    return img
