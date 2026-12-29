#!/usr/bin/env python3
"""Shows where the menu and button pictures of your own Xbox 360 and PS3 dumps differ.

    python3 compare_ui.py mgr-ui-files.zip --out ~/mgr-work

mgr-ui-files.zip is the file collect_ui.py makes. In the --out folder this writes:

    icons.md      the textures that differ, with their size, format and the places that changed
    icons/*.png   each of them: Xbox 360 on the left, PS3 on the right

The pictures are game art from your discs: use them for your own console, don't publish them. It takes a minute or two
and needs Python 3.8 or newer, nothing else.
"""
import argparse
import array
import functools
import multiprocessing
import os
import re
import struct
import sys
import zipfile
import zlib

# The consoles' numbers for the texture formats that are read, then the bytes of a block and the pixels of its side.
XBOX = {18: "DXT1", 19: "DXT3", 20: "DXT5", 6: "ARGB8"}
PS3 = {0x86: "DXT1", 0x87: "DXT3", 0x88: "DXT5", 0x85: "ARGB8"}
BLOCKS = {"DXT1": (8, 4), "DXT3": (16, 4), "DXT5": (16, 4), "ARGB8": (4, 1)}
XBOX_HEADER, PS3_HEADER = 52, 48

VISIBLE = 16  # of 255: a 4x4 cell whose colors differ by more than this on average has changed
GRAY = 96  # what the pictures show behind transparent places
GAP = 16  # pixels between the two versions
NAMES = {"xbox": "Xbox 360", "ps3": "PS3"}
RESULTS = {"same": "the same", "recompressed": "the same picture, compressed differently", "changed": "changed",
           "size": "another size", "problem": "not read"}


class FormatError(Exception):
    pass


def unpack(data):
    """An archive entry's content. CRILAYLA is an LZ77 stream read from the end backwards, after 256 plain bytes."""
    if data[:8] != b"CRILAYLA":
        return data
    size, packed = struct.unpack_from("<II", data, 8)
    stream, head = data[16:16 + packed][::-1], data[16 + packed:16 + packed + 0x100]
    if len(stream) < packed or len(head) < 0x100:
        raise FormatError("the compressed data ends early")
    out, pool, left, at = bytearray(), 0, 0, 0
    while len(out) < size:
        if left < 64:
            more = stream[at:at + 64]
            at += 64
            pool = (pool & (1 << left) - 1) << 8 * len(more) | int.from_bytes(more, "big")
            left += 8 * len(more)
            if left <= 0:
                raise FormatError("the compressed data ends early")
        left -= 1
        if not pool >> left & 1:
            left -= 8
            if left < 0:
                raise FormatError("the compressed data ends early")
            out.append(pool >> left & 255)
            continue
        left -= 13
        if left < 0:
            raise FormatError("the compressed data ends early")
        distance, length = (pool >> left & 0x1FFF) + 3, 3
        for width in (2, 3, 5, 8):
            left -= width
            if left < 0:
                raise FormatError("the compressed data ends early")
            step = pool >> left & (1 << width) - 1
            length += step
            if step != (1 << width) - 1:
                break
        else:
            while step == 255:
                if left < 8:
                    more = stream[at:at + 64]
                    at += 64
                    if not more:
                        raise FormatError("the compressed data ends early")
                    pool = (pool & (1 << left) - 1) << 8 * len(more) | int.from_bytes(more, "big")
                    left += 8 * len(more)
                left -= 8
                step = pool >> left & 255
                length += step
        start = len(out) - distance
        if start < 0:
            raise FormatError("the compressed data is damaged")
        if distance >= length:
            out += out[start:start + length]
        else:
            out += (out[start:] * (length // distance + 1))[:length]
    return head + bytes(out[:size][::-1])


def dat_files(data):
    """[(name, content)] of a PlatinumGames .dat or .dtt archive of either console."""
    if data[:4] != b"DAT\0" or len(data) < 28:
        raise FormatError(f"not an archive (starts with {data[:4].hex()})")
    count, offsets, _types, names, sizes = struct.unpack_from(">5I", data, 4)
    if max(offsets, sizes) + 4 * count > len(data) or names + 4 > len(data):
        raise FormatError("the archive's tables lie outside it")
    stride, out = struct.unpack_from(">I", data, names)[0], []
    for i in range(count):
        at, size = (struct.unpack_from(">I", data, table + 4 * i)[0] for table in (offsets, sizes))
        name = data[names + 4 + stride * i:names + 4 + stride * (i + 1)].split(b"\0")[0].decode("latin-1")
        if at + size > len(data):
            raise FormatError(f"{name} lies past the end of the archive")
        out.append((name, data[at:at + size]))
    return out


class Texture:
    """The largest picture of one texture: its blocks in reading order and in the PC's byte order."""

    def __init__(self, ident):
        self.ident, self.header, self.problem = ident, "", ""
        self.kind, self.width, self.height, self.mips, self.data = None, 0, 0, 0, b""

    def shape(self, kind, width, height, mips):
        self.kind, self.width, self.height, self.mips = kind, width, height, mips
        self.size, self.side = BLOCKS[kind]
        self.wide, self.high = (-(-n // self.side) for n in (width, height))

    def __str__(self):
        return f"{self.width}x{self.height} {self.kind}, {self.mips} mip{'s' * (self.mips != 1)}"

    def cell(self, x, y):
        """The 16 pixels of a 4x4 cell as red, green, blue, alpha; the colors as far as the alpha shows them."""
        if self.side == 4:
            at = (y * self.wide + x) * self.size
            return _block_pixels(self.kind, self.data[at:at + self.size])
        rows = []
        for row in range(4 * y, 4 * y + 4):  # past an edge, the edge's pixels again
            at = 4 * min(row, self.high - 1) * self.wide
            line = self.data[at + 16 * x:at + min(16 * x + 16, 4 * self.wide)]
            rows.append(line + line[-4:] * (4 - len(line) // 4))
        return _plain_pixels(b"".join(rows))


@functools.lru_cache(1 << 16)
def _plain_pixels(data):
    out = bytearray()
    for i in range(0, 64, 4):
        blue, green, red, alpha = data[i:i + 4]
        out += bytes((red * alpha // 255, green * alpha // 255, blue * alpha // 255, alpha))
    return bytes(out)


@functools.lru_cache(1 << 16)
def _block_pixels(kind, block):
    color = block[-8:]
    first, second, picks = struct.unpack("<HHI", color)
    ends = [((c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31) for c in (first, second)]
    a, b = ends
    if kind == "DXT1" and first <= second:
        colors = [a, b, tuple((p + q) // 2 for p, q in zip(a, b)), None]
    else:
        colors = [a, b, tuple((2 * p + q) // 3 for p, q in zip(a, b)), tuple((p + 2 * q) // 3 for p, q in zip(a, b))]
    if kind == "DXT5":
        p, q, steps = block[0], block[1], int.from_bytes(block[2:8], "little")
        levels = ([p, q] + [((7 - i) * p + i * q) // 7 for i in range(1, 7)] if p > q
                  else [p, q] + [((5 - i) * p + i * q) // 5 for i in range(1, 5)] + [0, 255])
        alphas = [levels[steps >> 3 * i & 7] for i in range(16)]
    elif kind == "DXT3":
        steps = int.from_bytes(block[:8], "little")
        alphas = [(steps >> 4 * i & 15) * 17 for i in range(16)]
    else:
        alphas = [255] * 16
    out = bytearray()
    for i, alpha in enumerate(alphas):
        pixel = colors[picks >> 2 * i & 3]
        if pixel is None:
            out += bytes(4)
        else:
            out += bytes((pixel[0] * alpha // 255, pixel[1] * alpha // 255, pixel[2] * alpha // 255, alpha))
    return bytes(out)


def _swap(data, code):
    """The Xbox 360's byte orders: 1 swaps in 2s, 2 in 4s, 3 swaps the halves of each 4."""
    for letter in {0: "", 1: "H", 2: "I", 3: "IH"}[code]:
        values = array.array(letter)
        values.frombytes(data)
        values.byteswap()
        data = values.tobytes()
    return data


@functools.lru_cache(None)
def _tile(size):
    """Where the Xbox 360 keeps the 32x32 blocks of a tile, row by row."""
    shift, out = {4: 2, 8: 3, 16: 4}[size], []
    for y in range(32):
        for x in range(32):
            near = ((x & 7) + (y << 2 & 0x18)) << shift
            a = 2 * (near & ~15) + (near & 15) + ((y >> 3 & 1) << shift + 6) + ((y & 1) << 4)
            b = (2 * ((x >> 3) + (y >> 2 & 2)) & 6) + (y >> 4)
            out.append(((b & 1) << 11) + ((a >> 6 & 7) << 8) + ((b & 6) << 5) + ((a & ~0x1FF) << 3) + (a & 0x3F))
    return out


def _gather(data, places, size):
    if max(places) + size > len(data):
        raise FormatError("the picture lies past the end of the file")
    return b"".join([data[at:at + size] for at in places])


def tiled_places(t, pitch, left=0, top=0):
    """Where the Xbox 360 keeps each block of a picture, in reading order. 'pitch': blocks from a row to the next."""
    tiles, tile, whole, places = -(-pitch // 32), _tile(t.size), 1024 * t.size, []
    for y in range(top, top + t.high):
        row, base = tile[(y & 31) * 32:(y & 31) * 32 + 32], (y >> 5) * tiles * whole
        places += [base + (x >> 5) * whole + row[x & 31] for x in range(left, left + t.wide)]
    return places


def _read_xbox(t, data, start, info):
    """Microsoft's D3DBaseTexture (52 bytes, in a table of its own or before the pixels), then tiled blocks."""
    at, pixels = (info, start) if info else (start, start + XBOX_HEADER)
    t.header = data[at:at + XBOX_HEADER].hex(" ", 4)
    layout, form, extent, _, levels, more = struct.unpack_from(">6I", data, at + 28)
    if layout & 3 != 2 or more >> 9 & 3 != 1:
        raise FormatError("no 2D texture header where one was expected")
    if form & 63 not in XBOX:
        raise FormatError(f"format {form & 63} is not one this tool reads")
    t.shape(XBOX[form & 63], (extent & 0x1FFF) + 1, (extent >> 13 & 0x1FFF) + 1, (levels >> 6 & 15) + 1)
    pitch, left, top = max((layout >> 22 & 0x1FF) * 32 // t.side, t.wide), 0, 0
    if more >> 11 & 1 and min(t.width, t.height) <= 16:  # shares a tile with its smaller versions, 16 pixels in
        left, top = (16 // t.side, 0) if t.width <= t.height else (0, 16 // t.side)
    if layout >> 31:
        t.data = _gather(data, [pixels + at for at in tiled_places(t, pitch, left, top)], t.size)
    else:
        t.data = _gather(data, [pixels + ((top + y) * pitch + left) * t.size for y in range(t.high)], t.wide * t.size)
    t.data = _swap(t.data, form >> 6 & 3)


def _read_ps3(t, data, start, _info):
    """Sony's .gtf file: 48 bytes of header, then the pixels at a multiple of 128 bytes."""
    t.header = data[start:start + PS3_HEADER].hex(" ", 4)
    offset = struct.unpack_from(">I", data, start + 16)[0]
    form, mips, _kind, _cube, _remap, width, height = struct.unpack_from(">4BI2H", data, start + 24)
    pitch = struct.unpack_from(">I", data, start + 40)[0]
    if form & ~0x60 not in PS3:
        raise FormatError(f"format {form:#x} is not one this tool reads")
    if not 0 < width <= 8192 or not 0 < height <= 8192:
        raise FormatError("no texture header where one was expected")
    t.shape(PS3[form & ~0x60], width, height, mips)
    pixels, row = start + offset & ~0x7F, t.wide * t.size
    if t.kind == "ARGB8" and not form & 0x20:  # x and y interleaved bit by bit, as far as the shorter side goes
        low = min(width, height).bit_length() - 1
        spread = [sum((n >> b & 1) << 2 * b for b in range(low)) for n in range(1 << low)]
        rest, mask = 2 * low, (1 << low) - 1
        t.data = _gather(data, [pixels + 4 * (spread[x & mask] | spread[y & mask] << 1 | (x >> low | y >> low) << rest)
                                for y in range(height) for x in range(width)], 4)
    else:
        step = pitch if form & 0x20 and pitch else row
        t.data = _gather(data, [pixels + y * step for y in range(t.high)], row)
    if t.kind == "ARGB8":
        t.data = _swap(t.data, 2)


def wtb_textures(data, label):
    """The textures of a .wtb of the console 'label'. One that can't be read says why in its 'problem'."""
    if data[:4] != b"\0BTW" or len(data) < 32:
        raise FormatError(f"not a console's texture file (starts with {data[:4].hex()})")
    _, count, offsets, sizes, _flags, idents, infos = struct.unpack_from(">7I", data, 4)
    if max(offsets, sizes, idents) + 4 * count > len(data):
        raise FormatError("the texture file's tables lie outside it")
    out = []
    for i in range(count):
        t = Texture(struct.unpack_from(">I", data, idents + 4 * i)[0] if idents else i)
        start, size = (struct.unpack_from(">I", data, table + 4 * i)[0] for table in (offsets, sizes))
        try:
            if not size:
                raise FormatError("empty")
            if label == "xbox":
                _read_xbox(t, data, start, infos and infos + XBOX_HEADER * i)
            else:
                _read_ps3(t, data, start, 0)
        except (FormatError, struct.error) as e:
            t.problem, t.data = str(e), b""
        out.append(t)
    return out


def difference(a, b):
    """A key of RESULTS, and the changed places as (left, top, right, bottom) in pixels, the largest first."""
    if a.problem or b.problem:
        return "problem", []
    if (a.width, a.height) != (b.width, b.height):
        return "size", []
    if a.kind == b.kind and a.data == b.data:
        return "same", []
    alike, changed = a.kind == b.kind and a.side == 4, set()
    for y in range(-(-a.height // 4)):
        for x in range(-(-a.width // 4)):
            if alike:
                at = (y * a.wide + x) * a.size
                if a.data[at:at + a.size] == b.data[at:at + a.size]:
                    continue
            if sum(abs(p - q) for p, q in zip(a.cell(x, y), b.cell(x, y))) > 64 * VISIBLE:
                changed.add((x, y))
    if not changed:
        return "recompressed", []
    # Cells that are close to each other make one place: squares of 4x4 cells that touch.
    squares, places = {}, []
    for x, y in changed:
        squares.setdefault((x >> 2, y >> 2), []).append((x, y))
    while squares:
        queue, cells = [next(iter(squares))], []
        while queue:
            square = queue.pop()
            if square in squares:
                cells += squares.pop(square)
                queue += [(square[0] + i, square[1] + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
        xs, ys = [x for x, _ in cells], [y for _, y in cells]
        places.append((4 * min(xs), 4 * min(ys), min(4 * max(xs) + 4, a.width), min(4 * max(ys) + 4, a.height)))
    return "changed", sorted(places, key=lambda p: ((p[0] - p[2]) * (p[3] - p[1]), p))


@functools.lru_cache(1 << 16)
def _on_gray(cell):
    shown = bytearray()
    for i in range(0, 64, 4):
        behind = GRAY * (255 - cell[i + 3]) // 255
        shown += bytes((cell[i] + behind, cell[i + 1] + behind, cell[i + 2] + behind))
    return tuple(bytes(shown[12 * row:12 * row + 12]) for row in range(4))


def picture(a, b, places):
    """Both textures side by side as a PNG file: all of them, or the surroundings of the places that changed."""
    boxes = []
    for t in (a, b):
        left, top, right, bottom = 0, 0, t.width, t.height
        if places:
            left, top = max(min(p[0] for p in places) - 32, 0), max(min(p[1] for p in places) - 32, 0)
            right, bottom = min(max(p[2] for p in places) + 32, right), min(max(p[3] for p in places) + 32, bottom)
        boxes.append((left // 4, top // 4, -(-right // 4), -(-bottom // 4)))
    rows = [b""] * (4 * max(bottom - top for _, top, _, bottom in boxes))
    for t, (left, top, right, bottom) in zip((a, b), boxes):
        for y in range(len(rows) // 4):
            cells = ([_on_gray(t.cell(x, top + y)) for x in range(left, right)] if top + y < bottom
                     else [_on_gray(bytes(64))] * (right - left))
            for i in range(4):
                rows[4 * y + i] += b"".join([cell[i] for cell in cells])
                if t is a:
                    rows[4 * y + i] += b"\xFF\x00\xFF" * GAP
    width = len(rows[0]) // 3

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, len(rows), 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + row for row in rows), 6)) + chunk(b"IEND", b""))


def _contents(source, entry):
    """{name: content} of one entry of the zip: an archive's files, or the entry itself under the name ''."""
    with zipfile.ZipFile(source) as z:
        data = unpack(z.read(entry))
    return dict(dat_files(data)) if data[:4] == b"DAT\0" else {"": data}


def compare_entry(job):
    """What differs in one archive that both versions have."""
    source, name, entries = job
    found = {"textures": [], "files": [], "problems": []}
    try:
        sides = {label: _contents(source, entry) for label, entry in entries.items()}
    except (FormatError, struct.error) as e:
        found["problems"].append(f"{name}: {e}")
        return found
    for inner in sorted(set(sides["xbox"]) | set(sides["ps3"])):
        title = f"{name} > {inner}" if inner else name
        a, b = (sides[label].get(inner) for label in ("xbox", "ps3"))
        if a is None or b is None:
            found["problems"].append(f"{title}: only in the {NAMES['ps3' if a is None else 'xbox']} version")
        elif not inner.lower().endswith(".wtb"):
            found["files"].append((name, inner, a == b, len(a), len(b)))
        else:
            try:
                pair = [wtb_textures(a, "xbox"), wtb_textures(b, "ps3")]
            except (FormatError, struct.error) as e:
                found["problems"].append(f"{title}: {e}")
                continue
            if len(pair[0]) != len(pair[1]):
                found["problems"].append(f"{title}: {len(pair[0])} textures on the Xbox 360, {len(pair[1])} on the PS3")
            for i, (x, p) in enumerate(zip(*pair)):
                result, places = difference(x, p)
                found["textures"].append(dict(
                    name=name, inner=inner, index=i, title=f"{title} #{i}", result=result, places=places, xbox=str(x),
                    ps3="same layout" if str(x) == str(p) else str(p), headers=(x.header, p.header),
                    problems=(x.problem, p.problem), idents=(x.ident, p.ident)))
    return found


def draw_entry(job):
    """The pictures of one archive's textures: [(file name, PNG)]."""
    source, entries, wanted = job
    sides = {label: _contents(source, entry) for label, entry in entries.items()}
    out = []
    for file, inner, index, places in wanted:
        x, p = (wtb_textures(sides[label][inner], label)[index] for label in ("xbox", "ps3"))
        out.append((file, picture(x, p, places)))
    return out


def pairs(names):
    """({name: {"xbox": entry, "ps3": entry}}, [(label, name) of the rest]) from the zip's list of files."""
    sides = {"xbox": {}, "ps3": {}}
    for entry in names:
        match = re.match(r"(xbox|ps3)/.*?\.cpk/(.+)", entry, re.IGNORECASE)
        if match:
            sides[match[1].lower()].setdefault(match[2].lower(), entry)
    both = {name: {label: sides[label].pop(name) for label in sides}
            for name in sorted(set(sides["xbox"]) & set(sides["ps3"]))}
    # The rest by file name alone, in case the two versions keep it in different folders.
    short = {label: {} for label in sides}
    for label, side in sides.items():
        for name in side:
            short[label].setdefault(name.rpartition("/")[2], []).append(name)
    for file in sorted(set(short["xbox"]) & set(short["ps3"])):
        if len(short["xbox"][file]) == len(short["ps3"][file]) == 1:
            both[short["xbox"][file][0]] = {label: sides[label].pop(short[label][file][0]) for label in sides}
    return both, [(label, name) for label, side in sides.items() for name in sorted(side)]


def report(found, alone, files):
    """The text of icons.md. 'files' names the picture of each texture that has one."""
    textures = [t for one in found for t in one["textures"]]
    others = [f for one in found for f in one["files"]]
    changed = [t for t in textures if t["result"] in ("changed", "size")]
    lines = ["# Menu and button pictures: Xbox 360 against PS3", "",
             "The pictures are in the folder `icons`: Xbox 360 on the left, PS3 on the right.", "",
             "| Textures that both versions have | Number |", "|---|---|"]
    lines += [f"| {text} | {sum(t['result'] == key for t in textures)} |" for key, text in RESULTS.items()]
    lines += ["", "## Changed", "", "| Texture | Xbox 360 | PS3 | Places, in pixels | Picture |",
              "|---|---|---|---|---|"]
    for t in changed:
        places = ["({},{})-({},{})".format(*p) for p in t["places"]]
        shown = ", ".join(places[:8]) + (f" and {len(places) - 8} more" if len(places) > 8 else "")
        lines.append(f"| {t['title']} | {t['xbox']} | {t['ps3']} | {shown or '-'} | {files.get(t['title'], '-')} |")
    core = [f"- {name} > {inner}: {'the same' if same else 'different'} ({x} / {p} bytes)" if inner else
            f"- {name}: {'the same' if same else 'different'} ({x} / {p} bytes)"
            for name, inner, same, x, p in others if not same or "ui_core" in name]
    lines += ["", "## Other files in these archives", "",
              f"{sum(f[2] for f in others)} of {len(others)} are the same. `.uvd` and `.uid` files say where each "
              "picture lies in its texture and where it goes. `ui_core` and those that differ:", ""] + core[:200]
    lines += ["", "## Not read, or in one version only", ""]
    lines += [f"- {p}" for one in found for p in one["problems"]]
    lines += [f"- {name}: only in the {NAMES[label]} version" for label, name in alone]
    for t in textures:
        for label, problem, header in zip(NAMES, t["problems"], t["headers"]):
            if problem and problem != "empty":
                lines.append(f"- {t['title']}, {NAMES[label]}: {problem}. Header: `{header}`")
    lines += ["", "## Texture headers", ""]
    for t in [t for t in textures if "ui_core" in t["name"]][:4] or textures[:4]:
        lines += [f"- {t['title']}, {NAMES[label]}: `{header}` (id {ident:08x})"
                  for label, header, ident in zip(NAMES, t["headers"], t["idents"])]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("zip", help="the mgr-ui-files.zip that collect_ui.py wrote")
    ap.add_argument("--out", default=".", help="folder for icons.md and icons/ (default: this one)")
    ap.add_argument("--max-pictures", type=int, default=80)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="processes (default: one per CPU thread)")
    a = ap.parse_args(argv)
    try:
        with zipfile.ZipFile(a.zip) as z:
            sizes = {i.filename: i.file_size for i in z.infolist()}
    except (OSError, zipfile.BadZipFile) as e:
        sys.exit(f"can't open {a.zip} ({e}): make it with collect_ui.py")
    both, alone = pairs(sizes)
    if not both:
        sys.exit(f"{a.zip} holds nothing that both versions have: make it with collect_ui.py")
    # The largest first, so that no process is left alone with one at the end.
    jobs = sorted(((a.zip, name, entries) for name, entries in both.items()),
                  key=lambda job: -sum(sizes[entry] for entry in job[2].values()))
    pool = multiprocessing.Pool(min(a.jobs, len(jobs))) if a.jobs > 1 else None
    run = functools.partial(pool.map, chunksize=1) if pool else lambda call, items: list(map(call, items))
    try:
        results = dict(zip((job[1] for job in jobs), run(compare_entry, jobs)))
        found = [results[name] for name in both]
        files, wanted = {}, {}
        for t in (t for one in found for t in one["textures"] if t["result"] in ("changed", "size")):
            if len(files) == a.max_pictures:
                break
            stems = [re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(os.path.basename(n))[0])
                     for n in (t["name"], t["inner"])]
            files[t["title"]] = f"{len(files) + 1:02}-{stems[0]}-{stems[1]}-{t['index']}.png"
            wanted.setdefault(t["name"], []).append((files[t["title"]], t["inner"], t["index"], t["places"]))
        folder = os.path.join(a.out, "icons")
        os.makedirs(folder, exist_ok=True)
        for old in os.listdir(folder):  # this tool's own pictures of an earlier run
            if re.fullmatch(r"\d\d+-\w+-\w+-\d+\.png", old):
                os.remove(os.path.join(folder, old))
        for drawn in run(draw_entry, [(a.zip, both[name], items) for name, items in wanted.items()]):
            for file, png in drawn:
                with open(os.path.join(folder, file), "wb") as f:
                    f.write(png)
    finally:
        if pool:
            pool.terminate()
    text = report(found, alone, files)
    with open(os.path.join(a.out, "icons.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print(text.split("\n## ")[0])
    print(f"wrote icons.md and {len(files)} pictures to {os.path.abspath(a.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
