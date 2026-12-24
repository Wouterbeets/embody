"""Q12's fast walker, taught to live with slow motors and late senses.

Its senses are repaired first: meaning.py reads any names and units, tilt.py removes a false tilt.
Steering and gait live in walk.h, which the search ran unchanged inside a compiled copy of the world; gait.h holds the numbers it found.
walk.h also measures the body's own delay, from how a lifted foot answers its ankle motors, and acts on where the body will be when a command lands.
"""
import subprocess
from pathlib import Path

from meaning import Meaning
from tilt import Tilt

HERE = Path(__file__).resolve().parent
KEYS = ("x", "y", "z", "vx", "vy", "roll", "pitch", "yaw", "wx", "wy", "wz")
QUICK = 1500        # a fall within this many ticks of standing up blames the leg that carried the first step


class Controller:
    def __init__(self):
        exe = HERE / "walk.so"                  # an ordinary program; the suffix keeps it out of the body's hash
        if not exe.exists():
            subprocess.run(["cc", "-O2", "-ffp-contract=off", "-o", str(exe), str(HERE / "walk.c"), "-lm"], check=True)
        self.proc = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.note, self.walking, self.ticks, self.first, self.lag = None, False, 0, 0, 10.
        self.meaning, self.tilt = Meaning(), Tilt()

    def act(self, raw):
        s = self.meaning.read(raw)
        if s.get("status") != "ok":
            self.note = "off"
            self.tilt.restart()
            if self.walking and self.ticks < QUICK:
                self.first ^= 1
            self.walking = False
            self.proc.stdin.write("r\n")
            return [0.] * 12
        s = self.tilt.fix(s)
        self.note = f"walk, {self.lag:.0f} ms late"
        if not self.meaning.known:
            self.note += f", new format, unread {self.meaning.unread}"
        if any(self.tilt.bias):
            self.note += ", tilt off by {:.3f} {:.3f}".format(*self.tilt.bias)
        start = "" if self.walking else f"s{self.first} "
        self.ticks = self.ticks + 1 if self.walking else 1
        self.walking = True
        numbers = [s[k] for k in KEYS] + list(s["q"]) + list(s["dq"]) + list(s["goal"]) + list(s["contact"])
        self.proc.stdin.write(start + " ".join(repr(float(v)) for v in numbers) + "\n")
        self.proc.stdin.flush()
        *u, self.lag = map(float, self.proc.stdout.readline().split())
        return u
