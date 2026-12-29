#!/usr/bin/env python3
"""Gets the PS3's better-looking movies of Metal Gear Rising ready for the PS4.

    python3 ps3_movies.py --xbox ~/mgr-build/game --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/ps3-movies
    python3 ../upload-data.py ~/mgr-build/ps3-movies --host <your PS4's IP>

Give it your own two EXTRACTED game folders; it changes nothing in them. The --out folder gets the PS3's movies under
the Xbox 360's names, and the uploader puts them in the place of the Xbox 360's on the console. Only movies with the
same length, frame rate, video format, sound and shape of the picture are taken. "--only ev0000" takes a single one, to
try it first. To get the Xbox 360's movies back, upload ~/mgr-build/game again.

In the --out folder the movies are links to your PS3 folder where the system allows it, and take no space. They are the
game's: use them on your own console, don't publish them. Needs Python 3.8 or newer, nothing else.
"""
import argparse
import os
import shutil
import sys

from collect_ui import read_toc
from compare_dumps import ERRORS, MB, find_file, movie_differences, movie_key, read_movie

MARK = "ps3-movies.txt"  # in a folder this tool made


def find_movies(root):
    """{movie/ev0000.usm: where it is and its settings} of one dump."""
    found = {}
    for folder, dirs, names in os.walk(root):
        dirs.sort()
        for name in sorted(names):
            path, lower, places = os.path.join(folder, name), name.lower(), []
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            try:
                if lower.endswith(".usm"):
                    places = [(rel, 0, os.path.getsize(path), False)]
                elif lower.endswith(".cpk"):
                    places = [(f"{rel}/{n}", at, stored, True) for n, at, stored, _ in read_toc(path)
                              if n.lower().endswith(".usm")]
                for rel, start, size, packed in places:
                    found[movie_key(rel)] = dict(rel=rel, path=path, start=start, size=size, packed=packed,
                                                 settings=read_movie(path, start, size))
            except ERRORS as e:
                print(f"  could not read {rel}: {e}")
    return found


def choose(xbox, ps3):
    """(the movies to take, {movie: why not} for the rest of the Xbox 360's)."""
    taken, left = [], {}
    for movie, old in sorted(xbox.items()):
        if movie not in ps3:
            left[movie] = "the PS3 version doesn't have it"
            continue
        a, b = old["settings"], ps3[movie]["settings"]
        other = [d for d in movie_differences(a, b) if not d.startswith("picture:")]
        if a["width"] * b["height"] != b["width"] * a["height"]:  # the title's logo: the game could stretch it
            other.append(f"another shape: {a['width']}x{a['height']} / {b['width']}x{b['height']}")
        if other:
            left[movie] = "; ".join(other)
        elif old["packed"]:
            left[movie] = "it is inside an archive on the Xbox 360"
        else:
            taken.append(movie)
    return taken, left


def place(movie, target):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if movie["packed"]:
        with open(movie["path"], "rb") as f, open(target, "wb") as out:
            f.seek(movie["start"])
            left = movie["size"]
            while left:
                piece = f.read(min(left, 4 * MB))
                if not piece:
                    sys.exit(f"{movie['rel']} ends early")
                out.write(piece)
                left -= len(piece)
        return
    for link in (os.symlink, os.link):
        try:
            link(os.path.abspath(movie["path"]), target)
            return
        except (OSError, NotImplementedError):
            pass
    shutil.copyfile(movie["path"], target)


def check_out(out, dumps):
    """Stops unless 'out' is new, empty or an earlier result of this tool, and lies outside both dumps."""
    real = os.path.realpath(out)
    for root in map(os.path.realpath, dumps):
        if (real + os.sep).startswith(root + os.sep):
            sys.exit(f"--out is inside one of your game folders: {out}. Choose a new folder.")
    mine = os.path.isfile(os.path.join(real, MARK))
    if os.path.isfile(real) or os.path.isdir(real) and os.listdir(real) and not mine:
        sys.exit(f"--out holds other files: {out}. Choose a new folder.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xbox", required=True, help="extracted Xbox 360 game folder (default.xex and media/)")
    ap.add_argument("--ps3", required=True, help="extracted PS3 game folder (the one with PS3_GAME)")
    ap.add_argument("--out", required=True, help="a new folder for the movies")
    ap.add_argument("--only", nargs="+", metavar="MOVIE", help="take only these, for example: ev0000")
    a = ap.parse_args(argv)
    if not os.path.isfile(os.path.join(a.xbox, "default.xex")):
        sys.exit(f"not an extracted Xbox 360 game folder (no default.xex in it): {a.xbox}")
    if not os.path.isdir(a.ps3) or not find_file(a.ps3, "param.sfo"):
        sys.exit(f"not an extracted PS3 game folder (no PARAM.SFO in it): {a.ps3}")
    check_out(a.out, (a.xbox, a.ps3))
    xbox, ps3 = find_movies(a.xbox), find_movies(a.ps3)
    taken, left = choose(xbox, ps3)
    if a.only:
        names = {movie: {movie, movie[:-4], movie[:-4].rpartition("/")[2]} for movie in xbox}
        wanted = {name.lower() for name in a.only}
        for name in sorted(wanted):
            refused = [f"{m}: {why}" for m, why in left.items() if name in names[m]]
            if refused:
                sys.exit("not possible: " + "; ".join(refused))
            if not any(name in names[m] for m in taken):
                sys.exit(f"no movie {name}. There are: {', '.join(m[:-4] for m in taken)}")
        taken, left = [m for m in taken if names[m] & wanted], {}
    if not taken:
        sys.exit("the two versions have no movie that fits: " + "; ".join(f"{m}: {why}" for m, why in left.items()))

    if os.path.isdir(os.path.join(a.out, "media")):  # of an earlier run: check_out saw this tool's mark
        shutil.rmtree(os.path.join(a.out, "media"))
    program = os.path.join(a.out, "default.xex")
    if os.path.lexists(program):
        os.remove(program)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, MARK), "w", encoding="utf-8") as f:
        f.write("Made by ps3_movies.py: the PS3's movies under the Xbox 360's names.\n" + "\n".join(taken) + "\n")
    # The uploader wants the program too. The console already has it, so it isn't sent again.
    place(dict(path=os.path.join(a.xbox, "default.xex"), packed=False), program)
    for movie in taken:
        place(ps3[movie], os.path.join(a.out, *xbox[movie]["rel"].split("/")))

    new, old = (sum(side[m]["size"] for m in taken) / 2 ** 30 for side in (ps3, xbox))
    print(f"{len(taken)} movies are ready in {a.out}: {new:.2f} GB, {new - old:.2f} GB more than the Xbox 360's.")
    for movie, why in left.items():
        print(f"  not taken: {movie}: {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
