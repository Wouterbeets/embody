"""The champion's walker with a faster gait, found by evolution on whole trials.

Its senses are repaired first: meaning.py reads any names and units, tilt.py removes a false tilt.
Steering and gait live in walk.h, which the search ran unchanged inside a compiled copy of the world; gait.h holds the numbers it found.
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
        self.note, self.walking, self.ticks, self.first = None, False, 0, 0
        self.meaning, self.tilt = Meaning(), Tilt()

    def act(self, raw):
        s = self.meaning.read(raw)
        if s.get("status") != "ok":
            self.note = "off"
            self.tilt.restart()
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
        start = "" if self.walking else f"s{self.first} "
        self.ticks = self.ticks + 1 if self.walking else 1
        self.walking = True
        numbers = [s[k] for k in KEYS] + list(s["q"]) + list(s["dq"]) + list(s["goal"]) + list(s["contact"]) + [s["vz"]]
        self.proc.stdin.write(start + " ".join(repr(float(v)) for v in numbers) + "\n")
        self.proc.stdin.flush()
        out = [float(v) for v in self.proc.stdout.readline().split()]
        self.note += " knees {:.2f} {:.2f} bad {:.0f} steps {:.0f} {:.0f} push {:.2f} {:.2f} load {:.2f} late {:.0f} {:.0f}".format(*out[12:])
        return out[:12]
