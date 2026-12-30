#!/usr/bin/env python3
"""Plays the PC version by itself, takes pictures and checks the log. After scripts/build-mgr.sh pc, on the desktop:

  python3 scripts/playtest.py                      the whole test (playtest.txt); any setting of mgr.toml can follow
  python3 scripts/playtest.py start                or step by step: open the game,
  python3 scripts/playtest.py do "press cross; picture menu"    play a little, as often as you like,
  python3 scripts/playtest.py stop                 close it and check the log

It uses a copy of your saves. Everything is in ~/mgr-build/pc-test: report.txt, pictures and run.log. The code it ends
with: 0 = passed, 1 = failed, 2 = the test couldn't start.

The steps, one or more in a line with ; between them:
  press BUTTONS [SECONDS]            cross circle square triangle l1 r1 l2 r2 l3 r3 options touchpad up down left right;
                                     together: l3+r3
  stick left|right X Y SECONDS       from -1 to 1; 0 1 is forwards
  pause SECONDS
  picture NAME                       fails if it is all one colour
  wait "TEXT" SECONDS                until the log says so, from where the last one found its text
  until "TEXT" SECONDS STEP          the same, and does the step about once a second
  play SECONDS                       runs, jumps and attacks at random, and goes on after MISSION FAILED; fails if the
                                     picture stands still
"""
import argparse
import os
import random
import re
import select
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
MGR = Path.home() / "mgr-build"
TEST = MGR / "pc-test"
PAD, LOG, PICTURES, REPORT, FOUND = (TEST / n for n in ("pad", "run.log", "pictures", "report.txt", "found"))
STILL = float(os.environ.get("PLAYTEST_STILL", 20))  # seconds a picture may stay the same or in one colour
FLOOD = 50_000_000  # bytes of log: an error in every frame

BUTTONS = {"up": 0x1, "down": 0x2, "left": 0x4, "right": 0x8, "options": 0x10, "touchpad": 0x20, "l3": 0x40, "r3": 0x80,
           "l1": 0x100, "r1": 0x200, "cross": 0x1000, "circle": 0x2000, "square": 0x4000, "triangle": 0x8000}


class Failure(Exception):
    """The game did something wrong"""


class Mistake(Exception):
    """The test can't be done like this"""


def say(text):
    print(text, flush=True)
    with REPORT.open("a") as f:
        f.write(text + "\n")


# The steps: each is a function of the game.

def pad(buttons="", left=(0, 0), right=(0, 0)):
    names = buttons.split("+") if buttons else []
    held = sum(BUTTONS[n] for n in set(names) - {"l2", "r2"})
    sticks = (round(max(-1, min(1, float(v))) * 32767) for v in (*left, *right))
    return " ".join(["pad", f"{held:x}", *(str(255 * (t in names)) for t in ("l2", "r2")), *map(str, sticks)])


def hold(what, seconds):
    def step(game):
        game.ask(what)
        game.sleep(seconds)
        game.ask(pad())
        game.sleep(0.1)
    return step


def press(buttons, seconds="0.1"):
    return hold(pad(buttons), float(seconds))


def stick(which, x, y, seconds):
    return hold(pad(**{{"left": "left", "right": "right"}[which]: (x, y)}), float(seconds))


def pause(seconds):
    seconds = float(seconds)
    return lambda game: game.sleep(seconds)


def picture(name):
    if "/" in name:
        raise ValueError

    def step(game):
        end = time.monotonic() + STILL
        while True:
            width, height, pixels = shot = game.look()
            one_colour = all(max(pixels[c::3]) - min(pixels[c::3]) < 16 for c in range(3))
            if not one_colour or time.monotonic() > end:
                break
            game.sleep(0.5)
        keep(name, *shot)
        if one_colour:
            raise Failure("the picture is all one colour")
    return step


def wait(text, seconds):
    return until(text, seconds, "pause", "0")


def until(text, seconds, *step):
    seconds, step = float(seconds), read_step(step)

    def repeat(game):
        end = time.monotonic() + seconds
        while not game.said(text):
            if time.monotonic() > end:
                raise Failure(f'the log didn\'t say "{text}"')
            step(game)
            again = time.monotonic() + 1
            while time.monotonic() < again and not game.said(text, keep_place=True):
                game.sleep(0.1)
    return repeat


def presses():
    """What play does: (buttons, left stick, right stick, seconds) without an end, the same each time

    MISSION FAILED needs a cross without the stick to go on: up hides the cross, and down goes to Quit."""
    chance = random.Random(1)
    buttons = ["", "r1", "r1", "square", "square", "triangle", "cross", "l1"]
    while True:
        chance.shuffle(buttons)
        for button in buttons:
            left = (0, 0) if button == "cross" else (chance.uniform(-1, 1), chance.uniform(0, 1))
            yield button, left, (chance.uniform(-0.5, 0.5), 0), chance.uniform(0.1, 0.6)


def play(seconds):
    seconds = float(seconds)

    def step(game):
        player = presses()
        now = time.monotonic()
        end, next_look, changed, last = now + seconds, now, now, None
        while (now := time.monotonic()) < end:
            if now >= next_look:
                shot = game.look()
                if shot != last:
                    last, changed = shot, now
                    keep("play", *shot)
                elif now - changed >= STILL:
                    raise Failure(f"the picture stands still for {now - changed:.0f} seconds")
                next_look = now + STILL / 2
            *what, how_long = next(player)
            hold(pad(*what), how_long)(game)
    return step


STEPS = {f.__name__: f for f in (press, stick, pause, picture, wait, until, play)}


def read_step(words):
    return STEPS[words[0]](*words[1:])


def read_steps(text):
    """[(the line, its steps)]"""
    lines = []
    for number, line in enumerate(text.splitlines(), 1):
        try:
            lexer = shlex.shlex(line, posix=True, punctuation_chars=";")
            lexer.whitespace_split = True
            steps, words = [], []
            for word in [*lexer, ";"]:
                if word.strip(";"):
                    words.append(word)
                elif words:
                    steps.append(read_step(words))
                    words = []
        except (KeyError, TypeError, ValueError):
            raise Mistake(f"line {number} is no step: {line.strip()}") from None
        if steps:
            lines.append((re.sub(r"\s+#.*", "", line.strip()), steps))
    return lines


# The pictures

def keep(name, width, height, pixels):
    def part(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = b"".join(b"\0" + pixels[at:at + width * 3] for at in range(0, len(pixels), width * 3))
    path = PICTURES / f"{len(list(PICTURES.iterdir())) + 1:02}-{name}.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
                     part(b"IDAT", zlib.compress(rows, 3)) + part(b"IEND", b""))
    say(f"         {path.name}")


# The game

class Game:
    """The open game: app/mgr_src/mgr_test_pad.cpp in the port listens on PAD."""

    def __init__(self):
        self.pad = socket.socket(socket.AF_UNIX)
        self.pad.settimeout(10)
        self.pad.connect(str(PAD))
        pid = struct.unpack("3i", self.pad.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
        self.process = os.pidfd_open(pid)
        self.answers = self.pad.makefile()

    def ended(self, seconds=0.0):
        return bool(select.select([self.process], [], [], seconds)[0])

    def sleep(self, seconds):
        if self.ended(seconds):
            raise Failure("the game ended by itself")
        if LOG.stat().st_size > FLOOD:
            raise Failure("the log is flooded")

    def ask(self, line):
        try:
            self.pad.sendall(line.encode() + b"\n")
            answer = self.answers.readline().strip()
        except TimeoutError:
            raise Failure("the game doesn't answer") from None
        except OSError:
            answer = ""
        if answer != "ok":
            raise Failure(answer or "the game ended by itself")

    def look(self):
        file = TEST / "shot.ppm"
        self.ask(f"shot {file}")
        _, size, _, pixels = file.read_bytes().split(b"\n", 3)
        file.unlink()
        return *map(int, size.split()), pixels

    def said(self, text, keep_place=False):
        place = int(FOUND.read_text())
        with LOG.open("rb") as f:
            f.seek(place)
            at = f.read().find(text.encode())
        if at >= 0 and not keep_place:
            FOUND.write_text(str(place + at + len(text.encode())))
        return at >= 0

    def close(self):
        """False if it had to be killed"""
        signal.pidfd_send_signal(self.process, signal.SIGTERM)
        for _ in range(100):
            if self.ended(0.1):
                return True
            if LOG.stat().st_size > FLOOD:
                break
        signal.pidfd_send_signal(self.process, signal.SIGKILL)
        self.ended(10)
        return False


def start(settings):
    if PAD.exists():
        raise Mistake("the game of the last test is still open: playtest.py stop")
    for path, command in ((MGR / "build-pc/sa2", "bash scripts/build-mgr.sh pc"), (MGR / "game/default.xex", None)):
        if not path.exists():
            raise Mistake(f"no {path}" + (f": {command}" if command else ""))
    shutil.rmtree(TEST, ignore_errors=True)
    PICTURES.mkdir(parents=True)
    FOUND.write_text("0")
    if (MGR / "pc/user").is_dir():
        shutil.copytree(MGR / "pc/user", TEST / "user", symlinks=True)
    options = {"mgr_test_socket": PAD, "mgr_skip_logos": "true", "mnk_mode": "false",
               "log_max_file_size_mb": FLOOD * 2 // 1_000_000, "log_max_files": 1}
    options = [f"--{name}={value}" for name, value in options.items()
               if not any(s.startswith(f"--{name}=") for s in settings)]
    with (TEST / "output.txt").open("w") as output:
        game = subprocess.Popen(["bash", HERE / "run-pc.sh", *options, *settings], stdin=subprocess.DEVNULL,
                                stdout=output, stderr=output, start_new_session=True,
                                env={**os.environ, "MGR_PC": str(TEST)})
    for _ in range(600):
        if game.poll() is not None:
            raise Mistake("the game didn't start:\n" + (TEST / "output.txt").read_text()[-2000:])
        if PAD.exists() and LOG.exists():
            try:
                return Game()
            except ConnectionRefusedError:  # not listening yet
                pass
        time.sleep(0.1)
    game.kill()
    raise Mistake("the game has no test controller: bash scripts/build-mgr.sh pc")


def do(game, lines):
    """What went wrong, or None"""
    began = time.monotonic()
    for line, steps in lines:
        say(f"{time.monotonic() - began:5.0f} s  {line}")
        try:
            for step in steps:
                step(game)
        except Failure as failure:
            return f"{line}: {failure}"
    return None


def check_log():
    """What is wrong in the log, and the speed"""
    wrong, counts, frames, seconds, slowest, longest = {}, {}, 0, 0.0, None, 0.0
    with LOG.open(errors="replace") as f:
        for line in f:
            if re.search(r"\[(error|critical)\]|DIFFERENCE|\b[1-9]\d* WRONG", line):
                text = re.sub(r"^(\[[^]]*\] *)+", "", line).strip()[:300]
                kind = re.sub(r"[0-9A-Fa-f]*\d[0-9A-Fa-f]*", "", text)
                wrong.setdefault(kind, text)
                counts[kind] = counts.get(kind, 0) + 1
            elif m := re.search(r"\[pace\] ([\d.]+) s .*?: (\d+) frames .*longest ([\d.]+) ms", line):
                frames, seconds = frames + int(m[2]), seconds + float(m[1])
                speed = int(m[2]) / float(m[1])
                slowest, longest = min(speed, slowest or speed), max(longest, float(m[3]))
    problems = [f"in the log, {counts[kind]} times: {text}" for kind, text in wrong.items()]
    if len(problems) > 20:
        problems[20:] = [f"and {len(problems) - 20} other errors in the log"]
    if not seconds:
        return problems, "no speed in the log"
    return problems, (f"{frames / seconds:.1f} fps on average, {slowest:.1f} in the slowest 10 seconds, longest frame "
                      f"{longest:.0f} ms")


def finish(game, problems):
    if game and not game.ended() and not game.close():
        problems.append("the game didn't close and had to be stopped")
    PAD.unlink(missing_ok=True)
    more, speed = check_log()
    problems += more
    say("\n" + ("FAILED" if problems else "PASSED"))
    for problem in problems:
        say(f"- {problem}")
    say(f"Speed: {speed}\nLook at the pictures too: {PICTURES}\nThe log: {LOG}")
    return 1 if problems else 0


def connect():
    if not PAD.exists():
        raise Mistake("no game is open: playtest.py start")
    try:
        return Game()
    except ConnectionRefusedError:
        return None  # it ended


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", nargs="?", choices=["start", "do", "stop"])
    p.add_argument("steps", nargs="?", default="")
    p.add_argument("--route", type=Path, default=HERE / "playtest.txt", help="another file with steps")
    a, settings = p.parse_known_args()
    if any(not re.fullmatch(r"--\w+=.*", s) for s in settings):
        p.error("a setting is --name=value")
    try:
        if a.what == "start":
            start(settings)
            say(f"The game is open. Pictures go to {PICTURES}")
            return 0
        if a.what == "do":
            lines = read_steps(a.steps)
            game = connect()
            problem = do(game, lines) if game else "the game ended by itself"
            if problem:
                say(f"FAILED: {problem}")
            return 1 if problem else 0
        if a.what == "stop":
            game = connect()
            return finish(game, [] if game else ["the game ended by itself"])
        lines = read_steps(a.route.read_text())
        game, problems = start(settings), ["the test was stopped"]
        try:
            problem = do(game, lines)
            problems = [problem] if problem else []
        finally:
            code = finish(game, problems)
        return code
    except Mistake as mistake:
        print(mistake, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
