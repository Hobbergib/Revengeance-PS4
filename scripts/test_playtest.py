#!/usr/bin/env python3
"""Checks playtest.py with a made-up game in place of the PC version: python3 scripts/test_playtest.py"""
import atexit
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from pathlib import Path

import playtest

HERE = Path(__file__).resolve().parent

# Talks like app/mgr_src/mgr_test_pad.cpp and logs like the port. FAKE says what is wrong with it.
GAME = r'''#!/usr/bin/env python3
import os, signal, socket, sys, threading, time
options = dict(a[2:].split("=", 1) for a in sys.argv[1:])
fake, log = os.environ.get("FAKE", ""), open(options["log_file"], "w", buffering=1)
say = lambda text, level="info": log.write(f"[2026-12-30 12:00:00.000] [{level}] [core] [t1] {text}\n")
if fake == "deaf": signal.signal(signal.SIGTERM, signal.SIG_IGN)
say("saves: " + ",".join(sorted(os.listdir(options["user_data_root"]))))
open(options["user_data_root"] + "/new", "w").close()
say("keyboard " + options["mnk_mode"])
server = socket.socket(socket.AF_UNIX); server.bind(options["mgr_test_socket"]); server.listen(1)
def title():
    time.sleep(.3)
    say(r"[movie] media\movie_ui\Title_Alpha_s.usm: opened (3.1 MB)")
    pace = "[pace] 10.0 s at 720p: {} frames ({} fps), 9 late, 6 of them by two refreshes or more, longest {} ms; a"
    say(pace.format(600, "60.00", "20.0"))
    say(pace.format(400, "40.00", "224.0"))
    if fake == "flood": log.write("x" * 60_000_000)
    if fake == "error": say("Could not read 12 of it", "error"); say("Could not read 13 of it", "error")
threading.Thread(target=title, daemon=True).start()
shots = 0
while True:
    script = server.accept()[0]
    for line in script.makefile():
        say("got " + line.strip())
        word = line.split()
        if word[0] == "pad" and int(word[1], 16) & 0x1000:
            if fake == "crash": os.kill(os.getpid(), signal.SIGSEGV)
            say("[save] XamContentCreate root 'save' content 'GameData_00'")
        if word[0] == "shot":
            shots += fake != "frozen"
            row = bytes(30) if fake == "black" else bytes((shots + 7 * i) % 256 for i in range(30))
            with open(line.strip()[5:], "wb") as f: f.write(b"P6\n10 4\n255\n" + row * 4)
        script.sendall(b"ok\n")
'''

ROUTE = '''
# a comment
wait "Title_Alpha_s" 5
picture title   # another
press options
until "GameData_0" 5 press cross
stick left 0 1 0.1
press l3+r3 0.1; pause 0.1
play 3
picture end
'''


class Home:
    def __init__(self, fake="", route=ROUTE, built=True):
        self.path = Path(tempfile.mkdtemp())
        atexit.register(shutil.rmtree, self.path)
        self.mgr = self.path / "mgr-build"
        (self.mgr / "build-pc").mkdir(parents=True)
        (self.mgr / "game").mkdir()
        (self.mgr / "game/default.xex").write_text("")
        (self.mgr / "pc/user").mkdir(parents=True)
        (self.mgr / "pc/user/GameData_00").write_text("mine")
        (self.path / "route").write_text(route)
        if built:
            (self.mgr / "build-pc/sa2").write_text(GAME)
            (self.mgr / "build-pc/sa2").chmod(0o755)
        self.environment = {**os.environ, "HOME": str(self.path), "FAKE": fake, "PLAYTEST_STILL": "0.5"}

    def run(self, *arguments):
        """The exit code and what it says"""
        r = subprocess.run([sys.executable, HERE / "playtest.py", *arguments], env=self.environment, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        return r.returncode, r.stdout

    def test(self):
        return self.run("--route", str(self.path / "route"))

    def log(self):
        return (self.mgr / "pc-test/run.log").read_text()


def png(path):
    """Width, height and the pixels of a picture without filters"""
    data, at, parts = path.read_bytes(), 8, {}
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        assert struct.unpack(">I", data[at + 8 + size:at + 12 + size])[0] == zlib.crc32(kind + body), path
        parts[kind], at = body, at + 12 + size
    width, height, *form = struct.unpack(">IIBBBBB", parts[b"IHDR"])
    assert form == [8, 2, 0, 0, 0] and b"IEND" in parts, path
    raw = zlib.decompress(parts[b"IDAT"])
    rows = [raw[y * (width * 3 + 1):(y + 1) * (width * 3 + 1)] for y in range(height)]
    assert all(row[0] == 0 for row in rows), path
    return width, height, b"".join(row[1:] for row in rows)


def a_good_run():
    home = Home()
    code, said = home.test()
    assert code == 0 and "PASSED" in said, said
    assert said.strip() in (home.mgr / "pc-test/report.txt").read_text(), "the report is kept"
    assert "50.0 fps" in said and "224 ms" in said, said
    log = home.log()
    assert "keyboard false" in log, "the owner can go on typing"
    for line in ("got pad 10 0 0 0 0 0 0", "got pad 1000 0 0 0 0 0 0", "got pad 0 0 0 0 32767 0 0", "got pad c0 0 0"):
        assert line in log, line
    assert log.rstrip().rfind("got pad 0 0 0 0 0 0 0") > log.rfind("got pad c0"), "the buttons are let go"
    names = sorted(p.name for p in (home.mgr / "pc-test/pictures").iterdir())
    assert "01-title.png" in names and names[-1].endswith("-end.png") and all(n.endswith(".png") for n in names), names
    width, height, pixels = png(home.mgr / "pc-test/pictures/01-title.png")
    assert (width, height) == (10, 4) and pixels == bytes((1 + 7 * i) % 256 for i in range(30)) * 4


def own_saves_are_never_touched():
    home = Home()
    assert home.test()[0] == 0 and "saves: GameData_00\n" in home.log()
    assert [p.name for p in (home.mgr / "pc/user").iterdir()] == ["GameData_00"]
    assert home.test()[0] == 0 and "saves: GameData_00\n" in home.log(), "each test starts from a new copy"


def broken_games_are_found():
    for fake, expected in {"crash": "the game ended by itself", "error": "2 times: Could not read 12 of it",
                           "black": "picture title: the picture is all one colour", "frozen": "play 3: the picture st",
                           "deaf": "didn't close", "flood": "the log is flooded"}.items():
        home = Home(fake)
        code, said = home.test()
        assert code == 1 and "FAILED" in said and expected in said, f"{fake}: {said}"
        assert not (home.mgr / "pc-test/pad").exists(), fake
        assert "Traceback" not in said, said


def a_line_that_never_comes():
    code, said = Home(route='wait "Title" 5\nwait "Never" 1\npicture x').test()
    assert code == 1 and 'wait "Never" 1' in said and "Traceback" not in said, said


def mistakes_in_the_route():
    for route in ("jump 3", "press fire", "press", "pause soon", "until \"x\" 3 dance", 'wait "open'):
        home = Home(route="pause 0\n" + route)
        code, said = home.test()
        assert code == 2 and "line 2" in said and "Traceback" not in said, said
        assert not (home.mgr / "pc-test/run.log").exists(), "the game isn't started for nothing"


def step_by_step():
    home = Home()
    code, said = home.run("do", "press cross")
    assert code == 2 and "start" in said, said
    assert home.run("start")[0] == 0
    code, said = home.run("start")
    assert code == 2 and "open" in said, said
    code, said = home.run("do", 'press circle; picture here')
    assert code == 0 and "here.png" in said, said
    assert home.run("do", "picture there")[0] == 0
    names = sorted(p.name for p in (home.mgr / "pc-test/pictures").iterdir())
    assert names == ["01-here.png", "02-there.png"], names
    code, said = home.run("stop")
    assert code == 0 and "PASSED" in said and "got pad 2000" in home.log(), said
    assert home.run("stop")[0] == 2


def without_a_build():
    code, said = Home(built=False).test()
    assert code == 2 and "build-mgr.sh pc" in said and "Traceback" not in said, said


def play_goes_on_after_a_death():
    """MISSION FAILED as the game reads it: up goes to Continue and down to Quit, and then it doesn't look at cross"""
    quits, waited, longest = False, 0, 0
    for buttons, (_, y), _, seconds in islice(playtest.presses(), 5000):
        waited += seconds + 0.1
        if abs(y) > 0.2:
            quits = y < 0
        elif "cross" in buttons:
            assert not quits, "it quits the game"
            waited, longest = 0, max(longest, waited)
    assert max(longest, waited) < 10, f"{max(longest, waited):.0f} seconds without going on"


def the_route_in_the_repository():
    assert playtest.read_steps((HERE / "playtest.txt").read_text())


if __name__ == "__main__":
    tests = [a_good_run, own_saves_are_never_touched, broken_games_are_found, a_line_that_never_comes,
             mistakes_in_the_route, step_by_step, without_a_build, play_goes_on_after_a_death,
             the_route_in_the_repository]
    failed = 0
    with ThreadPoolExecutor() as pool:
        for test, job in [(t, pool.submit(t)) for t in tests]:
            error = job.exception()
            print("FAIL" if error else "ok  ", test.__name__.replace("_", " "))
            if error:
                print(f"     {error!r}"[:1500])
            failed += error is not None
    sys.exit(f"{failed} failed" if failed else 0)
