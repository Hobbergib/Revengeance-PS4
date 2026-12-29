#!/usr/bin/env python3
"""Checks collect_ui.py and compare_dumps.py on made-up dumps: python3 test_dumps.py. No game data needed."""
import hashlib
import json
import os
import struct
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect_ui
import compare_dumps

U8, U16, U32, U64, TEXT = 1, 2, 4, 6, 0xA


def utf(name, columns, rows, mask=False):
    """A CRI @UTF table: columns are (name, type), rows are dictionaries."""
    strings, known = bytearray(b"<NULL>\0"), {}

    def text(value):
        if value not in known:
            known[value] = len(strings)
            strings.extend(value.encode() + b"\0")
        return known[value]

    formats = {U8: "B", U16: "H", U32: "I", U64: "Q", TEXT: "I"}
    title = text(name)
    schema = b"".join(bytes([0x50 | kind]) + struct.pack(">I", text(column)) for column, kind in columns)
    body = b"".join(struct.pack(">" + formats[kind], text(row[column]) if kind == TEXT else row[column])
                    for row in rows for column, kind in columns)
    row_size = sum(struct.calcsize(">" + formats[kind]) for _, kind in columns)
    rows_at = 24 + len(schema)
    strings_at = rows_at + len(body)
    end = strings_at + len(strings)
    data = (b"@UTF" + struct.pack(">IIIIIHHI", end, rows_at, strings_at, end, title, len(columns), row_size, len(rows))
            + schema + body + bytes(strings))
    return collect_ui._decrypt(data) if mask else data


def cpk(files, mask=False, full_size=lambda content: len(content) + 5, **more):
    """'more': further columns of the archive's header, as numbers."""
    def block(magic, data):
        return magic + struct.pack("<IQ", 255, len(data)) + data

    data, rows = b"", []
    for full, content in files:
        folder, _, name = full.rpartition("/")
        rows.append(dict(DirName=folder, FileName=name, FileSize=len(content), ExtractSize=full_size(content),
                         FileOffset=len(data)))
        data += content + b"\0" * (-len(content) % 0x800)
    toc = block(b"TOC ", utf("CpkTocInfo", [("DirName", TEXT), ("FileName", TEXT), ("FileSize", U32),
                                            ("ExtractSize", U32), ("FileOffset", U64)], rows, mask))
    head = block(b"CPK ", utf("CpkHeader", [("TocOffset", U64), ("ContentOffset", U64), *((n, U32) for n in more)],
                              [dict(TocOffset=0x800 + len(data), ContentOffset=0x800, **more)], mask))
    return head.ljust(0x800, b"\0") + data + toc


def usm(width=1280, height=720, frames=300, audio=((2, 6), (2, 1)), video=b"", size=0, codec=1):
    """A Sofdec2 movie: the directory, a header for each stream, then one chunk of video."""
    def chunk(kind, payload, channel=0, what=0):
        pad = -len(payload) % 0x20
        return (kind + struct.pack(">IBBHBBBBIIII", 0x18 + len(payload) + pad, 0, 0x18, pad, channel, 0, 0, what, 0,
                                   2997, 0, 0) + payload + b"\0" * pad)

    directory = [("filename", TEXT), ("filesize", U32), ("stmid", U32), ("chno", U16), ("minbuf", U32), ("avbps", U32)]
    streams = [dict(filename="movie.usm", filesize=size, stmid=0, chno=0, minbuf=0, avbps=0),
               dict(filename="movie.m1v", filesize=size, stmid=0x40534656, chno=0, minbuf=400000, avbps=9000000)]
    streams += [dict(filename=f"a{i}.adx", filesize=9, stmid=0x40534641, chno=i, minbuf=1, avbps=1)
                for i in range(len(audio))]
    out = chunk(b"CRID", utf("CRIUSF_DIR_STREAM", directory, streams), what=1)
    out += chunk(b"@SFV", utf("VIDEO_HDRINFO", [("width", U32), ("height", U32), ("mpeg_codec", U8),
                                                ("total_frames", U32), ("framerate_n", U32), ("framerate_d", U32),
                                                ("ixsize", U32)],
                              [dict(width=width, height=height, mpeg_codec=codec, total_frames=frames,
                                    framerate_n=30000, framerate_d=1001, ixsize=123456)]), what=1)
    for i, (kind, channels) in enumerate(audio):
        out += chunk(b"@SFA", utf("AUDIO_HDRINFO", [("audio_codec", U8), ("sampling_rate", U32), ("num_channels", U32)],
                                  [dict(audio_codec=kind, sampling_rate=48000, num_channels=channels)]), i, 1)
    out += chunk(b"@SFV", b"#HEADER END     ===============\0", what=2)
    out += chunk(b"@SFV", video or sequence(width, height))
    return out.ljust(size, b"\0")


def sequence(width, height):  # MPEG-1's sequence header: 29.97 fps, 9 Mbit/s, a vbv buffer of 20
    bits = f"{width:012b}{height:012b}{1:04b}{4:04b}{9000000 // 400:018b}1{20:010b}000"
    return b"\0\0\1\xb3" + int(bits, 2).to_bytes(8, "big") + b"\0\0\1\xb8" + b"\0" * 50


def sfo(**values):
    keys, table, index = b"", b"", b""
    for key, value in values.items():
        data = value.encode() + b"\0"
        index += struct.pack("<HHIII", len(keys), 0x204, len(data), len(data), len(table))
        keys, table = keys + key.encode() + b"\0", table + data
    start = 20 + len(index)
    return b"\0PSF" + struct.pack("<IIII", 0x101, start, start + len(keys), len(values)) + index + keys + table


def write(root, files):
    for name, content in files.items():
        path = os.path.join(root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content)


def digest(root):
    return {os.path.join(d, n): hashlib.sha256(open(os.path.join(d, n), "rb").read()).hexdigest()
            for d, _, names in os.walk(root) for n in names}


def main():
    ui = [("ui/ui_core_us.dtt", os.urandom(5000)), ("em/em0010.dat", os.urandom(9000)), ("mess_us.dat", os.urandom(99))]
    with tempfile.TemporaryDirectory() as t:
        xbox, ps3, out = (os.path.join(t, n) for n in ("Xbox 360", "MGR files/PS3 jb", "out"))
        os.makedirs(out)
        write(xbox, {
            "default.xex": b"XEX2",
            "media/data000.cpk": cpk(ui + [("only/xbox.dat", b"x" * 10)]),
            "media/movie/ev0000.usm": usm(size=300000),
            "media/movie/ev0010.usm": usm(size=300000),
            "media/movie/ev0020.usm": usm(size=300000),
            "media/movie/ev0030.usm": usm(size=300000, width=1024, height=576),
            "media/movie/ev0099.usm": usm(size=300000),
            "media/movie_ui/title.usm": usm(size=300000),
            "media/movie/broken.usm": b"nothing",
        })
        write(ps3, {
            "PS3_GAME/PARAM.SFO": sfo(TITLE="METAL GEAR RISING", TITLE_ID="BLUS00000", APP_VER="01.00"),
            "PS3_GAME/USRDIR/data/data000.cpk": cpk([(n, c + b"!") for n, c in ui], mask=True),
            "PS3_GAME/USRDIR/data/movie/EV0000.usm": usm(size=900000),
            "PS3_GAME/USRDIR/data/movie/ev0010.usm": usm(size=900000, width=1920, height=1080, audio=((2, 6),)),
            "PS3_GAME/USRDIR/data/movie/ev0030.usm": usm(size=900000),
            "PS3_GAME/USRDIR/data/data001.cpk": cpk([("movie/ev0020.usm", usm(size=900000)), ("snd/a.bin", b"a")]),
            "PS3_GAME/USRDIR/data/movie_ui/title.usm": usm(size=900000, codec=5, video=b"\0\0\0\1\x67\x64" + b"\1" * 60),
            "PS3_GAME/USRDIR/data/big.bin.66600": b"part",
        })
        before = digest(t)
        assert compare_dumps.main(["--xbox", xbox, "--ps3", ps3, "--out", out]) == 0
        full = json.load(open(os.path.join(out, "report.json")))
        text = open(os.path.join(out, "report.md"), encoding="utf-8").read()
        pairs = {p["movie"]: p for p in full["movies"]["pairs"]}
        assert set(pairs) == {"movie/ev0000.usm", "movie/ev0010.usm", "movie/ev0020.usm", "movie/ev0030.usm",
                              "movie_ui/title.usm"}, pairs
        assert pairs["movie/ev0000.usm"]["differences"] == []
        assert pairs["movie/ev0020.usm"]["differences"] == []  # inside a .cpk on one side
        assert {d.split(":")[0] for d in pairs["movie/ev0010.usm"]["differences"]} == {"picture", "audio"}
        assert {d.split(":")[0] for d in pairs["movie_ui/title.usm"]["differences"]} == {"codec"}
        assert full["movies"]["only_xbox"] == ["movie/ev0099.usm"] and full["movies"]["only_ps3"] == []
        one = pairs["movie/ev0000.usm"]["ps3"]
        assert (one["width"], one["height"], one["frames"], one["bytes"]) == (1280, 720, 300, 900000)
        assert abs(one["fps"] - 29.97) < 0.001 and abs(one["mbps"] - 900000 * 8 / (300 / 29.97) / 1e6) < 0.01
        assert one["audio"] == ["ADX 6ch 48000", "ADX 1ch 48000"] and one["largest_frame"] == 123456
        assert one["stream"] == "MPEG 1280x720, 9.0 Mbit/s, vbv 40 KB", one["stream"]
        assert pairs["movie_ui/title.usm"]["ps3"]["stream"].startswith("00000001 67")
        assert "media/movie/broken.usm" in full["xbox"]["errors"]
        assert full["ps3"]["title"]["TITLE_ID"] == "BLUS00000" and "BLUS00000" in text
        assert full["ps3"]["split_files"] == ["PS3_GAME/USRDIR/data/big.bin.66600"] and "66600" in text
        assert ["only/xbox.dat", 15] in full["archives"]["only_xbox"]
        assert pairs["movie/ev0030.usm"]["differences"] == ["picture: 1024x576 / 1280x720"]
        assert "**2 of 5** paired movies have the same layout" in text, text
        assert "**1** more differ only in the picture's size" in text, text
        assert "| movie/ev0030.usm | 0.29 / 0.86 |" in text, text  # megabytes, Xbox 360 / PS3
        assert t not in text  # no folder names of the user's
        assert {p: h for p, h in digest(t).items() if not p.startswith(out)} == before

        archive = os.path.join(out, "ui.zip")
        assert collect_ui.main(["--xbox", xbox, "--ps3", ps3, "--out", archive]) == 0
        with zipfile.ZipFile(archive) as z:
            assert z.read("xbox/media/data000.cpk/ui/ui_core_us.dtt") == ui[0][1]
            assert z.read("ps3/PS3_GAME/USRDIR/data/data000.cpk/mess_us.dat") == ui[2][1] + b"!"
            assert not [n for n in z.namelist() if "em0010" in n or n.endswith(".usm")]
        assert {p: h for p, h in digest(t).items() if not p.startswith(out)} == before
        # Two folders that are not dumps end with a message, not a report.
        for wrong in ([xbox, xbox], [ps3, ps3]):
            try:
                compare_dumps.main(["--xbox", wrong[0], "--ps3", wrong[1], "--out", out])
            except SystemExit as e:
                assert isinstance(e.code, str) and "folder" in e.code
            else:
                raise AssertionError("a wrong folder was accepted")
    print("all OK")


if __name__ == "__main__":
    main()
