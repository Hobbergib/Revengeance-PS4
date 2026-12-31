#!/usr/bin/env python3
"""Checks the package with the game in it (MGR_FULL=1) on a made-up game: python3 scripts/test_full_package.py

Needs setup-linux.sh's toolchain and the port's sources, no game files. About 20 seconds."""
import os
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KIT = REPO / "ps4-kit/scripts"
TOOLS = Path(os.environ.get("OPENORBIS", "/opt/pacbrew/ps4/openorbis")) / "bin/linux"
SOURCES = Path(os.environ.get("MGR_SRC", Path.home() / "mgr-build/src/mgr-nx-deko"))
random.seed(1)


def write(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(random.randbytes(size))
    return path


def files(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class Build:
    """build-mgr.sh pkg with a home folder, a program and a game of its own."""

    def __init__(self, tmp):
        self.home, self.repo, self.game = tmp / "home", tmp / "repo", tmp / "disc of the game"
        self.movies = self.home / "mgr-build/ps3-movies"
        shutil.copytree(REPO / "scripts", self.repo / "scripts")
        shutil.copytree(REPO / "patches/ffmpeg", self.repo / "patches/ffmpeg")
        shutil.copytree(REPO / "ps4-kit", self.home / "ps4-kit")
        (self.home / "ps4kit-build").mkdir()
        write(tmp / "app/sa2_eboot/eboot.bin", 100_000)
        write(self.game / "default.xex", 70_000)
        write(self.game / "media/data000.cpk", 3_000_000)
        write(self.game / "media/data001.cpk", 65_536)
        write(self.game / "media/movie/ev0000.usm", 200_000)
        write(self.game / "media/movie/ev0010.usm", 1)
        write(self.game / "media/sound/movie/en.pck", 50_000)  # a second folder called movie
        write(self.game / "$SystemUpdate/su", 100)
        write(self.game / "nxeart", 100)
        self.env = {**os.environ, "HOME": str(self.home), "PSB": str(self.home / "ps4kit-build"),
                    "MGR_SRC": str(SOURCES), "MGR_APP_BUILD": str(tmp / "app"), "MGR_GAME": str(self.game),
                    "MGR_VERSION": "01.23", "DOTNET_SYSTEM_GLOBALIZATION_INVARIANT": "1"}

    def pkg(self, **env):
        run = subprocess.run(["bash", self.repo / "scripts/build-mgr.sh", "pkg"], env={**self.env, **env},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        return run.returncode, run.stdout

    def unpack(self, name):
        out = Path(tempfile.mkdtemp(dir=self.home))
        package = self.repo / "out" / name
        checked = subprocess.run([TOOLS / "PkgTool.Core", "pkg_validate", package], env=self.env, capture_output=True, text=True)
        assert checked.returncode == 0 and "[OK]" in checked.stdout and "FAIL" not in checked.stdout, checked.stdout
        subprocess.run([TOOLS / "PkgTool.Core", "pkg_extract", package, out], env=self.env, check=True, stdout=subprocess.DEVNULL)
        return files(out / "uroot" if (out / "uroot").is_dir() else out)

    def picture(self, package, name):
        """icon0.png, pic0.png or pic1.png as the PS4 gets it; None: there is none."""
        package, out = self.repo / "out" / package, self.home / "picture"
        listed = subprocess.run([TOOLS / "PkgTool.Core", "pkg_listentries", package], env=self.env, check=True,
                                capture_output=True, text=True).stdout
        for line in listed.splitlines():
            if name.upper().replace(".", "_") in line.split():
                subprocess.run([TOOLS / "PkgTool.Core", "pkg_extractentry", package, line.split()[3], out],
                               env=self.env, check=True, stdout=subprocess.DEVNULL)
                return out.read_bytes()
        return None


def the_game_is_in_the_package(b):
    code, said = b.pkg(MGR_FULL="1")
    assert code == 0, said
    assert "with the game" in said and "PS3's movies" not in said and "don't publish" in said, said
    inside = b.unpack("MGR-v01.23-full.pkg")
    expected = {f"game_root/{n}": d for n, d in files(b.game).items() if n.startswith(("default.xex", "media/"))}
    assert {n: d for n, d in inside.items() if n.startswith("game_root")} == expected
    assert "eboot.bin" in inside
    assert not [p for p in (b.home / "mgr-build/stage/game_root").rglob("*") if p.is_file() and not p.is_symlink()], "copied"
    assert not list((b.home / "ps4kit-build/out").glob("*.pkg")), "a second copy of the package stays"


def the_ps3s_movies_replace_the_games(b):
    movie = write(b.movies / "media/movie/EV0000.usm", 700_000)
    write(b.movies / "media/movie/ev9999.usm", 10)
    code, said = b.pkg(MGR_FULL="1")
    assert code == 0 and "1 of the PS3's movies" in said and "ev9999.usm" in said, said
    inside = b.unpack("MGR-v01.23-full.pkg")
    assert inside["game_root/media/movie/ev0000.usm"] == movie.read_bytes()
    assert inside["game_root/media/movie/ev0010.usm"] == (b.game / "media/movie/ev0010.usm").read_bytes()
    assert not [n for n in inside if "ev9999" in n or "EV0000" in n]
    code, said = b.pkg(MGR_FULL="1", MGR_MOVIES="none")
    assert code == 0 and "PS3's movies" not in said, said
    code, said = b.pkg(MGR_FULL="1", MGR_MOVIES="/not/there")
    assert code != 0 and "/not/there" in said, said


def without_it_the_package_stays_small(b):
    code, said = b.pkg()
    assert code == 0 and "with the game" not in said, said
    assert not [n for n in b.unpack("MGR-v01.23.pkg") if n.startswith("game_root")]


def the_ps3s_pictures_are_in_the_package(b):
    pictures = {n: write(b.home / "mgr-build/pictures" / n, 300_000 + i).read_bytes()
                for i, n in enumerate(("icon0.png", "pic0.png", "pic1.png"))}
    code, said = b.pkg()
    assert code == 0 and "with your own pictures" in said and "don't publish" in said, said
    for name, data in pictures.items():
        assert b.picture("MGR-v01.23.pkg", name) == data, name
    for name in ("icon0.png", "pic1.png"):
        (b.home / "mgr-build/pictures" / name).unlink()
    code, said = b.pkg()
    assert code == 0, said
    assert b.picture("MGR-v01.23.pkg", "pic0.png") == pictures["pic0.png"]
    assert b.picture("MGR-v01.23.pkg", "pic1.png") is None
    assert b.picture("MGR-v01.23.pkg", "icon0.png") not in (None, pictures["icon0.png"])  # the game's cover


def a_game_that_isnt_whole_is_refused(b):
    (b.game / "media/data001.cpk").unlink()
    code, said = b.pkg(MGR_FULL="1")
    assert code != 0 and "data001.cpk" in said and not (b.repo / "out").exists(), said


def an_old_kit_is_refused(b):
    """One from before a git pull would pack the links themselves."""
    (b.home / "ps4-kit/scripts/fix-pkgtool.py").unlink()
    code, said = b.pkg(MGR_FULL="1")
    assert code != 0 and "setup-linux.sh" in said and not (b.repo / "out").exists(), said


def a_full_disk_is_told_before(b):
    with open(b.game / "media/data000.cpk", "r+b") as f:
        f.truncate(shutil.disk_usage(b.home).free + 1_000_000)
    started = time.monotonic()
    code, said = b.pkg(MGR_FULL="1")
    assert code != 0 and "GB free" in said and time.monotonic() - started < 30, said


def big_packages_are_not_refused(b):
    """Whether the toolchain's own PkgTool makes a big package depends on the size of its pictures."""
    fixed = subprocess.run([sys.executable, KIT / "fix-pkgtool.py", TOOLS / "pkgtool", b.home / "fixed"],
                           capture_output=True, text=True)
    assert fixed.returncode == 0, fixed.stderr

    def starts(tool, picture):
        """Does it get past its sums, to the writing?"""
        stage, out = Path(tempfile.mkdtemp(dir=b.home)), Path(tempfile.mkdtemp(dir=b.home))
        write(stage / "eboot.bin", 1000), write(stage / "sce_sys/icon0.png", picture)
        with open(stage / "big.cpk", "wb") as f:
            f.truncate(7_500 << 20)
        written = lambda: any(p.stat().st_blocks > 50_000 for p in out.glob("*.pkg"))
        with open(out / "said", "wb") as said:
            build = subprocess.Popen(["bash", KIT / "make-pkg.sh", stage, "MGRR00001", "Test", "01.00", "MGR", out],
                                     env={**b.env, "PKGTOOL": str(tool)}, stdout=said, stderr=said, start_new_session=True)
            while build.poll() is None and not written():
                time.sleep(.05)
            if build.poll() is None:
                os.killpg(build.pid, signal.SIGKILL)
            build.wait()
        said, begun = (out / "said").read_text(), written()
        shutil.rmtree(out)
        assert begun or "not allocated enough space" in said, said
        return begun

    pictures = range(1000, 500_000, 100_000)
    with ThreadPoolExecutor(2) as pool:
        own = list(pool.map(lambda p: starts(TOOLS / "pkgtool/PkgTool.Core", p), pictures))
        ours = list(pool.map(lambda p: starts(fixed.stdout.strip(), p), pictures))
    assert not all(own), "the toolchain's own tool makes them all: is the fix still needed?"
    assert all(ours), ours


def another_tool_is_left_alone(b):
    other = b.home / "other"
    write(other / "PkgTool.Core", 10), write(other / "LibOrbisPkg.Core.dll", 1000)
    run = subprocess.run([sys.executable, KIT / "fix-pkgtool.py", other, b.home / "fixed2"], capture_output=True, text=True)
    assert run.returncode == 0 and run.stdout.strip() == str(other / "PkgTool.Core") and run.stderr, run
    assert not (b.home / "fixed2").exists()


def main():
    failed = 0
    for test in (the_game_is_in_the_package, the_ps3s_movies_replace_the_games, without_it_the_package_stays_small,
                 the_ps3s_pictures_are_in_the_package, a_game_that_isnt_whole_is_refused, an_old_kit_is_refused,
                 a_full_disk_is_told_before, big_packages_are_not_refused, another_tool_is_left_alone):
        with tempfile.TemporaryDirectory(prefix="mgr-full-") as tmp:
            try:
                test(Build(Path(tmp)))
                print("ok   ", test.__name__.replace("_", " "))
            except Exception as e:  # noqa: BLE001
                failed += 1
                print("FAIL ", test.__name__.replace("_", " "), "\n   ", type(e).__name__, str(e)[-1500:])
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
