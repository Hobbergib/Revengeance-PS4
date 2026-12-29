#!/usr/bin/env python3
"""Compares your own Xbox 360 and PS3 dumps of Metal Gear Rising and writes a report.

    python3 compare_dumps.py --xbox ~/mgr-build/game --ps3 "/path/to/your PS3 folder" --out ~/mgr-work

Give it the two EXTRACTED game folders. It reads them and changes nothing in them. The output folder gets:

    report.md      can the PS3's movies take the place of the Xbox 360's, and what else differs
    report.json    the same with every file name and size

Both hold names, sizes and video settings only, no game content. Needs Python 3.8 or newer, nothing else.
"""
import argparse
import collections
import json
import os
import re
import struct
import sys

from collect_ui import WANTED, CpkError, parse_utf, read_toc

VIDEO_CODECS = {1: "Sofdec.Prime (MPEG-1)", 5: "H.264", 9: "VP9"}
AUDIO_CODECS = {2: "ADX", 4: "HCA"}
ERRORS = (CpkError, struct.error, KeyError, ValueError, IndexError, TypeError)
MB = 2 ** 20


def movie_key(path):
    """The part of a movie's path both versions share: movie/ev0000.usm."""
    parts = path.lower().split("/")
    for i, part in enumerate(parts[:-1]):
        if part.startswith("movie"):
            return "/".join(parts[i:])
    return parts[-1]


def describe_stream(data):
    """What the first bytes of the video say, whatever the movie's header claims."""
    if data[:4] != b"\0\0\1\xb3":
        return (data[:4].hex() + " " + data[4:16].hex()).strip()
    bits = int.from_bytes(data[4:12], "big")
    width, height, rate, vbv = bits >> 52, bits >> 40 & 0xFFF, bits >> 14 & 0x3FFFF, bits >> 3 & 0x3FF
    speed = "variable bit rate" if rate == 0x3FFFF else f"{rate * 400 / 1e6:.1f} Mbit/s"
    return f"MPEG {width}x{height}, {speed}, vbv {vbv * 2} KB"


def read_movie(path, start, size):
    """A Sofdec2 movie's settings: from its headers, and from its first piece of video."""
    movie = {"bytes": size, "audio": [], "other_streams": []}
    with open(path, "rb") as f:
        at = 0
        while at + 0x20 <= size and at < 64 * MB:
            f.seek(start + at)
            head = f.read(0x20)
            kind, length, _, offset, pad, channel, _, _, what = struct.unpack(">4sIBBHBBBB", head[:0x10])
            if at == 0 and kind != b"CRID":
                raise CpkError("not a Sofdec2 movie")
            f.seek(start + at + 8 + offset)
            payload = length - offset - pad
            if payload < 0 or length < 0x18:
                raise CpkError(f"damaged chunk at {at:#x}")
            at += 8 + length
            what &= 3
            if what == 1 and kind == b"CRID":
                rows = parse_utf(f.read(payload))
                movie["average_bps"] = rows[0].get("avbps")
                movie["stream_buffers"] = [r.get("minbuf") for r in rows[1:]]
            elif what == 1 and kind == b"@SFV":
                info = parse_utf(f.read(payload))[0]
                codec = info.get("mpeg_codec")
                movie.update(codec=VIDEO_CODECS.get(codec, f"codec {codec}"), width=info["width"],
                             height=info["height"], frames=info["total_frames"],
                             fps=round(info["framerate_n"] / info["framerate_d"], 3),
                             largest_frame=info.get("ixsize"), header=info)
            elif what == 1 and kind == b"@SFA":
                info = parse_utf(f.read(payload))[0]
                codec = info.get("audio_codec")
                movie["audio"].append([channel, f"{AUDIO_CODECS.get(codec, f'codec {codec}')} "
                                                f"{info.get('num_channels')}ch {info.get('sampling_rate')}"])
            elif what == 1:
                movie["other_streams"].append([kind.decode("latin-1"), channel])
            elif what == 0 and kind == b"@SFV":
                movie["stream"] = describe_stream(f.read(min(payload, 64)))
                break
    if "codec" not in movie:
        raise CpkError("the movie has no video header")
    movie["audio"] = [text for _, text in sorted(movie["audio"])]
    movie["mbps"] = round(size * 8 * movie["fps"] / max(movie["frames"], 1) / 1e6, 2)
    return movie


def movie_differences(xbox, ps3):
    def both(name, show):
        a, b = show(xbox), show(ps3)
        return [f"{name}: {a} / {b}"] if a != b else []

    return (both("codec", lambda m: m["codec"]) + both("picture", lambda m: f"{m['width']}x{m['height']}")
            + both("rate", lambda m: f"{m['fps']} fps") + both("length", lambda m: f"{m['frames']} frames")
            + both("audio", lambda m: ", ".join(m["audio"]) or "none")
            + both("other streams", lambda m: str(m["other_streams"])))


def read_sfo(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"\0PSF":
        return {}
    keys, table, count = struct.unpack_from("<III", data, 8)
    found = {}
    for i in range(count):
        key, _, used, _, at = struct.unpack_from("<HHIII", data, 20 + 16 * i)
        name = data[keys + key:data.index(b"\0", keys + key)].decode()
        if name in ("TITLE", "TITLE_ID", "VERSION", "APP_VER"):
            found[name] = data[table + at:table + at + used].rstrip(b"\0").decode("utf-8", "replace")
    return found


def survey(root):
    dump = {"files": [], "archives": {}, "movies": {}, "errors": {}, "title": {}, "split_files": []}

    def movie(rel, path, start, size):
        try:
            dump["movies"][movie_key(rel)] = dict(read_movie(path, start, size), path=rel)
        except ERRORS as e:
            dump["errors"][rel] = f"{type(e).__name__}: {e}"

    for folder, dirs, names in os.walk(root):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            size = os.path.getsize(path)
            dump["files"].append([rel, size])
            lower = name.lower()
            if re.search(r"\.666\d\d$", lower):
                dump["split_files"].append(rel)
            elif lower == "param.sfo" and not dump["title"]:
                dump["title"] = read_sfo(path)
            elif lower.endswith(".usm"):
                movie(rel, path, 0, size)
            elif lower.endswith(".cpk"):
                try:
                    entries = read_toc(path)
                except ERRORS as e:
                    dump["errors"][rel] = f"{type(e).__name__}: {e}"
                    continue
                dump["archives"][rel] = [[n, stored, full] for n, _, stored, full in entries]
                for entry, offset, stored, _ in entries:
                    if entry.lower().endswith(".usm"):
                        movie(f"{rel}/{entry}", path, offset, stored)
    return dump


def compare(xbox, ps3):
    a, b = xbox["movies"], ps3["movies"]
    pairs = [{"movie": k, "xbox": a[k], "ps3": b[k], "differences": movie_differences(a[k], b[k])}
             for k in sorted(set(a) & set(b))]
    inside = []
    for dump in (xbox, ps3):
        inside.append({n.lower(): full for entries in dump["archives"].values() for n, _, full in entries
                       if not n.lower().endswith(".usm")})
    x, p = inside
    shared = sorted(set(x) & set(p))
    return {
        "movies": {"pairs": pairs, "only_xbox": sorted(set(a) - set(b)), "only_ps3": sorted(set(b) - set(a))},
        "archives": {"shared": len(shared), "same_size": sum(x[n] == p[n] for n in shared),
                     "different_size": [[n, x[n], p[n]] for n in shared if x[n] != p[n]],
                     "only_xbox": [[n, x[n]] for n in sorted(set(x) - set(p))],
                     "only_ps3": [[n, p[n]] for n in sorted(set(p) - set(x))]},
    }


def write_report(dumps, result):
    lines = ["# MGR dumps report", "", "| | Files | Size | Archives | Movies | Movies' size |", "|---|---|---|---|---|---|"]
    for label, dump in dumps.items():
        lines.append(f"| {label} | {len(dump['files'])} | {sum(s for _, s in dump['files']) / 2**30:.2f} GB "
                     f"| {len(dump['archives'])} | {len(dump['movies'])} "
                     f"| {sum(m['bytes'] for m in dump['movies'].values()) / 2**30:.2f} GB |")
    lines += ["", f"PS3 title: {dumps['ps3']['title'] or 'no PARAM.SFO found'}"]
    for label, dump in dumps.items():
        if dump["split_files"]:
            lines.append(f"- **{label}: split files, join them first:** {', '.join(dump['split_files'])}")
        lines += [f"- {label}: could not read `{name}`: {why}" for name, why in dump["errors"].items()]

    movies = result["movies"]
    pairs = movies["pairs"]
    same = [p for p in pairs if not p["differences"]]
    resized = [p for p in pairs if p["differences"] and all(d.startswith("picture:") for d in p["differences"])]
    lines += ["", "## Movies", "", f"**{len(same)} of {len(pairs)}** paired movies have the same layout (codec, picture, "
              "rate, length, audio tracks) in both versions.", f"**{len(resized)}** more differ only in the picture's size.",
              ""]
    for label in dumps:
        kinds = collections.Counter((m["codec"], f"{m['width']}x{m['height']}", m["fps"], " + ".join(m["audio"]))
                                    for m in dumps[label]["movies"].values())
        lines += [f"- {label}: {n} x {codec}, {picture}, {fps} fps, audio {audio or 'none'}"
                  for (codec, picture, fps, audio), n in kinds.most_common()]
    for name in ("only_xbox", "only_ps3"):
        lines.append(f"- {name.replace('_', ' ')}: {', '.join(movies[name]) or 'none'}")
    lines += ["", "| Movie | MB Xbox / PS3 | Mbit/s Xbox / PS3 | Largest frame | First video bytes, PS3 | Differences (Xbox / PS3) |",
              "|---|---|---|---|---|---|"]
    for p in pairs:
        x, s = p["xbox"], p["ps3"]
        lines.append(f"| {p['movie']} | {x['bytes'] / MB:.2f} / {s['bytes'] / MB:.2f} | {x['mbps']} / {s['mbps']} "
                     f"| {x['largest_frame']} / {s['largest_frame']} "
                     f"| {s.get('stream', '')} | {'; '.join(p['differences']) or 'none'} |")

    archives = result["archives"]
    lines += ["", "## Files inside the archives", "", f"- in both versions: {archives['shared']}, of them "
              f"{archives['same_size']} with the same size"]
    for name in ("only_xbox", "only_ps3"):
        folders = collections.Counter(n.split("/")[0] if "/" in n else "(top)" for n, _ in archives[name])
        lines.append(f"- {name.replace('_', ' ')}: {len(archives[name])} "
                     f"({', '.join(f'{f} {n}' for f, n in folders.most_common(12)) or 'none'})")
    ui = [row for row in archives["different_size"] if WANTED.search(row[0])]
    lines += ["", f"### Menu, icon, font and text files with different sizes: {len(ui)}", ""]
    lines += [f"- {name}: {a} / {b}" for name, a, b in ui[:80]]
    if len(ui) > 80:
        lines.append(f"- and {len(ui) - 80} more in report.json")
    return "\n".join(lines) + "\n"


def find_file(root, name):
    return any(name in (n.lower() for n in names) for _, _, names in os.walk(root))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xbox", required=True, help="extracted Xbox 360 game folder (default.xex and media/)")
    ap.add_argument("--ps3", required=True, help="extracted PS3 game folder (the one with PS3_GAME)")
    ap.add_argument("--out", default=".", help="folder for the report (default: the current one)")
    a = ap.parse_args(argv)
    for label, root, mark in (("Xbox 360", a.xbox, "default.xex"), ("PS3", a.ps3, "param.sfo")):
        if not os.path.isdir(root) or not find_file(root, mark):
            sys.exit(f"not an extracted {label} game folder (no {mark} in it): {root}")
    dumps = {"xbox": survey(a.xbox), "ps3": survey(a.ps3)}
    result = compare(dumps["xbox"], dumps["ps3"])
    os.makedirs(a.out, exist_ok=True)
    report = write_report(dumps, result)
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report)
    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(dict(dumps, **result), f, indent=1)
    print(report.split("\n| Movie |")[0])
    print(f"wrote report.md and report.json to {os.path.abspath(a.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
