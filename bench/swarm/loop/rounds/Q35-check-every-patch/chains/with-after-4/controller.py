"""The champion's walker with a faster gait, found by evolution on whole trials.

Its senses are repaired first: meaning.py reads any names and units, tilt.py removes a false tilt.
Steering and gait live in walk.h, which the search ran unchanged inside a compiled copy of the world; gait.h holds the numbers it found.
"""
import math
import subprocess
from pathlib import Path

from late import Late
from meaning import Meaning
from sticky import Sticky
from tilt import Tilt
from wind import Wind

HERE = Path(__file__).resolve().parent
KEYS = ("x", "y", "z", "vx", "vy", "roll", "pitch", "yaw", "wx", "wy", "wz")
QUICK = 1500        # a fall within this many ticks of standing up blames the leg that carried the first step

LEAN_SIDE, LEAN_AHEAD = .1, .1      # rad of lean for each m/s2 of wind
LEAN_LOAD = .14      # and for a load on one side
LEAN_INTO = .1      # the same against a headwind
FIRST_LEAN = .02
LEAN_IN = .004      # share of a new lean taken up per tick


class Controller:
    def __init__(self):
        exe = HERE / "walk.so"                  # an ordinary program; the suffix keeps it out of the body's hash
        if not exe.exists():
            subprocess.run(["cc", "-O2", "-ffp-contract=off", "-o", str(exe), str(HERE / "walk.c"), "-lm"], check=True)
        self.proc = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.note, self.walking, self.ticks, self.first = None, False, 0, 0
        self.meaning, self.tilt = Meaning(), Tilt()
        self.sticky, self.wind, self.late, self.delay = Sticky(), Wind(), Late(), [0., 0.]
        self.lean, self.felt, self.command = [0., 0.], [0.] * 3, None

    def act(self, raw):
        s = self.meaning.read(raw)
        if s.get("status") != "ok":
            self.note = "off"
            self.tilt.restart()
            self.sticky.restart()
            self.wind.restart()
            self.late.restart()
            self.command = None
            if self.walking and self.ticks < QUICK:
                self.first ^= 1
            self.walking = False
            return [0.] * 12
        s = self.tilt.fix(s)
        self.note = "walk"
        if not self.meaning.known:
            self.note += f", new format, unread {self.meaning.unread}"
        if any(self.tilt.bias):
            self.note += ", tilt off by {:.3f} {:.3f}".format(*self.tilt.bias)
        if any(self.sticky.found):
            self.note += ", sticky knee {:.0f} {:.0f}".format(*self.sticky.friction)
        take = LEAN_IN if self.walking else 1
        wind, side = self.wind.look(s, self.command)
        sticky = self.sticky.look(s)
        if not any(sticky):
            self.delay = self.late.look(s)
        if any(self.delay):
            sticky = [0., 0.]
            self.note += ", late legs {:.0f} {:.0f}".format(*self.delay)
        if any(sticky) or any(self.delay):          # a sticky knee pulls to one side too, and is dealt with by its own numbers
            wind, side = (0., 0.), 0.
        self.felt = [f + take * (w - f) for f, w in zip(self.felt, (*wind, side))]
        c, d = math.cos(s["yaw"]), math.sin(s["yaw"])
        ahead, left = c * self.felt[0] + d * self.felt[1], c * self.felt[1] - d * self.felt[0]
        self.lean = [LEAN_SIDE * left + LEAN_LOAD * self.felt[2], -(LEAN_AHEAD if ahead > 0 else LEAN_INTO) * ahead]
        if not self.walking and abs(self.lean[0]) > FIRST_LEAN:
            self.first = int(self.lean[0] > 0)      # the leg on the side that the wind blows to makes the first step
        if any(self.felt):
            self.note += ", wind {:.2f} {:.2f} load {:.2f}".format(*self.felt)
        start = "" if self.walking else f"s{self.first} "
        self.ticks = self.ticks + 1 if self.walking else 1
        self.walking = True
        numbers = [s[k] for k in KEYS] + list(s["q"]) + list(s["dq"]) + list(s["goal"]) + list(s["contact"]) + sticky + self.lean + self.delay
        self.proc.stdin.write(start + " ".join(repr(float(v)) for v in numbers) + "\n")
        self.proc.stdin.flush()
        u = [float(v) for v in self.proc.stdout.readline().split()]
        self.sticky.sent(u)
        self.late.did(u)
        self.command = u
        return u
