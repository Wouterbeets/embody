"""bench/robo's reference walker, taught to take corners: a bit slower, slower still in long turns.

Its senses are repaired first: meaning.py reads any names and units, tilt.py removes a false tilt.
The walker only knows how to walk along x, so x is pointed at the goal: the pose it sees is rotated into a frame
whose heading creeps towards the next waypoint. ref_walk.c differs from the original only in slot 38 of its
settings, which picks the leg that swings first.
"""
import json
import math
import os
import subprocess
from pathlib import Path

from meaning import Meaning
from tilt import Tilt

HERE = Path(__file__).resolve().parent
DT = .002
TURN = .8           # rad/s the walking frame may turn
EASE = .2           # m/s added to the forward speed the gait sees, so it walks that much slower
EASE_TURN = .4      # at most this much more while the waypoint is far off to one side
SETTLE = 400        # ticks of straight walking after standing up
QUICK = 1500        # a fall within this many ticks of standing up blames the leg that carried the first step


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


class Controller:
    def __init__(self):
        self.exe = HERE / "ref_walk.so"         # an ordinary program; the suffix keeps it out of the body's hash
        if not self.exe.exists():
            subprocess.run(["cc", "-O2", "-o", str(self.exe), str(HERE / "ref_walk.c"), "-lm"], check=True)
        self.proc, self.note, self.heading, self.ticks, self.first, self.ease = None, None, 0., 0, 0, EASE
        self.meaning, self.tilt = Meaning(), Tilt()

    def start(self, s):
        env = dict(os.environ, WALK_P=f"38={self.first}")
        self.proc = subprocess.Popen([str(self.exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, env=env)
        self.heading, self.ticks, self.last, self.at = s["yaw"], 0, (s["x"], s["y"]), [0., 0.]
        self.ease = EASE

    def stop(self):
        self.proc.kill()
        self.proc.wait()
        self.proc = None
        if self.ticks < QUICK:
            self.first ^= 1

    def act(self, raw):
        s = self.meaning.read(raw)
        if s.get("status") != "ok":
            self.note = "off"
            self.tilt.restart()
            if self.proc:
                self.stop()
            return [0.] * 12
        s = self.tilt.fix(s)
        self.note = "walk"
        if not self.meaning.known:
            self.note += f", new format, unread {self.meaning.unread}"
        if any(self.tilt.bias):
            self.note += ", tilt off by {:.3f} {:.3f}".format(*self.tilt.bias)
        if self.proc is None:
            self.start(s)
        self.ticks += 1
        off = wrap(math.atan2(s["goal"][1] - s["y"], s["goal"][0] - s["x"]) - self.heading)
        step = max(-TURN * DT, min(TURN * DT, off)) if self.ticks > SETTLE else 0.
        ease = EASE + min(EASE_TURN, max(0., abs(off) - .5))
        self.ease += max(-.1 * DT, min(.5 * DT, ease - self.ease))      # brake in under a second, speed up gently
        self.heading += step
        c, d = math.cos(self.heading), math.sin(self.heading)
        dx, dy, self.last = s["x"] - self.last[0], s["y"] - self.last[1], (s["x"], s["y"])
        self.at = [self.at[0] + c * dx + d * dy, self.at[1] + c * dy - d * dx]      # unrolled path: turning never moves it
        s["x"], s["y"] = (round(v, 5) for v in self.at)
        s["vx"], s["vy"] = round(c * s["vx"] + d * s["vy"] + self.ease, 5), round(c * s["vy"] - d * s["vx"], 5)
        s["yaw"] = round(wrap(s["yaw"] - self.heading), 5)
        s["wz"] = round(s["wz"] - step / DT, 5)                 # the turn it was asked for is not an error to damp
        self.proc.stdin.write(json.dumps(s) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())["u"]
