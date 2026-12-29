#!/usr/bin/env python3
"""Makes the PS3's button icons ready for the port, from your own Metal Gear Rising dumps.

    python3 ps3_icons.py --xbox ~/mgr-build/game --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/patches

Give it the two EXTRACTED game folders (not .iso files). It reads them and changes nothing in them. In the --out folder
it writes media/data000.cpk.rxpatch: the menus that show buttons, with the PS3's pictures and layouts, exactly as they
are on the PS3's disc. scripts/build-mgr.sh pkg puts that folder into the package.

The file is game art from your discs: use it for your own console, don't publish it, nor a package with it. It takes a
minute or two and needs Python 3.8 or newer, nothing else.
"""
import argparse
import multiprocessing
import os
import re
import struct
import sys

import collect_ui
import compare_ui
import cpk_patch

# The menus with button icons or a picture of the controller, in every language: two archives each, one with the
# layouts (.uid) and the icons' places (.uvd), one with the pictures (.wtb).
MENUS = re.compile(r"(?:^|/)(ui_(?:core|option|manual)(?:_[a-z]+)?)\.(dat|dtt)$", re.IGNORECASE)
LAYOUTS = (".uid", ".uvd")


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


def wtb_with_ps3(xbox, ps3):
    """The Xbox 360's texture file with the PS3's pictures where they look different."""
    try:
        ours, theirs = compare_ui.wtb_textures(xbox, "xbox"), compare_ui.wtb_textures(ps3, "ps3")
    except compare_ui.FormatError as e:
        raise NotAsExpected(f"the PS3's or the Xbox 360's textures can't be read: {e}")
    if len(ours) != len(theirs):
        raise NotAsExpected(f"{len(ours)} textures on the Xbox 360 but {len(theirs)} on the PS3")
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
                    new[name] = wtb_with_ps3(content, other)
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
