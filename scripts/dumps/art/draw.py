#!/usr/bin/env python3
"""Draws the port's own pictures in the style of the game's: the DualShock 4 for the controller screens, and the touch
pad as a button icon. All of it is drawn here, nothing comes from the game.

    python3 draw.py

writes the .png files next to it, which ps3_icons.py puts in place of the PS3's controller and SELECT. Only needed after
a change here. It needs Chromium (or CHROME=<program>), Pillow, NumPy and the font Inter.
"""
import math
import os
import subprocess
import tempfile

import numpy
from PIL import Image

SHARP = 8  # drawn this many times larger, then averaged
CYAN, GREY = 'fill="#60e1ff" fill-opacity=".72"', 'fill="#fff" fill-opacity=".5"'

# The places on the left half, in pixels of the smaller picture; the right half is its mirror image.
MIDDLE = 163.5
CROSS, STICK = (63, 77.5), (111.5, 122.4)  # the D-pad (and the four buttons), the stick
RING, WELL = 38, 30.5


def ring():
    """The circle around the D-pad, open where the stick's well covers it."""
    dx, dy = STICK[0] - CROSS[0], STICK[1] - CROSS[1]
    apart = math.hypot(dx, dy)
    half = math.acos((apart ** 2 + RING ** 2 - WELL ** 2) / (2 * apart * RING)) + .05
    turns = [math.atan2(dy, dx) + turn for turn in (half, -half)]
    ends = [(CROSS[0] + RING * math.cos(turn), CROSS[1] + RING * math.sin(turn)) for turn in turns]
    return "M{:.2f} {:.2f} A{r} {r} 0 1 1 {:.2f} {:.2f}".format(*ends[0], *ends[1], r=RING)


def pad(other, width, height, view):
    """other: how the D-pad and the four buttons are filled. The shoulder buttons and the sticks are always cyan."""
    body = ("M163.5 26 H100.4 C96.8 26 94.8 24.6 93.6 21.4 C92.4 18 91.8 15.4 91 11.6 C89.8 6.4 86.4 3.6 80.6 2.8 C72 "
            "1.6 60 1.6 51.4 2.8 C45.6 3.6 42.2 6.4 41 11.6 C40.2 16 39.8 21 38.2 26.4 C36 33.4 33.6 38 31 44.2 C26 "
            "55.6 22.6 64.9 20 74.2 C16.6 86 14.4 92.8 12.4 101.1 C8.6 117.3 6 129 4 143.5 C2.6 153.9 1.6 163.2 1.8 "
            "172.5 C2 181.2 2.6 187 4 192.2 C6 200 9.4 206.2 13.4 210.8 C19.4 217.6 26 220.1 34 220.1 C41 220.1 47.6 "
            "216 52 211.2 C58 204.6 63 198 66.4 191.1 C71.6 180.8 78 162.2 82.8 151.2 C84 148.5 86 147.7 88.4 149.1 "
            "C95 153.7 103 156.6 111.5 156.6 C120 156.6 127.6 153.9 134 149.3 C136 148.1 138 147.7 140 147.7 H163.5")
    half = f'''<path class="b" {CYAN} d="M45.6 16.2 C45.2 9.6 46.8 6.2 50.8 5.4 C60 4 72 4 81.2 5.4 C85.2 6.2 86.8 9.6 86.4 16.2 C74 12.8 58 12.8 45.6 16.2 Z"/>
<path class="b" {CYAN} d="M42.4 31.4 C41.6 26 42.6 21.2 47 20 C57 17 75 17 85 20 C89.4 21.2 90.4 26 89.6 31.4 C89.4 32.6 88 33.2 86.8 32.8 C74 28.6 58 28.6 45.2 32.8 C44 33.2 42.6 32.6 42.4 31.4 Z"/>
<path class="t" d="M34.4 42 C43 36.4 54 34.6 66 34.6 C74 34.6 80 35.2 86 36.6"/>
<path class="t" d="{ring()}"/>
<circle class="t" cx="{STICK[0]}" cy="{STICK[1]}" r="{WELL}"/>
<circle class="b" {CYAN} cx="{STICK[0]}" cy="{STICK[1]}" r="20.8"/>
<circle class="d" cx="{STICK[0]}" cy="{STICK[1]}" r="14.8"/>
<path class="t" d="M4.4 176 C14 190.6 38 198 63.4 190.6"/>
<rect class="s" {GREY} x="98.6" y="45" width="8" height="15.6" rx="4"/>'''

    arrow = "M-8.2 -26 a2 2 0 0 1 2 -2 h12.4 a2 2 0 0 1 2 2 v11.4 L1.4 -6.8 a2 2 0 0 1 -2.8 0 L-8.2 -14.6 Z"
    cross = "".join(f'''<g transform="translate({CROSS[0]} {CROSS[1]}) rotate({turn})"><path class="b" {other} d="{arrow}"/>
<path class="t" d="M-2.7 -30.4 L0 -33.4 L2.7 -30.4 Z"/></g>''' for turn in (0, 90, 180, 270))

    signs = ""
    for name, x, y, sign in (("triangle", 0, -21.8, '<path d="M0 -6.4 L6 4.2 H-6 Z"/>'), ("circle", 21.8, 0, '<circle r="5.8"/>'),
                             ("cross", 0, 21.8, '<path d="M-4.9 -4.9 L4.9 4.9 M4.9 -4.9 L-4.9 4.9"/>'),
                             ("square", -21.8, 0, '<rect x="-5.1" y="-5.1" width="10.2" height="10.2"/>')):
        strong = ".5" if other == CYAN else ".2"
        signs += f'''<g transform="translate({2 * MIDDLE - CROSS[0] + x} {CROSS[1] + y})" fill="none" stroke-width="2">
<mask id="{name}"><rect x="-13" y="-13" width="26" height="26" fill="#fff"/><g stroke="#000">{sign}</g></mask>
<circle r="11.4" {other} mask="url(#{name})"/><circle r="11.4" class="b"/>
<g stroke="#fff" stroke-opacity="{strong}">{sign}</g></g>'''

    holes = "".join(f'<circle cx="{MIDDLE + 5.6 * (i - (4 - row) / 2)}" cy="{96.4 + 4.2 * row}" r="1.2"/>'
                    for row in range(3) for i in range(5 - row))
    flip = f'transform="translate({2 * MIDDLE}) scale(-1 1)"'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{view}">
<style>
.o{{fill:none;stroke:#60e1ff;stroke-opacity:.72;stroke-width:3;stroke-linejoin:round}}
.b{{stroke:#fff;stroke-width:1.9;stroke-linejoin:round}} .s{{stroke:#fff;stroke-width:1.4}}
.t{{fill:none;stroke:#fff;stroke-opacity:.72;stroke-width:1;stroke-linecap:round;stroke-linejoin:round}}
.d{{fill:none;stroke:#0b3a44;stroke-opacity:.45;stroke-width:1}}
text{{font-family:Inter;font-weight:600;fill:#fff}}
</style>
<g class="o"><path d="{body}"/><path {flip} d="{body}"/></g>
<g>{half}</g><g {flip}>{half}</g>
<path class="s" fill="#fff" fill-opacity=".2" d="M113 29.6 H214 a1.8 1.8 0 0 1 1.8 1.8 L215 82 a6 6 0 0 1 -6 5.8 H118
a6 6 0 0 1 -6 -5.8 L111.2 31.4 a1.8 1.8 0 0 1 1.8 -1.8 Z"/>
<g fill="#fff" fill-opacity=".72">{holes}</g>
<circle class="t" cx="{MIDDLE}" cy="123.4" r="9.4"/><circle class="t" cx="{MIDDLE}" cy="123.4" r="7.4"/>
<path class="t" d="M150.5 145.4 v-2.6 h26 v2.6"/>
<g font-size="5.4"><text x="108.4" y="42.4" text-anchor="end">SHARE</text><text x="218.6" y="42.4">OPTIONS</text></g>
<g font-size="6.8" text-anchor="middle"><text x="66" y="11.2">L2</text><text x="261" y="11.2">R2</text>
<text x="66" y="25.8">L1</text><text x="261" y="25.8">R1</text></g>
{cross}{signs}
</svg>'''


ICON = '''<svg xmlns="http://www.w3.org/2000/svg" width="44" height="36" viewBox="0 0 44 36">
<g fill="#fff"><text x="21.6" y="14" text-anchor="middle" font-family="Inter" font-weight="500" font-size="9.4" letter-spacing=".35">TOUCH</text>
<path fill-rule="evenodd" d="M8 16 H35.4 a1.2 1.2 0 0 1 1.2 1.3 L35.8 26.4 C35.5 29.4 34 30.6 31.2 30.6 H12.2 C9.4 30.6 7.9 29.4 7.6 26.4 L6.8 17.3 A1.2 1.2 0 0 1 8 16 Z M17.4 20.4 L21.7 25.4 L26 20.4 Z"/></g></svg>'''
PICTURES = {"controller": (pad(CYAN, 328, 224, "0 0 328 224"), 328, 224),
            "controller-options": (pad(GREY, 420, 320, "-26.4 -32.7 381.8 290.9"), 420, 320),
            "touch-pad": (ICON, 44, 36)}


def render(svg, width, height):
    with tempfile.TemporaryDirectory() as t:
        page, shot = os.path.join(t, "page.html"), os.path.join(t, "shot.png")
        svg = svg.replace(f'width="{width}" height="{height}"', f'width="{width * SHARP}" height="{height * SHARP}"', 1)
        with open(page, "w") as f:
            f.write(f'<body style="margin:0">{svg}')
        subprocess.run([os.environ.get("CHROME", "chromium"), "--headless", "--no-sandbox", "--hide-scrollbars",
                        "--default-background-color=00000000", f"--window-size={420 * SHARP},{320 * SHARP}",
                        f"--screenshot={shot}", page], check=True, stderr=subprocess.DEVNULL)
        big = numpy.asarray(Image.open(shot).convert("RGBA")).astype(float)[:height * SHARP, :width * SHARP]
    alpha = big[..., 3:] / 255
    small = numpy.concatenate([big[..., :3] * alpha, alpha], 2).reshape(height, SHARP, width, SHARP, 4).mean((1, 3))
    alpha = small[..., 3:]
    colors = numpy.divide(small[..., :3], alpha, out=numpy.zeros_like(small[..., :3]), where=alpha > 0)
    return Image.fromarray(numpy.concatenate([colors, alpha * 255], 2).round().clip(0, 255).astype("uint8"))


for name, picture in PICTURES.items():
    render(*picture).save(os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".png"), optimize=True)
