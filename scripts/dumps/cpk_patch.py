#!/usr/bin/env python3
"""Puts other files into a CRI .cpk archive without changing it: the changes go to a small file of their own.

make_patch(archive, {name in the archive: new content}) returns the content of <archive>.rxpatch. The port's file system
(sdk/src/filesystem/file_patch.h, for any game of ReXGlue's) reads the archive and that file as one: the new contents,
uncompressed, behind the archive's end, and an index that points to them. Everything else comes from the archive.
Python 3.8 or newer, nothing else.
"""
import io
import os
import struct

import collect_ui

MAGIC, SUFFIX = b"RXPATCH1", ".rxpatch"
HEADER, RANGE = struct.Struct("<8sII5QQ"), struct.Struct("<3Q")
ALIGN = 0x800  # .cpk archives start their files at multiples of 2048
FIELDS = ("FileOffset", "FileSize", "ExtractSize")


class PatchError(Exception):
    pass


def fnv1a(data, value=14695981039346656037):
    for byte in data:
        value = (value ^ byte) * 1099511628211 & 0xFFFFFFFFFFFFFFFF
    return value


def _number_places(table):
    """Of a plain @UTF table: where its rows start, a row's size, and {column: (place in the row, format)}."""
    rows_at, = struct.unpack_from(">I", table, 8)
    strings_at, = struct.unpack_from(">I", table, 12)
    columns, row_size = struct.unpack_from(">HH", table, 24)
    at, in_row, places = 32, 0, {}
    for _ in range(columns):
        flags, name_at = struct.unpack_from(">BI", table, at)
        at += 5
        start = 8 + strings_at + name_at
        size = struct.calcsize(">" + collect_ui._FORMATS[flags & 15])
        if flags & 0xF0 == 0x30:  # one value for all rows
            at += size
        elif flags & 0xF0 == 0x50:
            places[table[start:table.index(b"\0", start)].decode()] = in_row, ">" + collect_ui._FORMATS[flags & 15]
            in_row += size
    return 8 + rows_at, row_size, places


def _without_checksum(f):
    """The range that sets the index's checksum in the archive's header to 0, for none: how CRI makes it isn't known.
    It is one number: the header around it stays as it is."""
    f.seek(8)
    stored = f.read(struct.unpack("<Q", f.read(8))[0])
    masked = stored[:4] != b"@UTF"
    table = bytearray(collect_ui._decrypt(stored) if masked else stored)
    rows_at, _row_size, places = _number_places(table)
    if "TocCrc" not in places:
        raise PatchError("this archive's index has a checksum in a place this tool doesn't know")
    at, form = places["TocCrc"]
    struct.pack_into(form, table, rows_at + at, 0)
    new = collect_ui._decrypt(table) if masked else bytes(table)
    return 16 + rows_at + at, new[rows_at + at:rows_at + at + struct.calcsize(form)]


def make_patch(path, new):
    """The patch that puts the contents 'new' ({name: bytes}) into the archive at 'path'."""
    if not new:
        raise PatchError("nothing to change")
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        header, toc, base = collect_ui.index_place(f)
        checksum = [_without_checksum(f)] if header.get("TocCrc") else []
        f.seek(toc + 8)
        table_at, length = toc + 16, struct.unpack("<Q", f.read(8))[0]
        stored = f.read(length)
    masked = stored[:4] != b"@UTF"
    table = bytearray(collect_ui._decrypt(stored) if masked else stored)
    names = [collect_ui.entry_name(row) for row in collect_ui.parse_utf(bytes(table))]
    rows_at, row_size, places = _number_places(table)
    if not all(field in places for field in FIELDS):
        raise PatchError("this archive's index keeps its files' sizes in a way this tool doesn't know")
    tail, known = bytearray(-size % ALIGN), {}
    for name, content in sorted(new.items()):
        rows = [i for i, n in enumerate(names) if n == name]
        if len(rows) != 1:
            raise PatchError(f"{'no' if not rows else 'more than one'} {name} in the archive")
        if content not in known:
            tail += bytes(-(size + len(tail)) % ALIGN)
            known[content] = size + len(tail)
            tail += content
        for field, value in zip(FIELDS, (known[content] - base, len(content), len(content))):
            at, form = places[field]
            try:
                struct.pack_into(form, table, rows_at + rows[0] * row_size + at, value)
            except struct.error:
                raise PatchError("the archive would get too large for its index")
    index = collect_ui._decrypt(table) if masked else bytes(table)
    ranges = sorted(checksum + [(table_at, index), (size, bytes(tail))])
    if table_at + length > size:
        raise PatchError("the archive's index lies outside it: the dump looks incomplete")
    head = HEADER.pack(MAGIC, len(ranges), 0, size, size + len(tail), table_at, length, fnv1a(stored), 0)[:-8]
    places, at = b"", HEADER.size + RANGE.size * len(ranges)
    for offset, data in ranges:
        places += RANGE.pack(offset, len(data), at)
        at += len(data)
    return head + struct.pack("<Q", fnv1a(head + places)) + places + b"".join(data for _, data in ranges)


class Patched(io.RawIOBase):
    """An open archive as the game sees it with a patch, for checking one."""

    def __init__(self, file, patch):
        super().__init__()
        magic, count, _, original, self.size, at, length, value, own = HEADER.unpack_from(patch)
        table = patch[HEADER.size:HEADER.size + RANGE.size * count]
        if magic != MAGIC or fnv1a(patch[:HEADER.size - 8] + table) != own:
            raise PatchError("not a sound patch")
        self.file, self.original, self.at = file, original, 0
        self.ranges = [(offset, patch[data:data + size]) for offset, size, data in RANGE.iter_unpack(table)]
        file.seek(at)
        if fnv1a(file.read(length)) != value or file.seek(0, 2) != original:
            raise PatchError("the patch was made for another archive")

    def seekable(self):
        return True

    def readable(self):
        return True

    def seek(self, offset, whence=0):
        self.at = offset + {0: 0, 1: self.at, 2: self.size}[whence]
        return self.at

    def readinto(self, buffer):
        end = min(self.at + len(buffer), self.size)
        if end <= self.at:
            return 0
        out = bytearray(end - self.at)
        self.file.seek(self.at)
        got = self.file.read(max(min(end, self.original) - self.at, 0))
        out[:len(got)] = got
        for offset, data in self.ranges:
            start, stop = max(offset, self.at), min(offset + len(data), end)
            if start < stop:
                out[start - self.at:stop - self.at] = data[start - offset:stop - offset]
        buffer[:len(out)] = out
        self.at = end
        return len(out)
