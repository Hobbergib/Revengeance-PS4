#!/usr/bin/env python3
"""Collects only the user-interface files of your own Metal Gear Rising dumps into one small zip.

    python3 collect_ui.py --xbox ~/mgr-build/game --ps3 "/path/to/your PS3 folder"

Give it the two EXTRACTED game folders (not .iso files). It reads them and changes nothing in them. The zip,
mgr-ui-files.zip, is written to the current folder and holds:

    listing.json      every file name and size of both dumps (loose files and archive entries), no content
    xbox/... ps3/...  the UI, message and font entries of the .cpk archives, copied as they are stored

It is game data from your discs: use it for your own console, don't publish it. Needs Python 3.8 or newer, nothing else.
"""
import argparse
import json
import os
import re
import struct
import sys
import zipfile

# A folder or file name starting with one of these is taken. Everything else is only listed.
WANTED = re.compile(r"(^|/)(ui|mess|font|core|subtitle|tutorial)", re.IGNORECASE)

_FORMATS = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "Q", 7: "q", 8: "f", 9: "d", 0xA: "I", 0xB: "II"}


class CpkError(Exception):
    pass


def _decrypt(data):
    out, key = bytearray(data), 0x655F
    for i in range(len(out)):
        out[i] ^= key & 0xFF
        key = (key * 0x4115) & 0xFFFFFFFF
    return bytes(out)


def parse_utf(data):
    """The rows of a CRI @UTF table (stored plain or masked) as dictionaries."""
    if data[:4] != b"@UTF":
        data = _decrypt(data)
    if data[:4] != b"@UTF":
        raise CpkError("not a @UTF table")
    rows_at, strings_at, _data_at, _name = struct.unpack(">IIII", data[8:24])
    columns, row_size, row_count = struct.unpack(">HHI", data[24:32])

    def text(offset):
        start = 8 + strings_at + offset
        return data[start:data.index(b"\0", start)].decode("utf-8", "replace")

    def value(kind, at):
        fmt = ">" + _FORMATS[kind]
        got = struct.unpack_from(fmt, data, at)
        size = struct.calcsize(fmt)
        if kind == 0xA:
            return text(got[0]), size
        return (got if kind == 0xB else got[0]), size

    schema, at = [], 32
    for _ in range(columns):
        flags = data[at]
        name = text(struct.unpack_from(">I", data, at + 1)[0])
        at += 5
        constant = None
        if flags & 0xF0 == 0x30:
            constant, size = value(flags & 0x0F, at)
            at += size
        schema.append((name, flags & 0xF0, flags & 0x0F, constant))
    rows = []
    for r in range(row_count):
        at, row = 8 + rows_at + r * row_size, {}
        for name, storage, kind, constant in schema:
            if storage == 0x50:
                row[name], size = value(kind, at)
                at += size
            else:
                row[name] = constant
        rows.append(row)
    return rows


def _chunk(f, offset, magic):
    f.seek(offset)
    head = f.read(16)
    if head[:4] != magic:
        raise CpkError(f"no {magic.decode().strip()} block at {offset:#x}")
    return parse_utf(f.read(struct.unpack("<Q", head[8:16])[0]))


def index_place(f):
    """Of a .cpk: its header, where its table of files is, and what the table's offsets count from."""
    header = _chunk(f, 0, b"CPK ")[0]
    toc = header.get("TocOffset")
    if not toc:
        raise CpkError("the archive has no table of file names")
    return header, toc, min(toc, 0x800, header.get("ContentOffset") or 0x800)


def entry_name(row):
    folder = (row.get("DirName") or "").strip("/")
    return f"{folder}/{row['FileName']}" if folder else row["FileName"]


def read_index(f, size):
    """[(name, offset, stored size, unpacked size)] of an open .cpk of 'size' bytes."""
    _header, toc, base = index_place(f)
    entries = []
    for row in _chunk(f, toc, b"TOC "):
        entry = (entry_name(row), row["FileOffset"] + base, row["FileSize"], row.get("ExtractSize") or row["FileSize"])
        if entry[1] + entry[2] > size:
            raise CpkError(f"{entry[0]} lies outside the archive: the dump looks incomplete")
        entries.append(entry)
    return entries


def read_toc(path):
    """read_index of a file."""
    with open(path, "rb") as f:
        return read_index(f, os.path.getsize(path))


def collect(label, root, archive, max_bytes):
    """Lists one dump, copies its wanted entries into 'archive' and returns the listing."""
    listing = {"loose": [], "cpk": {}, "errors": {}, "copied": 0, "copied_bytes": 0, "skipped": []}
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        for file in sorted(files):
            path = os.path.join(folder, file)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            listing["loose"].append([rel, os.path.getsize(path)])
            if not file.lower().endswith(".cpk"):
                continue
            try:
                entries = read_toc(path)
            except (CpkError, struct.error, KeyError, ValueError, IndexError) as e:
                listing["errors"][rel] = f"{type(e).__name__}: {e}"
                print(f"  {label}: could not read {rel}: {e}")
                continue
            listing["cpk"][rel] = [[n, stored, full] for n, _, stored, full in entries]
            with open(path, "rb") as f:
                for name, offset, stored, _full in entries:
                    if not WANTED.search(name):
                        continue
                    if listing["copied_bytes"] + stored > max_bytes:
                        listing["skipped"].append([rel, name, stored])
                        continue
                    f.seek(offset)
                    archive.writestr(f"{label}/{rel}/{name}", f.read(stored))
                    listing["copied"] += 1
                    listing["copied_bytes"] += stored
            print(f"  {label}: {rel}: {len(entries)} files inside")
    return listing


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xbox", required=True, help="extracted Xbox 360 game folder (default.xex and media/)")
    ap.add_argument("--ps3", required=True, help="extracted PS3 game folder (the one with PS3_GAME)")
    ap.add_argument("--out", default="mgr-ui-files.zip")
    ap.add_argument("--max-mb", type=int, default=400, help="most UI data to copy from each dump (default 400)")
    a = ap.parse_args(argv)
    for root in (a.xbox, a.ps3):
        if not os.path.isdir(root):
            sys.exit(f"not a folder: {root} (extract the disc image first)")
    listing = {}
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        for label, root in (("xbox", a.xbox), ("ps3", a.ps3)):
            listing[label] = collect(label, root, z, a.max_mb << 20)
        z.writestr("listing.json", json.dumps(listing, indent=1))
    for label, got in listing.items():
        print(f"{label}: {got['copied']} UI files, {got['copied_bytes'] / 2**20:.1f} MB"
              + (f", {len(got['skipped'])} left out by --max-mb" if got["skipped"] else ""))
        if not got["cpk"]:
            print(f"  WARNING: no readable .cpk archive found in the {label} folder")
        elif not got["copied"]:
            print("  no UI names matched; the listing in the zip still shows what is there")
    print(f"wrote {os.path.abspath(a.out)} ({os.path.getsize(a.out) / 2**20:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
