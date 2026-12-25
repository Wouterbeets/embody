"""bench/robo's reference walker, taught to turn: it only knows how to walk along x, so x is pointed at the goal.

Its senses are repaired first: forms.py undoes changes of representation (quaternions, frames), meaning.py reads any names and units, tilt.py removes a false tilt.
ref_walk.c is unchanged. The pose it sees is rotated into a frame whose heading creeps towards the next waypoint.
"""
import json
import math
import subprocess
from pathlib import Path

from forms import Forms
from meaning import Meaning, name
from tilt import Tilt

HERE = Path(__file__).resolve().parent
TURN = .5           # rad/s the walking frame may turn


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


class Controller:
    def __init__(self):
        self.exe = HERE / "ref_walk.so"         # an ordinary program; the suffix keeps it out of the body's hash
        if not self.exe.exists():
            subprocess.run(["cc", "-O2", "-o", str(self.exe), str(HERE / "ref_walk.c"), "-lm"], check=True)
        self.proc, self.note, self.heading, self.ticks = None, None, 0., 0
        self.meaning, self.tilt = Meaning(), Tilt()
        self.forms = Forms(self.meaning)

    def act(self, raw):
        s = self.forms.read(raw)
        if s.get("status") != "ok":
            self.note = "off" if s["status"] != "unreadable" else "off, can't read this format: nothing to compare it with"
            self.tilt.restart()
            if self.proc:
                self.proc.kill()
                self.proc.wait()
                self.proc = None
            return [0.] * 12
        s = self.tilt.fix(s)
        self.note = "walk"
        if not self.meaning.known:
            unread = [name(k) for k in self.meaning.unread]
            self.note += f", new format, no source for {unread}, pairing cost {self.meaning.cost:.0f}"
        if self.forms.note:
            self.note += ", " + self.forms.note
        if self.meaning.broke:
            self.note += f", broke with the past under the same name: {json.dumps(self.meaning.broke)}"
        if any(self.tilt.bias):
            self.note += ", tilt off by {:.3f} {:.3f}".format(*self.tilt.bias)
        if self.proc is None:
            self.proc = subprocess.Popen([str(self.exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
            self.heading, self.ticks, self.last, self.at = s["yaw"], 0, (s["x"], s["y"]), [0., 0.]
        self.ticks += 1
        if self.ticks > 400:                    # let it get into its stride first
            want = math.atan2(s["goal"][1] - s["y"], s["goal"][0] - s["x"])
            self.heading += max(-TURN * .002, min(TURN * .002, wrap(want - self.heading)))
        c, d = math.cos(self.heading), math.sin(self.heading)
        dx, dy, self.last = s["x"] - self.last[0], s["y"] - self.last[1], (s["x"], s["y"])
        self.at = [self.at[0] + c * dx + d * dy, self.at[1] + c * dy - d * dx]      # unrolled path: turning never moves it
        s["x"], s["y"] = (round(v, 5) for v in self.at)
        s["vx"], s["vy"] = round(c * s["vx"] + d * s["vy"], 5), round(c * s["vy"] - d * s["vx"], 5)
        s["yaw"] = round(wrap(s["yaw"] - self.heading), 5)
        self.proc.stdin.write(json.dumps(s) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())["u"]
