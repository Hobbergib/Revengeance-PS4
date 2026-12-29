#!/usr/bin/env python3
"""Checks ps3_movies.py on made-up dumps: python3 test_ps3_movies.py. No game data needed."""
import contextlib
import ftplib
import importlib.util
import io
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ps3_movies
from test_dumps import cpk, digest, usm, write


def run(*args):
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        assert ps3_movies.main(list(args)) == 0
    return said.getvalue()


def refused(*args):
    try:
        ps3_movies.main(list(args))
    except SystemExit as e:
        assert isinstance(e.code, str), e.code
        return e.code
    raise AssertionError(f"accepted: {args}")


def made(root):
    return sorted(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/") for d, _, names in os.walk(root)
                  for n in names)


def content(*path):
    with open(os.path.join(*path), "rb") as f:
        return f.read()


class Console:
    """Stands in for the PS4's FTP server: {path: content}. 'cut' ends the connection in the middle of that file, always."""
    files, cut = {}, None

    def connect(self, host, port, timeout):
        pass

    login = close = quit = lambda self: None
    voidcmd = mkd = lambda self, _: None

    def retrlines(self, command, line):
        folder = command[len("LIST "):]
        for path, data in self.files.items():
            if path.rpartition("/")[0] == folder:
                line(f"-rw-rw-rw- 1 ps4 ps4 {len(data)} Jan 01 2020 {path.rpartition('/')[2]}")

    def storbinary(self, command, f, blocksize):
        data, path = f.read(), command[len("STOR "):]
        if self.cut and self.cut in path:
            self.files[path] = data[:1000]
            raise ConnectionResetError("cut")
        self.files[path] = data

    def rename(self, old, new):
        if new in self.files:  # as some servers do
            raise ftplib.error_perm("550 file exists")
        self.files[new] = self.files.pop(old)

    def delete(self, path):
        if self.files.pop(path, None) is None:
            raise ftplib.error_perm("550 no such file")


def upload(source, *more):
    """The repository's own uploader against the stand-in; returns the names it sent."""
    spec = importlib.util.spec_from_file_location("upload_data", os.path.join(HERE, "..", "upload-data.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.time.sleep = lambda _: None
    before, real, argv = dict(Console.files), ftplib.FTP, sys.argv
    ftplib.FTP, sys.argv = Console, ["upload-data.py", source, "--host", "ps4", *more]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            module.main()
    finally:
        ftplib.FTP, sys.argv = real, argv
    return sorted(p.rpartition("/")[2] for p, data in Console.files.items() if before.get(p) != data)


def main():
    small = dict(size=300000, width=1024, height=576)
    with tempfile.TemporaryDirectory() as t:
        xbox, ps3, out = (os.path.join(t, n) for n in ("Xbox 360", "MGR files/PS3 jb", "ready"))
        write(xbox, {"default.xex": b"XEX2", "media/data000.cpk": cpk([("ui/a.dat", b"a")]),
                     "media/movie/ev0000.usm": usm(**small), "media/movie/ev0010.usm": usm(**small),
                     "media/movie/ev0020.usm": usm(**small), "media/movie/ev0099.usm": usm(**small),
                     "media/movie_ui/title.usm": usm(**small),
                     "media/movie_ui/logo.usm": usm(size=300000, width=1024, height=360)})
        packed = usm(size=700000)
        write(ps3, {"PS3_GAME/PARAM.SFO": b"\0PSF", "PS3_GAME/USRDIR/movie/EV0000.usm": usm(size=900000),
                    "PS3_GAME/USRDIR/movie/ev0010.usm": usm(size=900000, frames=301),
                    "PS3_GAME/USRDIR/data001.cpk": cpk([("movie/ev0020.usm", packed), ("snd/a.bin", b"a")]),
                    "PS3_GAME/USRDIR/movie_ui/title.usm": usm(size=800000),
                    "PS3_GAME/USRDIR/movie_ui/logo.usm": usm(size=800000, width=1024, height=320)})
        before = digest(t)
        dumps = ("--xbox", xbox, "--ps3", ps3)

        said = run(*dumps, "--out", out)
        ready = [n for n in made(out) if n != ps3_movies.MARK]
        assert ready == ["media/movie/ev0000.usm", "media/movie/ev0020.usm", "media/movie_ui/title.usm"]
        assert content(out, "media/movie/ev0000.usm") == content(ps3, "PS3_GAME/USRDIR/movie/EV0000.usm")
        assert content(out, "media/movie/ev0020.usm") == packed  # it was inside an archive
        assert "3 movies" in said and "ev0010" in said and "301 frames" in said and "ev0099" in said, said
        assert "logo" in said and "1024x360" in said and "1024x320" in said, said  # it would look stretched
        assert {p: h for p, h in digest(t).items() if not p.startswith(out)} == before

        # The uploader sends those movies to a folder of their own, and the Xbox 360's stay where they are.
        Console.files = {}
        assert len(upload(xbox)) == 8
        game = dict(Console.files)
        overlay = ("--dest", "/data/MGR/overlay")
        assert upload(out, *overlay) == ["ev0000.usm", "ev0020.usm", "title.usm"]
        assert upload(out, *overlay) == []  # already there
        assert Console.files["/data/MGR/overlay/media/movie/ev0020.usm"] == packed
        assert {p: c for p, c in Console.files.items() if "overlay" not in p} == game
        # Without --dest they would replace the game's: that needs the whole game's folder.
        try:
            upload(out)
        except SystemExit as e:
            assert "--dest" in str(e.args[0]), e
        else:
            raise AssertionError("sent to the game's folder")

        # An upload that stops halfway leaves no cut-off movie for the port to play, and the next one goes on from there.
        movie = "/data/MGR/overlay/media/movie/ev0020.usm"
        for start in {}, {movie: b"an older one"}:
            Console.files, Console.cut = dict(start), "ev0020"
            try:
                upload(out, *overlay)
            except SystemExit as e:
                assert "ev0020" in str(e.args[0]), e
            else:
                raise AssertionError("said it was sent")
            assert {p: c for p, c in Console.files.items() if p == movie} == start
            Console.cut = None
            assert upload(out, *overlay) == ["ev0020.usm", "title.usm"]
            assert Console.files[movie] == packed and len(Console.files) == 3, sorted(Console.files)
        # Again with one movie: the others are gone from the folder.
        run(*dumps, "--out", out, "--only", "EV0000")
        assert [n for n in made(out) if n != ps3_movies.MARK] == ["media/movie/ev0000.usm"]
        assert "title" in refused(*dumps, "--out", out, "--only", "ev9999")  # says which there are
        assert "ev0010" in refused(*dumps, "--out", out, "--only", "ev0010")
        assert "shape" in refused(*dumps, "--out", out, "--only", "logo")
        assert made(out) == sorted(["media/movie/ev0000.usm", ps3_movies.MARK])  # still there

        # Never into a dump, nor into a folder that holds something else.
        mine = os.path.join(t, "mine")
        write(mine, {"media/movie/ev0000.usm": b"a file of the user's"})
        for folder in (xbox, ps3, os.path.join(xbox, "media"), os.path.join(ps3, "new"), t, mine):
            assert "--out" in refused(*dumps, "--out", folder), folder
        assert content(mine, "media/movie/ev0000.usm") == b"a file of the user's"
        assert "Xbox 360" in refused("--xbox", ps3, "--ps3", ps3, "--out", out)
        assert "Xbox 360" in refused("--xbox", t, "--ps3", ps3, "--out", out)  # the folder above it: wrong places
        assert {p: h for p, h in digest(t).items() if not p.startswith((out, mine))} == before
    print("all OK")


if __name__ == "__main__":
    main()
