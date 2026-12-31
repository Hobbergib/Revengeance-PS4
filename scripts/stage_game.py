#!/usr/bin/env python3
"""Lays out the game for a package with everything in it (build-mgr.sh pkg with MGR_FULL=1), as links: nothing is copied.

    stage_game.py <your extracted game> <stage>/game_root [--movies <folder>] [--space <folder of the package>]

A file of --movies (scripts/dumps/ps3_movies.py) takes the place of the game's own with the same name, so the package
doesn't hold both. As the port does with its overlay, it leaves out what the game doesn't have. The disc's dashboard
extras are left out too.
"""
import argparse
import shutil
import sys
from pathlib import Path

NEEDED = ("default.xex", "media/data000.cpk", "media/data001.cpk")
GB = 1e9


def files(folder):
    """lower-case name inside the folder -> (its name, the file)"""
    return {str(p.relative_to(folder)).lower(): (p.relative_to(folder), p) for p in sorted(folder.rglob("*")) if p.is_file()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("game", type=Path)
    ap.add_argument("stage", type=Path)
    ap.add_argument("--movies", type=Path)
    ap.add_argument("--space", type=Path)
    args = ap.parse_args()

    game = {n: f for n, f in files(args.game).items() if n == "default.xex" or n.startswith("media/")}
    missing = [n for n in NEEDED if n not in game]
    if missing:
        sys.exit(f"{args.game} is not the whole game: no {', '.join(missing)}")
    replaced = 0
    for name, (path, movie) in files(args.movies).items() if args.movies else ():
        if name in game:
            game[name] = (game[name][0], movie)
            replaced += 1
        else:
            print(f"   {path} is not in the game: left out")
    size = sum(f.stat().st_size for _, f in game.values())
    if args.space:
        free = shutil.disk_usage(args.space).free
        if free < size * 1.02 + 500e6:  # and the program, the tables
            sys.exit(f"the package needs {size / GB:.1f} GB, and {args.space} has {free / GB:.1f} GB free")
    for path, source in game.values():
        link = args.stage / path
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(source.resolve())
    movies = f", {replaced} of the PS3's movies in it" if replaced else ""
    print(f"== with the game ({size / GB:.1f} GB{movies}): for your own console only, don't publish it")


if __name__ == "__main__":
    main()
