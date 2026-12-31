#!/usr/bin/env python3
"""Adds the folders create-gp4 left out of a .gp4 project's <rootdir> tree, and follows links.

create-gp4 drops a folder whose name another folder already used elsewhere (the game data has romfs/Model and
romfs/Bake/Model, romfs/Scene and romfs/Bake/Scene), and PkgTool's pkg_build then stops on the first file in one
("Sequence contains no elements" in PfsProperties.FindDir). Every file's folder chain is put back.
PkgTool takes a link's own length for the file's, so a link is replaced by the path it leads to.
    gp4-fix-dirs.py pkg.gp4
"""
import os
import sys
import xml.etree.ElementTree as ET


def main():
    path = sys.argv[1]
    tree = ET.parse(path)
    root = tree.getroot()
    rootdir = root.find(".//rootdir")
    if rootdir is None:
        return

    def child(parent, name):
        for d in parent.findall("dir"):
            if d.get("targ_name") == name:
                return d
        d = ET.SubElement(parent, "dir")
        d.set("targ_name", name)
        added.append(name)
        return d

    added, links = [], 0
    for f in root.iter("file"):
        source = os.path.join(os.path.dirname(os.path.abspath(path)), f.get("orig_path", f.get("targ_path", "")))
        if os.path.islink(source):
            f.set("orig_path", os.path.realpath(source))
            links += 1
        parts = f.get("targ_path", "").split("/")[:-1]
        node = rootdir
        for name in parts:
            node = child(node, name)
    if added or links:
        tree.write(path, encoding="utf-8", xml_declaration=True)
    if added:
        print("gp4: added", len(added), "folders create-gp4 left out:", ", ".join(added[:6]))


if __name__ == "__main__":
    main()
