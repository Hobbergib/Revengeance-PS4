#!/usr/bin/env python3
"""Takes the picture of the PS3's home screen for the PS4's: while the game starts, behind it on the home screen, and,
if you like, as its icon.

    python3 ps3_pictures.py --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/pictures
    python3 ps3_pictures.py --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/pictures --icon 420,0,1080

Give it your own EXTRACTED game folder; it changes nothing in it. --icon LEFT,TOP,SIZE cuts a square out of the 1920x1080
picture, at least 512 pixels wide. Without it the icon stays the game's cover. scripts/build-mgr.sh pkg puts the
pictures into the package.

They are game art from your disc: use them for your own console, don't publish them, nor a package with them. Needs
Python 3.8 or newer and Pillow (Ubuntu: python3-pil).
"""
import argparse
import os
import sys

from PIL import Image

SIZE, ICON = (1920, 1080), 512  # what the PS4 wants


def find_picture(root):
    """The game's PIC1.PNG: the one beside its PARAM.SFO."""
    for folder, dirs, names in os.walk(root):
        dirs.sort()
        lower = {n.lower(): n for n in names}
        if "param.sfo" in lower and "pic1.png" in lower:
            return os.path.join(folder, lower["pic1.png"])
    sys.exit(f"no PIC1.PNG beside a PARAM.SFO in {root}: is it an extracted PS3 game folder?")


def square(text):
    """The place of LEFT,TOP,SIZE in the picture."""
    try:
        left, top, size = map(int, text.split(","))
    except ValueError:
        sys.exit(f"--icon wants LEFT,TOP,SIZE in pixels, not {text}")
    if size < ICON:
        sys.exit(f"--icon: a square of {size} would have to be enlarged, take {ICON} or more")
    if left < 0 or top < 0 or left + size > SIZE[0] or top + size > SIZE[1]:
        sys.exit(f"--icon: {text} is not inside the {SIZE[0]}x{SIZE[1]} picture")
    return left, top, left + size, top + size


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ps3", required=True, help="extracted PS3 game folder (the one with PS3_GAME)")
    ap.add_argument("--out", required=True, help="folder for the pictures")
    ap.add_argument("--icon", metavar="LEFT,TOP,SIZE", help="also an icon: this square of the picture")
    a = ap.parse_args(argv)
    place = square(a.icon) if a.icon else None
    with Image.open(find_picture(a.ps3)) as source:
        source = source.convert("RGBA")
    # The PS4 takes no transparency; the PS3 shows black there.
    picture = Image.alpha_composite(Image.new("RGBA", source.size, "black"), source).convert("RGB")
    if picture.size != SIZE:
        picture = picture.resize(SIZE, Image.LANCZOS)
    os.makedirs(a.out, exist_ok=True)
    for name in ("pic0.png", "pic1.png"):  # while it starts, and behind it on the home screen
        picture.save(os.path.join(a.out, name))
    icon = os.path.join(a.out, "icon0.png")
    if place:
        cut = picture.crop(place)
        (cut if cut.width == ICON else cut.resize((ICON, ICON), Image.LANCZOS)).save(icon)
    elif os.path.exists(icon):
        os.remove(icon)
    print(f"pictures {'and icon ' if place else ''}for the package in {os.path.abspath(a.out)}: for your own console "
          "only, don't publish them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
