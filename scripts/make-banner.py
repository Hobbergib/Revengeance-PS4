#!/usr/bin/env python3
"""The README's banner (docs/images/banner.png, 1600x400): the project's name, cut in two by a blade.

Original art, drawn here: no game artwork or logo.

    python3 scripts/make-banner.py
"""
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
K = 2  # drawn at twice the size, for smooth edges
W, H = 1600 * K, 400 * K
BACK = (0x0B, 0x0C, 0x0F)
WHITE = (0xF2, 0xF4, 0xF7)
RED = (0xE8, 0x2A, 0x2E)
SLOPE = math.tan(math.radians(-2.2))  # the cut, rising to the right
SLIP = 14 * K  # how far each half slides along it
GAP = 4 * K  # and how far they come apart
FONTS = ("/usr/share/fonts/opentype/inter/InterDisplay-Black.otf", "C:/Windows/Fonts/seguibl.ttf",
         "/mnt/c/Windows/Fonts/seguibl.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def cut_y(x):
    return H / 2 + (x - W / 2) * SLOPE


def title():
    """REVENGEANCE PS4 in the middle, as wide as the margins allow"""
    path = next(p for p in FONTS if os.path.exists(p))
    words = (("REVENGEANCE ", WHITE), ("PS4", RED))
    size = 100 * K
    size = int(size * (W - 220 * K) / ImageFont.truetype(path, size).getlength("REVENGEANCE PS4"))
    font = ImageFont.truetype(path, size)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    top, bottom = font.getbbox("E")[1::2]
    x = (W - font.getlength("REVENGEANCE PS4")) / 2
    for word, colour in words:
        d.text((x, (H - top - bottom) / 2), word, font=font, fill=colour)
        x += font.getlength(word)
    return img


def half(img, upper):
    """One side of the cut, moved along it and away from it"""
    mask = Image.new("L", (W, H), 0)
    edge = 0 if upper else H
    ImageDraw.Draw(mask).polygon([(0, edge), (0, cut_y(0)), (W, cut_y(W)), (W, edge)], fill=255)
    part = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    part.paste(img, (0, 0), ImageChops.multiply(mask, img.getchannel("A")))
    side = 1 if upper else -1
    return ImageChops.offset(part, side * SLIP, round(side * (SLIP * SLOPE - GAP)))


def blade():
    """The cut itself: a thin red line, thickest in the middle, with a glow"""
    line = Image.new("RGBA", (W, H), RED + (0,))
    thick = 1.6 * K
    ImageDraw.Draw(line).polygon(
        [(0, cut_y(0) - 1), (W / 2, H / 2 - thick), (W, cut_y(W) - 1),
         (W, cut_y(W) + 1), (W / 2, H / 2 + thick), (0, cut_y(0) + 1)], fill=RED + (255,))
    glow = line.filter(ImageFilter.GaussianBlur(14 * K))
    glow.putalpha(glow.getchannel("A").point(lambda a: min(255, a * 5)))
    return Image.alpha_composite(glow, line)


def main():
    img = Image.new("RGBA", (W, H), BACK + (255,))
    img.alpha_composite(blade())
    name = title()
    img.alpha_composite(half(name, True))
    img.alpha_composite(half(name, False))
    out = os.path.join(ROOT, "docs", "images", "banner.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.convert("RGB").resize((W // K, H // K), Image.LANCZOS).save(out, optimize=True)
    print("wrote docs/images/banner.png")


if __name__ == "__main__":
    main()
