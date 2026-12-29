#!/usr/bin/env python3
"""Makes PlayStation button icons ready for the port, from your own Metal Gear Rising dumps.

    python3 ps3_icons.py --xbox ~/mgr-build/game --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/patches

Give it the two EXTRACTED game folders (not .iso files). It reads them and changes nothing in them. In the --out folder
it writes media/data000.cpk.rxpatch: the menus that show buttons, with the PS3's pictures and layouts, as they are on the
PS3's disc but for a touch-up of five icons. Only what the PS4's controller doesn't have is this project's own (art/):
a DualShock 4 in place of the PS3's controller, and the touch pad in place of SELECT. scripts/build-mgr.sh pkg puts
that folder into the package.

The file is game art from your discs: use it for your own console, don't publish it, nor a package with it. It takes a
minute or two and needs Python 3.8 or newer, nothing else.
"""
import argparse
import functools
import multiprocessing
import os
import re
import struct
import sys
import zlib

import collect_ui
import compare_ui
import cpk_patch

# The menus with button icons or a picture of the controller, in every language: two archives each, one with the
# layouts (.uid) and the icons' places (.uvd), one with the pictures (.wtb).
MENUS = re.compile(r"(?:^|/)(ui_(?:core|option|manual)(?:_[a-z]+)?)\.(dat|dtt)$", re.IGNORECASE)
LAYOUTS = (".uid", ".uvd")

# This project's own pictures, by the texture's number: the file, its place in pixels (whole 4x4 blocks), and the CRC-32
# of the PS3's blocks there. With any other picture in that place, the PS3's stays.
ART = {0x0DCD0E51: [("controller.png", 0, 0, 0xCE4C652B)],
       0x482B024D: [("controller.png", 0, 0, 0xCE4C652B)],
       0x57266787: [("controller-options.png", 0, 0, 0x3C356DCC)],
       0x79C096FA: [("touch-pad.png", 192, 204, 0xFCE5A328), ("touch-pad.png", 56, 256, 0xFCE5A328)]}
ART_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "art")


def left_on_right(rows):
    """The left half also on the right, mirrored."""
    return [row[:(len(row) + 1) // 2] + row[:len(row) // 2][::-1] for row in rows]


def letter_up(rows):
    """The letter above a stick, in rows 4 to 12, one row higher."""
    return rows[:3] + rows[4:13] + [[bytes(4)] * len(rows[0])] + rows[13:]


# Five of the PS3's 61 button icons are a little off. Their own pixels put that right: the icon's place and size, the
# CRC-32 of its blocks, and what to do. The other icons stay as they are.
TOUCH_UPS = {0x79C096FA: [(236, 204, 28, 29, 0x93C32475, left_on_right),  # the triangle's base is too far right
                          (224, 416, 29, 30, 0x52CD5108, left_on_right),
                          (256, 64, 28, 29, 0x0A3C2F9C, left_on_right),   # the square's sides differ
                          (192, 240, 38, 30, 0x89AC10E5, letter_up),      # no gap between the letter and the stick
                          (208, 0, 38, 30, 0x50FA679B, letter_up)]}


class NotAsExpected(cpk_patch.PatchError):
    pass


def dat_replace(archive, new):
    """A .dat or .dtt archive with the contents 'new' ({name: bytes}) in place of its own."""
    count, offsets, _types, _names, sizes = struct.unpack_from(">5I", archive, 4)
    files = compare_ui.dat_files(archive)
    if not count:
        return archive
    starts = struct.unpack_from(f">{count}I", archive, offsets)
    step = 0x1000 if not any(at % 0x1000 for at in starts) else 16
    out = bytearray(archive[:min(starts)])
    for i, (name, content) in enumerate(files):
        content = new.get(name, content)
        out += bytes(-len(out) % step)
        struct.pack_into(">I", out, offsets + 4 * i, len(out))
        struct.pack_into(">I", out, sizes + 4 * i, len(content))
        out += content
    return bytes(out) + bytes(-len(out) % 0x1000)


def read_png(data):
    """(width, height, pixels) of a PNG file with 8 bits each of red, green, blue and alpha."""
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[24:29] != b"\x08\x06\0\0\0":
        raise NotAsExpected("a picture of art/ is not a plain PNG file with 8-bit RGBA colors")
    width, height = struct.unpack_from(">II", data, 16)
    at, packed = 8, b""
    while at < len(data):
        size, kind = struct.unpack_from(">I4s", data, at)
        packed += data[at + 8:at + 8 + size] if kind == b"IDAT" else b""
        at += size + 12
    stored, pixels, line = zlib.decompress(packed), bytearray(), 4 * width
    last = bytes(line)
    for start in range(0, height * (line + 1), line + 1):
        way, row = stored[start], bytearray(stored[start + 1:start + 1 + line])
        for i in range(line):
            a, b, c = row[i - 4] if i > 3 else 0, last[i], last[i - 4] if i > 3 else 0
            if way == 4:
                near = min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2]
            else:
                near = (0, a, b, (a + b) // 2)[way]
            row[i] = row[i] + near & 255
        pixels += row
        last = row
    return width, height, bytes(pixels)


def _soft(alphas):
    """The alpha half of a DXT5 block: 8 steps from its highest to its lowest, or 0, 255 and 6 steps between the others,
    whichever is closer."""
    between = [a for a in alphas if 0 < a < 255] or [0]
    tries = []
    for p, q in ((max(alphas), min(alphas)), (min(between), max(between))):
        steps = ([p, q] + [((7 - i) * p + i * q) // 7 for i in range(1, 7)] if p > q
                 else [p, q] + [((5 - i) * p + i * q) // 5 for i in range(1, 5)] + [0, 255])
        picks = [min(range(8), key=lambda i: abs(steps[i] - a)) for a in alphas]
        tries.append((sum((steps[i] - a) ** 2 for i, a in zip(picks, alphas)),
                      bytes((p, q)) + sum(pick << 3 * i for i, pick in enumerate(picks)).to_bytes(6, "little")))
    return min(tries)[1]


def dxt5(width, height, pixels):
    """RGBA pixels as DXT5 blocks in the PC's byte order. Clear pixels don't count for the colors."""
    out = bytearray()
    for y in range(0, height, 4):
        for x in range(0, width, 4):
            cell = [pixels[4 * (width * (y + i // 4) + x + i % 4):][:4] for i in range(16)]
            seen = [p for p in cell if p[3]]
            if not seen:
                out += bytes(16)
                continue
            middle = [sum(p[k] * p[3] for p in seen) / sum(p[3] for p in seen) for k in range(3)]
            one = max(seen, key=lambda p: sum((p[k] - middle[k]) ** 2 for k in range(3)) * p[3])
            two = max(seen, key=lambda p: sum((p[k] - one[k]) ** 2 for k in range(3)) * p[3])
            ends = [round(p[0] * 31 / 255) << 11 | round(p[1] * 63 / 255) << 5 | round(p[2] * 31 / 255)
                    for p in (one, two)]
            span = [q - p for p, q in zip(one[:3], two[:3])]
            length, picks = sum(d * d for d in span), 0
            for i, p in enumerate(cell):
                along = sum((p[k] - one[k]) * span[k] for k in range(3)) / length if length and p[3] else 0
                picks |= (0, 2, 3, 1)[round(3 * min(max(along, 0), 1))] << 2 * i
            out += _soft([p[3] for p in cell]) + struct.pack("<HHI", *ends, picks)
    return bytes(out)


@functools.lru_cache(None)
def art(path):
    with open(path, "rb") as f:
        width, height, pixels = read_png(f.read())
    return width, height, dxt5(width, height, pixels)


def touched_up(width, height, blocks, change):
    """An icon's blocks after a change of its rows of pixels. Blocks that look the same stay the same."""
    wide, cells = -(-width // 4), []
    for at in range(0, len(blocks), 16):
        cell = compare_ui._block_pixels("DXT5", blocks[at:at + 16])  # its colors are already multiplied by the alpha
        cells.append([bytes(min(255, -(-c * 255 // max(1, p[3]))) for c in p[:3]) + p[3:]
                      for p in (cell[i:i + 4] for i in range(0, 64, 4))])
    old = [[cells[y // 4 * wide + x // 4][y % 4 * 4 + x % 4] for x in range(4 * wide)]
           for y in range(len(cells) // wide * 4)]
    new = [row + rest[width:] for row, rest in zip(change([row[:width] for row in old[:height]]), old)] + old[height:]
    out = bytearray(blocks)
    for i in range(len(cells)):
        x, y = i % wide * 4, i // wide * 4
        if any(new[y + k][x:x + 4] != old[y + k][x:x + 4] for k in range(4)):
            out[16 * i:16 * i + 16] = dxt5(4, 4, b"".join(b"".join(new[y + k][x:x + 4]) for k in range(4)))
    return bytes(out)


def _change(texture, x, y, width, height, crc, change):
    """Changes the blocks of a place, if they are the ones with this CRC-32. change: makes the new blocks of the old."""
    if texture.problem or texture.kind != "DXT5" or x + width > texture.width or y + height > texture.height:
        return False
    line = -(-width // 4) * 16
    rows = [((y // 4 + row) * texture.wide + x // 4) * 16 for row in range(-(-height // 4))]
    old = b"".join(texture.data[at:at + line] for at in rows)
    if zlib.crc32(old) != crc:
        return False
    data, new = bytearray(texture.data), change(old)
    for row, at in enumerate(rows):
        data[at:at + line] = new[line * row:line * (row + 1)]
    texture.data = bytes(data)
    return True


def draw_art(texture):
    """Puts this project's pictures and touch-ups into a texture of the PS3. Returns a note for each one that doesn't
    belong there."""
    notes = []
    for x, y, width, height, crc, how in TOUCH_UPS.get(texture.ident, ()):
        if not _change(texture, x, y, width, height, crc, lambda old: touched_up(width, height, old, how)):
            notes.append(f"the icon at {x}, {y} is not the one with the flaw and stays as it is")
    for name, x, y, crc in ART.get(texture.ident, ()):
        width, height, blocks = art(os.path.join(ART_FOLDER, name))
        if not _change(texture, x, y, width, height, crc, lambda old: blocks):
            notes.append(f"art/{name} is not for this disc's picture, which stays the PS3's")
    return notes


def _to_xbox(old, new):
    """The Xbox 360's header and pixels of the picture 'new', which takes the place of 'old'."""
    header = bytearray(bytes.fromhex(old.header))
    layout, form, _, _, levels, _ = struct.unpack_from(">6I", header, 28)
    if not layout >> 31 or old.mips != 1 or new.mips != 1:
        raise NotAsExpected(f"a picture is stored in a way this tool doesn't write (mips {old.mips} and {new.mips})")
    pitch = -(-new.wide // 32) * 32
    struct.pack_into(">I", header, 28, layout & ~(0x1FF << 22) | pitch * new.side // 32 << 22)
    struct.pack_into(">I", header, 36, new.width - 1 | new.height - 1 << 13)
    data = compare_ui._swap(new.data, form >> 6 & 3)
    pixels = bytearray(pitch * -(-new.high // 32) * 32 * new.size)
    for i, at in enumerate(compare_ui.tiled_places(new, pitch)):
        pixels[at:at + new.size] = data[i * new.size:(i + 1) * new.size]
    return bytes(header), bytes(pixels)


def wtb_with_ps3(xbox, ps3, notes=None):
    """The Xbox 360's texture file with the PS3's pictures, and this project's, where they look different."""
    try:
        ours, theirs = compare_ui.wtb_textures(xbox, "xbox"), compare_ui.wtb_textures(ps3, "ps3")
    except compare_ui.FormatError as e:
        raise NotAsExpected(f"the PS3's or the Xbox 360's textures can't be read: {e}")
    if len(ours) != len(theirs):
        raise NotAsExpected(f"{len(ours)} textures on the Xbox 360 but {len(theirs)} on the PS3")
    for new in theirs:
        said = draw_art(new)
        if notes is not None:
            notes += said
    count, offsets, sizes, _flags, _idents, infos = struct.unpack_from(">6I", xbox, 8)
    out = bytearray(xbox[:struct.unpack_from(">I", xbox, offsets)[0]])
    for i, (old, new) in enumerate(zip(ours, theirs)):
        if old.problem or new.problem:
            raise NotAsExpected(f"texture {i} can't be read (Xbox 360: {old.problem or 'fine'}; PS3: "
                                f"{new.problem or 'fine'})")
        start, size = (struct.unpack_from(">I", xbox, table + 4 * i)[0] for table in (offsets, sizes))
        pixels = xbox[start:start + size]
        if compare_ui.difference(old, new)[0] not in ("same", "recompressed"):
            if old.kind != new.kind or old.ident != new.ident or not infos:
                raise NotAsExpected(f"texture {i} is {old.kind} {old.ident:x} on the Xbox 360 but {new.kind} "
                                    f"{new.ident:x} on the PS3")
            at = infos + compare_ui.XBOX_HEADER * i
            out[at:at + compare_ui.XBOX_HEADER], pixels = _to_xbox(old, new)
        out += bytes(-len(out) % 0x1000)
        struct.pack_into(">I", out, offsets + 4 * i, len(out))
        struct.pack_into(">I", out, sizes + 4 * i, len(pixels))
        out += pixels
    return bytes(out)


def read_entry(place):
    path, offset, size = place
    with open(path, "rb") as f:
        f.seek(offset)
        return compare_ui.unpack(f.read(size))


def convert(job):
    """(menu, {"dat": new archive, "dtt": new archive}, notes) of one menu in one language."""
    menu, places = job
    out, notes = {}, []
    try:
        for kind, sides in places.items():
            ours = read_entry(sides["xbox"])
            theirs, new = dict(compare_ui.dat_files(read_entry(sides["ps3"]))), {}
            for name, content in compare_ui.dat_files(ours):
                other = theirs.get(name)
                if other is None:
                    raise NotAsExpected(f"{name} is not on the PS3")
                if name.lower().endswith(".wtb"):
                    new[name] = wtb_with_ps3(content, other, notes)
                elif name.lower().endswith(LAYOUTS):
                    new[name] = other
                elif content != other:
                    notes.append(f"{name} differs too and stays the Xbox 360's")
            out[kind] = dat_replace(ours, new)
            out[kind + " changed"] = out[kind] != ours
    except (compare_ui.FormatError, cpk_patch.PatchError, struct.error) as e:
        return menu, None, [str(e)]
    return menu, out, notes


def find_menus(root):
    """{menu: {"dat" or "dtt": (archive, name in it, offset, stored size)}} of one dump."""
    found = {}
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        for file in sorted(files):
            if not file.lower().endswith(".cpk"):
                continue
            path = os.path.join(folder, file)
            try:
                entries = collect_ui.read_toc(path)
            except (collect_ui.CpkError, struct.error, KeyError, ValueError, IndexError):
                continue
            for name, offset, stored, _full in entries:
                match = MENUS.search(name)
                if match:
                    found.setdefault(match[1].lower(), {}).setdefault(match[2].lower(), (path, name, offset, stored))
    return {menu: kinds for menu, kinds in found.items() if len(kinds) == 2}


def check(path, patch, new):
    """Reads the archive with its patch as the game will: the new files are there, all others are where they were."""
    before = {name: rest for name, *rest in collect_ui.read_toc(path)}
    with open(path, "rb") as f:
        patched = cpk_patch.Patched(f, patch)
        for name, offset, stored, full in collect_ui.read_index(patched, patched.size):
            if name in new:
                patched.seek(offset)
                if patched.read(stored) != new[name] or full != stored:
                    raise cpk_patch.PatchError(f"{name} did not read back as it was written")
            elif [offset, stored, full] != before.pop(name):
                raise cpk_patch.PatchError(f"{name} would have moved")


def inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:  # on two drives of a Windows PC
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xbox", required=True, help="extracted Xbox 360 game folder (default.xex and media/)")
    ap.add_argument("--ps3", required=True, help="extracted PS3 game folder (the one with PS3_GAME)")
    ap.add_argument("--out", required=True, help="folder for the patch, outside both dumps")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="processes (default: one per CPU thread)")
    a = ap.parse_args(argv)
    for root in (a.xbox, a.ps3):
        if not os.path.isdir(root):
            sys.exit(f"not a folder: {root} (extract the disc image first)")
        if inside(a.out, root):
            sys.exit("--out lies in one of the dumps: choose a folder outside both")
    if not os.path.isfile(os.path.join(a.xbox, "default.xex")):
        sys.exit("--xbox has no default.xex: it needs the Xbox 360's extracted game")
    if os.path.isfile(os.path.join(a.ps3, "default.xex")):
        sys.exit("--ps3 has a default.xex: that is an Xbox 360 game, not the PS3's")
    ours, theirs = find_menus(a.xbox), find_menus(a.ps3)
    for label, found in (("Xbox 360", ours), ("PS3", theirs)):
        if "ui_core" not in found:
            sys.exit(f"no ui_core menu found in the {label} folder: is the whole game in it?")
    jobs = [(menu, {kind: {label: (side[menu][kind][0],) + side[menu][kind][2:]
                           for label, side in (("xbox", ours), ("ps3", theirs))} for kind in ("dat", "dtt")})
            for menu in sorted(set(ours) & set(theirs))]
    for menu in sorted(set(ours) - set(theirs)):
        print(f"  {menu}: not on the PS3, stays as it is")
    if a.jobs > 1:
        with multiprocessing.Pool(min(a.jobs, len(jobs))) as pool:
            results = pool.map(convert, jobs, 1)
    else:
        results = [convert(job) for job in jobs]
    new = {}
    for menu, archives, notes in results:
        if not archives:
            print(f"  {menu}: stays as it is: {notes[0]}")
            continue
        for kind in ("dat", "dtt"):
            if archives[kind + " changed"]:
                path, name = ours[menu][kind][:2]
                new.setdefault(path, {})[name] = archives[kind]
        print(f"  {menu}: the PS3's pictures and layouts" + "".join(f"; {note}" for note in notes))
    if not new:
        sys.exit("nothing to change: no menu of the PS3 could be used")
    try:
        patches = {path: cpk_patch.make_patch(path, files) for path, files in new.items()}
        for path, patch in patches.items():
            check(path, patch, new[path])
    except cpk_patch.PatchError as e:
        sys.exit(str(e))
    for path, patch in patches.items():
        target = os.path.join(a.out, os.path.relpath(path, a.xbox) + cpk_patch.SUFFIX)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target + ".new", "wb") as f:
            f.write(patch)
        os.replace(target + ".new", target)
        print(f"wrote {target} ({len(patch) / 2**20:.1f} MB, {len(new[path])} files, read back and checked)")
    print("It holds art of your game: for your own console, don't publish it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
