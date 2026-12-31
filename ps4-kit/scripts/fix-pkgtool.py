#!/usr/bin/env python3
"""A copy of the toolchain's PkgTool that doesn't stop at big packages. Prints the program to use.

    fix-pkgtool.py <the toolchain's pkgtool folder> <folder for the copy>

LibOrbisPkg sizes a table (4 bytes for every 64 KB of the package) from an estimate that can fall up to 512 KB of
package short. pkg_build then stops with "Playgo Chunk hash file was not allocated enough space": rarely when the
package is small, mostly when it is past a few GB, depending on the size of its pictures. The copy sets 5 bytes aside
for every 4 (PkgBuilder.cs, "e.DataSize = (uint)(pkgSize / 0x10000L) * 4"): one number in the compiled library, so it
needs no .NET SDK. The unused rest is a gap; the table's own size is set again from the finished package.

A library without that one place is left alone, and the toolchain's own program is printed.
"""
import os
import shutil
import sys
from pathlib import Path

LIBRARY = "LibOrbisPkg.Core.dll"
#              ldc.i4 0x10000   conv.i8 div conv.u4 ldc.i4.4 mul
OLD = bytes.fromhex("2000000100 6a      5b  6d      1a       5a")
NEW = bytes.fromhex("2000000100 6a      5b  6d      1b       5a")  # ldc.i4.5


def main():
    tool, copy = Path(sys.argv[1]), Path(sys.argv[2])
    library = (tool / LIBRARY).read_bytes()
    if library.count(OLD) != 1:
        print(f"{tool / LIBRARY} is another version: used as it is, big packages may fail", file=sys.stderr)
        print(tool / "PkgTool.Core")
        return
    library = library.replace(OLD, NEW)
    if not (copy / LIBRARY).is_file() or (copy / LIBRARY).read_bytes() != library:
        new = Path(f"{copy}.new{os.getpid()}")
        shutil.copytree(tool, new)
        (new / LIBRARY).write_bytes(library)
        shutil.rmtree(copy, ignore_errors=True)
        new.rename(copy)
    print(copy / "PkgTool.Core")


if __name__ == "__main__":
    main()
