#!/usr/bin/env python3
"""Checks compare_ui.py on made-up archives: python3 test_compare_ui.py. No game data needed."""
import contextlib
import hashlib
import io
import os
import random
import struct
import sys
import tempfile
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare_ui

# name: (Xbox 360 format, bytes swapped in groups of, PS3 format, bytes a block, pixels a block's side)
KINDS = {"DXT1": (18, 2, 0x86, 8, 4), "DXT3": (19, 2, 0x87, 16, 4), "DXT5": (20, 2, 0x88, 16, 4),
         "ARGB8": (6, 4, 0x85, 4, 1)}


def pack(data):
    """'data' as a CRILAYLA stream: matches wherever the last three bytes were seen before."""
    head, body = data[:0x100], data[0x100:][::-1]
    bits, seen, at = [], {}, 0
    while at < len(body):
        back, length = at - seen.get(body[at:at + 3], -0x10000), 1
        if at + 3 <= len(body) and 3 <= back <= 0x2002:
            length = 3
            while at + length < len(body) and body[at + length] == body[at + length - back]:
                length += 1
            bits.append(f"1{back - 3:013b}")
            left, widths = length - 3, iter((2, 3, 5, 8))
            while True:
                width = next(widths, 8)
                step = min(left, (1 << width) - 1)
                bits.append(f"{step:0{width}b}")
                left -= step
                if step != (1 << width) - 1:
                    break
        else:
            bits.append(f"0{body[at]:08b}")
        for i in range(at, at + length):
            seen[body[i:i + 3]] = i
        at += length
    text = "".join(bits)
    text += "0" * (-len(text) % 8)
    stream = int("1" + text, 2).to_bytes(len(text) // 8 + 1, "big")[1:][::-1]
    return b"CRILAYLA" + struct.pack("<II", len(body), len(stream)) + stream + head


def dat(files, step=0x1000):
    count, stride = len(files), max(len(n) for n, _ in files) + 1
    offsets = 0x20
    types, names = offsets + 4 * count, offsets + 8 * count
    sizes = names + 4 + stride * count
    sizes += -sizes % 4
    out = bytearray(b"DAT\0" + struct.pack(">6I", count, offsets, types, names, sizes, 0))
    out = out.ljust(sizes + 4 * count, b"\0")
    struct.pack_into(">I", out, names, stride)
    for i, (name, content) in enumerate(files):
        out += b"\0" * (-len(out) % step)
        struct.pack_into(">I", out, offsets + 4 * i, len(out))
        struct.pack_into(">I", out, sizes + 4 * i, len(content))
        out[types + 4 * i:types + 4 * i + 3] = name.rpartition(".")[2].encode()[:3]
        out[names + 4 + stride * i:names + 4 + stride * i + len(name)] = name.encode()
        out += content
    return bytes(out) + b"\0" * (-len(out) % 0x1000)


def tiled_address(x, y, width, size):
    """XGAddress2DTiledOffset of Microsoft's XGraphics, in bytes: written differently from the tool's own."""
    log = {4: 2, 8: 3, 16: 4}[size]
    macro = ((x >> 5) + (y >> 5) * ((width + 31) >> 5)) << (log + 7)
    micro = ((x & 7) + ((y & 6) << 2)) << log
    offset = macro + ((micro & ~15) << 1) + (micro & 15) + ((y & 8) << (3 + log)) + ((y & 1) << 4)
    return (((offset & ~511) << 3) + ((offset & 448) << 2) + (offset & 63) + ((y & 16) << 7)
            + ((((y & 8) >> 2) + (x >> 3) & 3) << 6))


class Picture:
    """A made-up texture: blocks in reading order, in the PC's byte order."""

    def __init__(self, kind, width, height, blocks, mips=1, tiled=True, ident=7):
        self.kind, self.width, self.height, self.mips, self.tiled, self.ident = kind, width, height, mips, tiled, ident
        self.xbox, self.group, self.ps3, self.size, self.side = KINDS[kind]
        self.wide, self.high = (width + self.side - 1) // self.side, (height + self.side - 1) // self.side
        self.blocks = blocks
        assert len(blocks) == self.wide * self.high * self.size

    def block(self, x, y):
        at = (y * self.wide + x) * self.size
        return self.blocks[at:at + self.size]


def solid(kind, red, green, blue, alpha=255):
    color = struct.pack("<H", red >> 3 << 11 | green >> 2 << 5 | blue >> 3) * 2 + bytes(4)
    return {"DXT1": color, "DXT3": bytes([alpha >> 4 | alpha >> 4 << 4]) * 8 + color,
            "DXT5": bytes([alpha, alpha]) + bytes(6) + color, "ARGB8": bytes([blue, green, red, alpha])}[kind]


def painted(kind, width, height, changes=(), **more):
    """Every block another color, but for 'changes': (x0, y0, x1, y1, color) in blocks."""
    size, side = KINDS[kind][3:]
    out = bytearray()
    for y in range((height + side - 1) // side):
        for x in range((width + side - 1) // side):
            color = (x * 8 % 256, y * 8 % 256, (x * 40 + y * 24) % 256)
            for x0, y0, x1, y1, other in changes:
                if x0 <= x < x1 and y0 <= y < y1:
                    color = other
            out += solid(kind, *color)
    return Picture(kind, width, height, bytes(out), **more)


def swapped(data, group):
    return b"".join(data[i:i + group][::-1] for i in range(0, len(data), group))


def xbox_wtb(pictures, table=True):
    count = len(pictures)
    offsets, sizes, flags, ids, infos = (0x20 + 4 * count * i for i in range(5))
    headers, bodies = [], []
    for p in pictures:
        packed = p.mips > 1
        pitch = (p.width + 32 * p.side - 1) // (32 * p.side) * 32  # blocks
        corner = (0, 0)
        if packed and min(p.width, p.height) <= 16:  # it shares a tile with its smaller versions, 16 pixels in
            corner = (16 // p.side, 0) if p.width <= p.height else (0, 16 // p.side)
        rows = (p.high + corner[1] + 31) // 32 * 32
        body = bytearray(pitch * rows * p.size)
        for y in range(p.high):
            for x in range(p.wide):
                to = (tiled_address(x + corner[0], y + corner[1], pitch, p.size) if p.tiled
                      else (y * pitch + x) * p.size)
                body[to:to + p.size] = swapped(p.block(x, y), p.group)
        endian = {2: 1, 4: 2}[p.group]
        fetch = (p.tiled << 31 | pitch * p.side // 32 << 22 | 2, p.xbox | endian << 6,
                 p.width - 1 | p.height - 1 << 13, 0, p.mips - 1 << 6, 1 << 9 | packed << 11)
        headers.append(struct.pack(">13I", 3, 1, 0, 0, 0, 0, 0, *fetch))
        bodies.append(bytes(body))
    out = bytearray(b"\0BTW" + struct.pack(">7I", 1, count, offsets, sizes, flags, ids, infos if table else 0))
    out = out.ljust(infos, b"\0")
    if table:
        out += b"".join(headers)
    for i, p in enumerate(pictures):
        out += b"\0" * (-len(out) % 0x1000)
        body = bodies[i] if table else headers[i] + bodies[i]
        struct.pack_into(">I", out, offsets + 4 * i, len(out))
        struct.pack_into(">I", out, sizes + 4 * i, len(body))
        struct.pack_into(">I", out, flags + 4 * i, 0x20000002)
        struct.pack_into(">I", out, ids + 4 * i, p.ident)
        out += body
    return bytes(out)


def ps3_wtb(pictures, shift=0x50):
    """Each texture is a .gtf file. 'shift': how far off its header is from a multiple of 128."""
    count = len(pictures)
    offsets, sizes, flags, ids = (0x20 + 4 * count * i for i in range(4))
    out = bytearray(b"\0BTW" + struct.pack(">7I", 1, count, offsets, sizes, flags, ids, 0))
    out = out.ljust(ids + 4 * count, b"\0")
    for i, p in enumerate(pictures):
        out += b"\0" * (-len(out) % 0x80 + shift)
        start = len(out)
        body = swapped(p.blocks, 4) if p.kind == "ARGB8" else p.blocks
        linear, pitch = 0, 0
        if p.kind == "ARGB8" and p.tiled:  # the PS3's own order for it: x and y interleaved bit by bit
            mixed, low = bytearray(len(body)), min(p.width, p.height).bit_length() - 1
            for y in range(p.height):
                for x in range(p.width):
                    to = sum((x >> b & 1) << 2 * b | (y >> b & 1) << 2 * b + 1 for b in range(low))
                    to |= (x >> low | y >> low) << 2 * low
                    mixed[4 * to:4 * to + 4] = body[4 * (y * p.width + x):][:4]
            body = bytes(mixed)
        elif not p.tiled:  # rows with a gap after each
            linear, pitch = 0x20, p.wide * p.size + 64
            row = p.wide * p.size
            body = b"".join(body[y * row:(y + 1) * row] + b"\xEE" * 64 for y in range(p.high))
        out += struct.pack(">6I4BI3H2B2I", 0x02020000, len(body), 1, p.ident, 0x80, len(body), p.ps3 | linear, p.mips,
                           2, 0, 0xAAE4, p.width, p.height, 1, 0, 0, pitch, 0)
        out += b"\0" * (((start + 0x80) & ~0x7F) - len(out)) + body
        struct.pack_into(">I", out, offsets + 4 * i, start)
        struct.pack_into(">I", out, sizes + 4 * i, len(out) - start)
        struct.pack_into(">I", out, flags + 4 * i, 0x20000002)
        struct.pack_into(">I", out, ids + 4 * i, p.ident)
    return bytes(out)


def png_rows(path):
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, parts, size = 8, b"", None
    while at < len(data):
        length, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8:at + 8 + length]
        assert zlib.crc32(kind + body) == struct.unpack_from(">I", data, at + 8 + length)[0]
        if kind == b"IHDR":
            size = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            parts += body
        at += 12 + length
    assert size[2:] == (8, 2, 0, 0, 0), size  # 8 bits, red green blue
    raw, row = zlib.decompress(parts), 3 * size[0] + 1
    assert len(raw) == row * size[1] and not any(raw[::row])
    return size[0], size[1], lambda x, y: tuple(raw[y * row + 1 + 3 * x:][:3])


def close(a, b, by=8):
    return all(abs(p - q) <= by for p, q in zip(a, b))


def raises(call, *args):
    try:
        call(*args)
    except compare_ui.FormatError as e:
        return str(e)
    raise AssertionError("no error for damaged data")


def check_unpack():
    pick = random.Random(1)
    noise = bytes(pick.randrange(256) for _ in range(3000))
    for data in (noise, bytes(5000), noise[:300], noise[:256], noise + b"MGR" * 700 + noise[:900] + bytes(77),
                 b"".join(bytes([i % 251]) * (i % 70) for i in range(400)), noise[:0x100] + b"abc" + b"x" * 44):
        assert compare_ui.unpack(pack(data)) == data, len(data)
    assert compare_ui.unpack(b"DAT\0 not packed") == b"DAT\0 not packed"
    whole = pack(noise)
    raises(compare_ui.unpack, whole[:len(whole) // 2])
    raises(compare_ui.unpack, b"CRILAYLA" + struct.pack("<II", 90000, 8) + bytes(8 + 0x100))


def check_archives():
    files = [("core.wtb", b"\0BTW" + bytes(50)), ("core.uvd", b"uv"), ("empty.bin", b"")]
    assert compare_ui.dat_files(dat(files)) == files
    raises(compare_ui.dat_files, dat(files)[:0x1010])
    raises(compare_ui.dat_files, b"WAT\0" + bytes(100))


def check_textures():
    for kind in KINDS:
        for width, height, more in ((128, 256, {}), (64, 32, {}), (128, 64, dict(tiled=False)),
                                    (256, 128, dict(mips=8)), (16, 16, dict(mips=5)), (64, 16, dict(mips=7)),
                                    (8, 32, dict(mips=6))):
            p = painted(kind, width, height, ident=0xABCD, **more)
            for label, made in (("xbox", xbox_wtb([p])), ("xbox", xbox_wtb([p], table=False)),
                                ("ps3", ps3_wtb([p])), ("ps3", ps3_wtb([p], shift=0))):
                got = compare_ui.wtb_textures(made, label)
                assert len(got) == 1 and not got[0].problem, (kind, label, more, got[0].problem)
                t = got[0]
                assert (t.kind, t.width, t.height, t.mips, t.ident) == (kind, width, height, p.mips, 0xABCD), vars(t)
                assert t.data == p.blocks, (kind, label, width, height, more)
    # Sizes that aren't whole blocks or whole tiles.
    odd = painted("DXT5", 150, 70)
    assert compare_ui.wtb_textures(xbox_wtb([odd]), "xbox")[0].data == odd.blocks
    assert compare_ui.wtb_textures(ps3_wtb([odd]), "ps3")[0].data == odd.blocks


def check_unreadable():
    good, bad = painted("DXT5", 64, 64), painted("DXT5", 64, 64)
    bad.xbox = 7
    got = compare_ui.wtb_textures(xbox_wtb([bad, good]), "xbox")
    assert "format 7" in got[0].problem and not got[1].problem and got[1].data == good.blocks
    assert got[0].header.startswith("00000003 00000001"), got[0].header
    cut = compare_ui.wtb_textures(xbox_wtb([good, good])[:-0x2000], "xbox")
    assert not cut[0].problem and "end of the file" in cut[1].problem, cut[1].problem
    raises(compare_ui.wtb_textures, b"PNG" + bytes(90), "xbox")
    raises(compare_ui.wtb_textures, b"\0BTW" + struct.pack(">7I", 1, 9000000, 32, 32, 32, 32, 0), "ps3")


def check_difference():
    def pair(a, b):
        return compare_ui.difference(*(compare_ui.wtb_textures(made, label)[0]
                                       for made, label in ((xbox_wtb([a]), "xbox"), (ps3_wtb([b]), "ps3"))))

    base = painted("DXT5", 256, 512)
    assert pair(base, base) == ("same", [])
    white, black = (255, 255, 255), (0, 0, 0)
    kind, regions = pair(painted("DXT5", 256, 512, [(4, 10, 14, 15, white), (40, 100, 44, 102, white)]),
                         painted("DXT5", 256, 512, [(4, 10, 14, 15, black), (40, 100, 44, 102, black)]))
    assert kind == "changed" and regions == [(16, 40, 56, 60), (160, 400, 176, 408)], regions
    # The same picture that another compressor made is not a change.
    kind, regions = pair(painted("DXT5", 64, 64, [(0, 0, 9, 9, (120, 120, 120))]),
                         painted("DXT5", 64, 64, [(0, 0, 9, 9, (128, 124, 120))]))
    assert (kind, regions) == ("recompressed", []), (kind, regions)
    # Colors nobody sees, under full transparency, neither.
    unseen = [Picture("DXT5", 64, 64, solid("DXT5", *c, alpha=0) * 256) for c in (white, black)]
    assert pair(*unseen)[0] == "recompressed"
    assert pair(painted("DXT5", 64, 64), painted("DXT5", 128, 64))[0] == "size"
    flat = [Picture(k, 60, 30, solid(k, 90, 60, 30, 200) * n) for k, n in (("DXT5", 15 * 8), ("ARGB8", 60 * 30))]
    assert pair(*flat)[0] == pair(*flat[::-1])[0] == "recompressed"  # the same colors in another format


def check_report():
    white, black = (255, 255, 255), (0, 0, 0)
    atlas = [painted("DXT5", 128, 1024, [(0, 0, 32, 250, c)], ident=0x42) for c in (white, black)]
    pad, hud = painted("DXT5", 512, 512, ident=0x41), [painted("DXT5", 1024, 256, [(191, 40, 221, 45, c)])
                                                       for c in (white, black)]
    strange = painted("DXT1", 64, 64)
    strange.xbox = 33
    versions = {
        "xbox/media/data000.cpk/": {
            "ui/ui_core.dtt": pack(dat([("core.wtb", xbox_wtb([pad, atlas[0]]))])),
            "ui/ui_core.dat": pack(dat([("core.uvd", b"places" * 9), ("core.uid", b"one")])),
            "ui/ui_hud.dtt": dat([("hud.wtb", xbox_wtb([hud[0]]))]),
            "ui/ui_odd.dtt": dat([("odd.wtb", xbox_wtb([strange]))]),
            "ui/ui_xbox.dtt": dat([("x.wtb", xbox_wtb([pad]))]),
            "ui/broken.dtt": pack(bytes(3000))[:700],
            "mess_us.dat": b"text",
            "ui/old/ui_moved.dat": b"found by its name",
        },
        "ps3/PS3_GAME/USRDIR/data000.cpk/": {
            "ui/ui_core.dtt": pack(dat([("core.wtb", ps3_wtb([pad, atlas[1]]))])),
            "ui/ui_core.dat": pack(dat([("core.uvd", b"places" * 9), ("core.uid", b"two")])),
            "ui/UI_HUD.dtt": dat([("hud.wtb", ps3_wtb([hud[1]]))]),
            "ui/ui_odd.dtt": dat([("odd.wtb", ps3_wtb([painted("DXT1", 64, 64)]))]),
            "ui/broken.dtt": b"",
            "mess_us.dat": b"other text",
            "ui/ui_moved.dat": b"found by its name",
        }}
    with tempfile.TemporaryDirectory() as t:
        source, out = os.path.join(t, "mgr-ui-files.zip"), os.path.join(t, "out")
        with zipfile.ZipFile(source, "w", zipfile.ZIP_DEFLATED) as z:
            for folder, files in versions.items():
                for name, content in files.items():
                    z.writestr(folder + name, content)
            z.writestr("listing.json", "{}")
        before = hashlib.sha256(open(source, "rb").read()).hexdigest()
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            assert compare_ui.main([source, "--out", out]) == 0
        assert hashlib.sha256(open(source, "rb").read()).hexdigest() == before
        text = open(os.path.join(out, "icons.md"), encoding="utf-8").read()
        assert t not in text, "the report names a folder of the user's"
        lines = {line.split("|")[1].strip(): line for line in text.splitlines() if line.startswith("| ")}
        core, tag = lines["ui/ui_core.dtt > core.wtb #1"], lines["ui/ui_hud.dtt > hud.wtb #0"]
        assert "128x1024 DXT5, 1 mip" in core and "same layout" in core and "(0,0)-(128,1000)" in core, core
        assert "(764,160)-(884,180)" in tag, tag
        assert "ui/ui_core.dtt > core.wtb #0" not in lines  # the same in both
        assert "| the same | 1 |" in text and "| changed | 2 |" in text, text
        assert "ui/ui_odd.dtt > odd.wtb #0" in text and "format 33" in text
        assert "ui/ui_xbox.dtt" in text and "only in the Xbox 360 version" in text
        assert "ui/broken.dtt" in text
        assert "core.uvd: the same" in text and "core.uid: different" in text, text
        assert "mess_us.dat: different" in text and "ui_moved" not in text, text
        assert "81000002 00000054 007fe07f" in text, text  # the button texture's own header
        pictures = sorted(os.listdir(os.path.join(out, "icons")))
        assert len(pictures) == 2 and all(name in text for name in pictures), pictures
        width, height, at = png_rows(os.path.join(out, "icons", pictures[0]))
        assert (width, height) == (128 + 16 + 128, 1024), (width, height)
        assert close(at(5, 5), white) and close(at(128 + 16 + 5, 5), black), (at(5, 5), at(149, 5))
        assert at(5, 1020) == at(128 + 16 + 5, 1020)
        # A small change in a large texture: only its surroundings.
        width, height, at = png_rows(os.path.join(out, "icons", pictures[1]))
        assert width < 600 and height < 100, (width, height)
        # Again into the same folder: no old pictures left behind.
        with contextlib.redirect_stdout(said):
            assert compare_ui.main([source, "--out", out, "--max-pictures", "1", "--jobs", "1"]) == 0
        assert len(os.listdir(os.path.join(out, "icons"))) == 1
        wrong = os.path.join(t, "wrong.zip")
        with zipfile.ZipFile(wrong, "w") as z:
            z.writestr("notes.txt", "nothing")
        for path in (wrong, os.path.join(t, "missing.zip")):
            try:
                compare_ui.main([path, "--out", out])
            except SystemExit as e:
                assert isinstance(e.code, str) and "collect_ui.py" in e.code, e.code
            else:
                raise AssertionError("a wrong file was accepted")


def main():
    for check in (check_unpack, check_archives, check_textures, check_unreadable, check_difference, check_report):
        check()
        print(f"{check.__name__[6:]}: OK")
    print("all OK")


if __name__ == "__main__":
    main()
