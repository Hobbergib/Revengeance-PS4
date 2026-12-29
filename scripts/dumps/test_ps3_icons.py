#!/usr/bin/env python3
"""Checks cpk_patch.py and ps3_icons.py on made-up dumps: python3 test_ps3_icons.py. No game data needed.

READER=<program of run_mgr_file_changes_test.sh, KEEP=...>: the port's own reader must read the same patched file.
"""
import contextlib
import hashlib
import io
import os
import random
import struct
import subprocess
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect_ui
import compare_ui
import cpk_patch
import ps3_icons
from test_compare_ui import dat, pack, painted, ps3_wtb, xbox_wtb
from test_dumps import cpk, digest, write

pick = random.Random(2)


def noise(size):
    return pick.randbytes(size)


def full_size(content):
    return struct.unpack_from("<I", content, 8)[0] + 0x100 if content[:8] == b"CRILAYLA" else len(content)


def archive(files, **more):
    return cpk(files, full_size=full_size, **more)


def stops(call, *args):
    """The message a tool ends with."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            call(*args)
    except (SystemExit, cpk_patch.PatchError) as e:
        assert e.args and isinstance(e.args[0], str), e.args
        return e.args[0]
    raise AssertionError("no error")


def read_all(path, patch=None):
    """{name: (stored bytes, full size)} of an archive, patched or not."""
    with open(path, "rb") as f:
        if patch:
            f = cpk_patch.Patched(f, patch)
        out = {}
        for name, offset, stored, full in collect_ui.read_index(f, f.seek(0, 2)):
            f.seek(offset)
            out[name] = f.read(stored), full
        return out


def whole(path, patch):
    with open(path, "rb") as f:
        return cpk_patch.Patched(f, patch).read()


def same_as_port(path, patch):
    """With READER: the port's own reader must read the same, and refuse the patch for another file."""
    if not os.environ.get("READER"):
        return
    with open(path + ".rxpatch", "wb") as f:
        f.write(patch)
    assert subprocess.run([os.environ["READER"], path, path + ".rxpatch"], check=True,
                          stdout=subprocess.PIPE).stdout == whole(path, patch)
    assert subprocess.run([os.environ["READER"], path + ".rxpatch", path + ".rxpatch"],
                          stderr=subprocess.PIPE).returncode == 1


def check_cpk_patch(t):
    files = [("ui/a.dat", pack(noise(4000))), ("ui/b.dat", noise(3000)), ("em/c.dat", noise(2048)), ("d.bin", noise(9))]
    for mask in (False, True):
        path = os.path.join(t, "data.cpk")
        original = archive(files, mask=mask, TocCrc=0)
        with open(path, "wb") as f:
            f.write(original)
        new = {"ui/a.dat": noise(5000), "ui/b.dat": noise(10), "d.bin": b""}
        new["em/c.dat"] = new["ui/a.dat"]
        patch = cpk_patch.make_patch(path, dict(list(new.items())[:3]))
        got = read_all(path, patch)
        assert got == {"ui/a.dat": (new["ui/a.dat"], 5000), "ui/b.dat": (new["ui/b.dat"], 10), "d.bin": (b"", 0),
                       "em/c.dat": (files[2][1], 2048)}
        # Everything of the original but the index is as it was, and equal contents are stored once.
        both = whole(path, patch)
        toc = original.index(b"TOC ")
        assert both[:toc] == original[:toc] and len(both) > len(original)
        assert len(cpk_patch.make_patch(path, new)) == len(patch)
        assert len(patch) < 5000 + 10 + 3 * 2048 + 1000
        with open(path, "rb") as f:  # reads of any size at any place
            patched = cpk_patch.Patched(f, patch)
            for _ in range(300):
                at, size = pick.randrange(len(both) + 50), pick.randrange(4000)
                patched.seek(at)
                assert patched.read(size) == both[at:at + size]
        same_as_port(path, patch)
        assert "no ui/none.dat" in stops(cpk_patch.make_patch, path, {"ui/none.dat": b"x"})
        assert "nothing" in stops(cpk_patch.make_patch, path, {})
        with open(path, "rb") as f:
            other = io.BytesIO(original[:-3] + b"xyz")
            assert "another" in stops(cpk_patch.Patched, other, patch)
            assert "another" in stops(cpk_patch.Patched, io.BytesIO(original + b"\0"), patch)
    for mask in (False, True):  # an index with a checksum, as in MGR's data000.cpk: the patched one says it has none
        plain, original = (archive(files, mask=mask, TocCrc=crc, Tvers=77) for crc in (0, 1234))
        with open(path, "wb") as f:
            f.write(original)
        patch = cpk_patch.make_patch(path, {"d.bin": b"x"})
        assert read_all(path, patch) == {**read_all(path), "d.bin": (b"x", 1)}
        with open(path, "rb") as f:
            header = collect_ui.index_place(cpk_patch.Patched(f, patch))[0]
        assert header["TocCrc"] == 0 and header["Tvers"] == 77
        toc = original.index(b"TOC ")
        assert whole(path, patch)[:toc] == plain[:toc] != original[:toc]
        same_as_port(path, patch)


def check_inside():
    assert ps3_icons.inside("/a/b/c", "/a/b") and ps3_icons.inside("/a/b", "/a/b")
    assert not ps3_icons.inside("/a/bc", "/a/b") and not ps3_icons.inside("/a", "/a/b")
    # Windows: folders on two drives have nothing in common, and Python says so with an error.
    real, ps3_icons.os.path.commonpath = os.path.commonpath, lambda paths: (_ for _ in ()).throw(ValueError("drives"))
    try:
        assert not ps3_icons.inside("D:/out", "C:/game")
    finally:
        ps3_icons.os.path.commonpath = real


def check_dat():
    for step in (16, 4096):  # menus' .dat files start at multiples of 16, .dtt files at multiples of 4096
        files = [("a.uid", noise(700)), ("b.uid", noise(1300)), ("c.uvd", b""), ("d.mcd", noise(5000))]
        made = dat(files, step)
        assert ps3_icons.dat_replace(made, {}) == made
        same = noise(1300)
        got = ps3_icons.dat_replace(made, {"b.uid": same})
        assert compare_ui.dat_files(got) == [files[0], ("b.uid", same), files[2], files[3]] and len(got) == len(made)
        for size in (0, 5, 1290, 1310, 9000):
            new = {"b.uid": noise(size), "c.uvd": noise(33)}
            got = ps3_icons.dat_replace(made, new)
            assert compare_ui.dat_files(got) == [(n, new.get(n, c)) for n, c in files], size
            offsets = struct.unpack_from(">4I", got, struct.unpack_from(">I", got, 8)[0])
            assert not any(at % step for at in offsets) and len(got) % 4096 == 0, offsets
            assert got[:32] == made[:32]  # the same tables in the same places


def check_wtb():
    pad = painted("DXT5", 512, 512, ident=0x41)
    icons = painted("DXT5", 128, 1024, ident=0x42)
    text = painted("DXT5", 256, 256, ident=0x43)
    new_pad = painted("DXT5", 512, 256, [(3, 3, 60, 40, (250, 0, 0))], ident=0x41)
    new_icons = painted("DXT5", 512, 512, [(0, 0, 9, 90, (0, 250, 0))], ident=0x42)
    before = xbox_wtb([pad, icons, text])
    got = ps3_icons.wtb_with_ps3(before, ps3_wtb([new_pad, new_icons, text]))
    read = compare_ui.wtb_textures(got, "xbox")
    for t, want in zip(read, (new_pad, new_icons, text)):
        assert not t.problem and t.data == want.blocks, t.problem
        assert (t.width, t.height, t.ident, t.mips) == (want.width, want.height, want.ident, 1)
    # The same file the console's own tools would have made of these pictures.
    assert got == xbox_wtb([new_pad, new_icons, text])
    assert ps3_icons.wtb_with_ps3(before, ps3_wtb([pad, icons, text])) == before
    for other, said in ((ps3_wtb([pad, icons]), "2"), (ps3_wtb([pad, painted("DXT1", 512, 512, ident=0x42), text]), "DXT1"),
                        (ps3_wtb([pad, painted("DXT5", 512, 512, ident=0x99), text]), "99"),
                        (ps3_wtb([pad, painted("DXT5", 512, 512, mips=3, ident=0x42), text]), "mips"),
                        (before, "PS3")):
        message = stops(ps3_icons.wtb_with_ps3, before, other)
        assert said in message, message


def png(width, height, pixels, color=6, way=None):
    """A PNG file of these RGBA pixels. way: how its rows are stored, 0 to 4; None: all five in turns."""
    rows, last = b"", bytes(4 * width)
    for y in range(height):
        row, how = pixels[4 * width * y:4 * width * (y + 1)], y % 5 if way is None else way
        rows += bytes([how])
        for i, value in enumerate(row):
            a, b, c = row[i - 4] if i > 3 else 0, last[i], last[i - 4] if i > 3 else 0
            near = min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2]
            rows += bytes([value - (0, a, b, (a + b) // 2, near)[how] & 255])
        last = row

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    packed = zlib.compress(rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, color, 0, 0, 0))
            + chunk(b"tEXt", b"a\0b") + chunk(b"IDAT", packed[:50]) + chunk(b"IDAT", packed[50:]) + chunk(b"IEND", b""))


def place(texture, x, y, width, height):
    """The stored blocks of a part of a texture."""
    return b"".join(texture[((y // 4 + row) * 128 + x // 4) * 16:][:width * 4] for row in range(height // 4))


def check_art():
    pixels = noise(4 * 20 * 12)
    assert ps3_icons.read_png(png(20, 12, pixels)) == (20, 12, pixels)
    for bad in (png(20, 12, pixels, color=2), b"GIF89a"):
        assert "PNG" in stops(ps3_icons.read_png, bad)

    # What the game sees of a picture: a clear pixel's color doesn't matter, the others are close to the drawing.
    for name in {name for places in ps3_icons.ART.values() for name, *_ in places}:
        width, height, pixels = ps3_icons.read_png(open(os.path.join(ps3_icons.ART_FOLDER, name), "rb").read())
        blocks = ps3_icons.dxt5(width, height, pixels)
        assert width % 4 == height % 4 == 0 and len(blocks) == width * height, name
        off = [0, 0, 0]
        for at in range(0, len(blocks), 16):
            cell = compare_ui._block_pixels("DXT5", blocks[at:at + 16])
            x, y = at // 16 % (width // 4) * 4, at // 16 // (width // 4) * 4
            for i in range(16):
                want = pixels[4 * ((y + i // 4) * width + x + i % 4):][:4]
                off[0] = max(off[0], abs(cell[4 * i + 3] - want[3]))
                off[2] += abs(cell[4 * i + 3] - want[3])
                off[1] += sum(abs(cell[4 * i + k] - want[k] * want[3] // 255) for k in range(3))
        assert off[0] <= 25 and off[1] / (width * height * 3) < 1 and off[2] / (width * height) < .7, (name, off)

    # Two places of one texture get the picture, all around them stays the PS3's.
    old, new = painted("DXT5", 128, 256, ident=0x51), painted("DXT5", 512, 256, [(0, 0, 9, 9, (9, 9, 9))], ident=0x51)
    other = painted("DXT5", 64, 64, ident=0x52)
    known = {xy: zlib.crc32(place(new.blocks, *xy, 20, 12)) for xy in ((40, 60), (100, 8))}
    shipped = ps3_icons.ART, ps3_icons.ART_FOLDER
    with tempfile.TemporaryDirectory() as t:
        write(t, {"own.png": png(20, 12, pixels)})
        try:
            ps3_icons.ART_FOLDER = t
            ps3_icons.ART = {0x51: [("own.png", *xy, crc) for xy, crc in known.items()]}
            notes = []
            got = ps3_icons.wtb_with_ps3(xbox_wtb([old, other]), ps3_wtb([new, other]), notes)
            read, kept = (x.data for x in compare_ui.wtb_textures(got, "xbox"))
            want = bytearray(new.blocks)
            for x, y in known:
                for row in range(3):
                    at = ((y // 4 + row) * 128 + x // 4) * 16
                    want[at:at + 80] = ps3_icons.dxt5(20, 12, pixels)[80 * row:80 * row + 80]
            assert read == want and kept == other.blocks and not notes, notes
            # Another picture than the one it was drawn for: that one stays, and the tool says so.
            ps3_icons.ART[0x51][0] = ("own.png", 40, 60, known[40, 60] ^ 1)
            got = ps3_icons.wtb_with_ps3(xbox_wtb([old, other]), ps3_wtb([new, other]), notes)
            read = compare_ui.wtb_textures(got, "xbox")[0].data
            assert place(read, 40, 60, 20, 12) == place(new.blocks, 40, 60, 20, 12)
            assert place(read, 100, 8, 20, 12) == ps3_icons.dxt5(20, 12, pixels)
            assert len(notes) == 1 and "own.png" in notes[0], notes
        finally:
            ps3_icons.ART, ps3_icons.ART_FOLDER = shipped


def alphas(blocks, width):
    """The rows of a picture's alphas."""
    cells = [compare_ui._block_pixels("DXT5", blocks[at:at + 16])[3::4] for at in range(0, len(blocks), 16)]
    return [b"".join(cell[4 * y:4 * y + 4] for cell in cells[at:at + width // 4])
            for at in range(0, len(cells), width // 4) for y in range(4)]


def check_touch_ups():
    # A white icon of 26x31 pixels in the middle of a texture, soft and uneven everywhere.
    soft = [bytes(random.choice((0, 0, 63, 189, 255, 255)) if x < 26 and y < 31 else 0 for x in range(28))
            for y in range(32)]
    icon = ps3_icons.dxt5(28, 32, b"".join(bytes((255, 255, 255, alpha)) for row in soft for alpha in row))
    assert alphas(icon, 28) == soft  # soft pixels stay exactly as soft
    old, new = painted("DXT5", 128, 256, ident=0x51), painted("DXT5", 512, 256, [(0, 0, 9, 9, (9, 9, 9))], ident=0x51)
    blocks = bytearray(new.blocks)
    for row in range(8):
        at = ((60 // 4 + row) * 128 + 40 // 4) * 16
        blocks[at:at + 112] = icon[112 * row:112 * row + 112]
    new.blocks = bytes(blocks)
    was, crc = [row[:26] for row in alphas(icon, 28)][:31], zlib.crc32(icon)
    shipped = ps3_icons.TOUCH_UPS
    for how, want in ((ps3_icons.left_on_right, [row[:13] + row[:13][::-1] for row in was]),
                      (ps3_icons.letter_up, was[:3] + was[4:13] + [bytes(26)] + was[13:])):
        try:
            for known in (True, False):
                notes, ps3_icons.TOUCH_UPS = [], {0x51: [(40, 60, 26, 31, crc if known else crc ^ 1, how)]}
                got = ps3_icons.wtb_with_ps3(xbox_wtb([old]), ps3_wtb([new]), notes)
                read = compare_ui.wtb_textures(got, "xbox")[0].data
                if not known:  # another icon than the one with the flaw stays, and the tool says so
                    assert read == new.blocks and len(notes) == 1 and "40, 60" in notes[0], notes
                    continue
                got = place(read, 40, 60, 28, 32)
                off = [abs(a - b) for x, y in zip(alphas(got, 28), want) for a, b in zip(x, y)]
                assert max(off) == 0 and not notes, (how, max(off))
                assert all(not any(row[26:]) for row in alphas(got, 28)) and not any(alphas(got, 28)[31])
                # Everything around it is the PS3's, and so is every block of it that didn't have to change.
                rest = bytearray(read)
                for row in range(8):
                    at = ((60 // 4 + row) * 128 + 40 // 4) * 16
                    rest[at:at + 112] = icon[112 * row:112 * row + 112]
                assert rest == new.blocks
                if how is ps3_icons.letter_up:
                    assert got[4 * 112:] == icon[4 * 112:]
        finally:
            ps3_icons.TOUCH_UPS = shipped


def dumps(t, languages=("", "_de"), ps3_languages=None, **more):
    """An Xbox 360 and a PS3 dump: another icon sheet, other places for it, a longer and a shorter layout."""
    xbox, ps3 = [("em/em0010.dat", noise(5000))], [("em/em0010.dat", noise(6000))]
    want = {}
    for language in languages:
        old, new = painted("DXT5", 128, 256, ident=5), painted("DXT5", 256, 256, [(0, 0, 9, 9, (9, 9, 9))], ident=5)
        text, common = painted("DXT5", 128, 128, ident=6), [("mess.mcd", noise(500))]
        name = f"ui/ui_core{language}"
        xbox += [(name + ".dat", pack(dat([("1.uid", b"\1" * 900), ("core.uvd", b"x" * 64)] + common, 16))),
                 (name + ".dtt", pack(dat([("core.wtb", xbox_wtb([old])), ("mess.wtb", xbox_wtb([text]))])))]
        layout = [("1.uid", b"\2" * (950 if language else 800)), ("core.uvd", b"p" * 64)] + common
        if ps3_languages is None or language in ps3_languages:
            ps3 += [(name + ".dat", pack(dat(layout, 16))),
                    (name + ".dtt", pack(dat([("core.wtb", ps3_wtb([new])), ("mess.wtb", ps3_wtb([text]))])))]
        want[name] = layout, new, text
    xbox += [("ui/ui_hud.dtt", pack(dat([("hud.wtb", xbox_wtb([text]))])))]
    ps3 += [("ui/ui_hud.dtt", pack(dat([("hud.wtb", ps3_wtb([painted("DXT5", 64, 64)]))])))]
    folders = [os.path.join(t, n) for n in ("Xbox 360", "PS3 jb")]
    write(folders[0], {"default.xex": b"XEX2", "media/data000.cpk": archive(xbox, **more),
                       "media/data001.cpk": archive([("ui/other.bin", b"1")]), "media/broken.cpk": b"nothing"})
    write(folders[1], {"PS3_GAME/USRDIR/data/data000.cpk": archive(ps3, mask=True)})
    return folders, want


def run(folders, out):
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        assert ps3_icons.main(["--xbox", folders[0], "--ps3", folders[1], "--out", out, "--jobs", "1"]) == 0
    return said.getvalue()


def check_tool(t, **more):
    folders, want = dumps(t, **more)
    before = digest(t)
    out = os.path.join(t, "patches")
    said = run(folders, out)
    assert {p: h for p, h in digest(t).items() if not p.startswith(out)} == before
    assert [os.path.relpath(p, out) for p in digest(out)] == ["media/data000.cpk.rxpatch"], said
    assert "ui_core_de" in said and "don't publish" in said, said
    game = os.path.join(folders[0], "media/data000.cpk")
    patch = open(os.path.join(out, "media/data000.cpk.rxpatch"), "rb").read()
    old, new = read_all(game), read_all(game, patch)
    for name, (stored, full) in new.items():
        base, _, kind = name.rpartition(".")
        if base not in want:
            assert (stored, full) == old[name], name
            continue
        assert len(stored) == full and stored[:4] == b"DAT\0", name  # stored as it is, not compressed
        files = dict(compare_ui.dat_files(stored))
        layout, icons, text = want[base]
        if kind == "dat":
            assert files == dict(layout)
        else:
            assert compare_ui.wtb_textures(files["core.wtb"], "xbox")[0].data == icons.blocks
            assert files["mess.wtb"] == xbox_wtb([text])
    run(folders, out)  # again over the old one, with the same result
    assert open(os.path.join(out, "media/data000.cpk.rxpatch"), "rb").read() == patch


def check_unusual_dumps():
    with tempfile.TemporaryDirectory() as t:
        folders, _ = dumps(t, languages=("", "_de", "_pt"), ps3_languages=("", "_pt"))
        said = run(folders, os.path.join(t, "out"))
        assert "ui_core_de" in said and "stays" in said.split("ui_core_de")[1].split("\n")[0], said
        game = os.path.join(folders[0], "media/data000.cpk")
        patch = open(os.path.join(t, "out/media/data000.cpk.rxpatch"), "rb").read()
        old, new = read_all(game), read_all(game, patch)
        assert {n for n in old if old[n] != new[n]} == {f"ui/ui_core{x}" for x in (".dat", ".dtt", "_pt.dat", "_pt.dtt")}
        assert "default.xex" in stops(run, folders[::-1], os.path.join(t, "out"))
        assert "PS3" in stops(run, [folders[0], folders[0]], os.path.join(t, "out"))
        empty = os.path.join(t, "empty")
        os.makedirs(empty)
        assert "ui_core" in stops(run, [folders[0], empty], os.path.join(t, "out"))
        assert "not a folder" in stops(run, [folders[0], empty + "x"], os.path.join(t, "out"))
        assert "dump" in stops(run, folders, folders[0])  # never writes into the game
        assert "dump" in stops(run, folders, os.path.join(folders[1], "PS3_GAME"))


def main():
    with tempfile.TemporaryDirectory() as t:
        check_cpk_patch(t)
    check_inside()
    check_dat()
    check_wtb()
    check_art()
    check_touch_ups()
    for more in {}, {"TocCrc": 77}:
        with tempfile.TemporaryDirectory() as t:
            check_tool(t, **more)
    check_unusual_dumps()
    print("ok")


if __name__ == "__main__":
    main()
