"""Notice that it isn't working, and change something. Sits between the outcomes of the attempts and the choice of the next one.

mode (rethink.json)
  sense   only the outcome: after a hand has been at a drawer the eye starts afresh there, so the next reach goes to where the drawer now stands
  rule    sense, and two attempts with the same outcome strike that motion; when nothing is left, or nothing helps, the aim moves, then the target
  mind    sense, and two such attempts ask a mind for one change (task.stuck out, task.advice in); the body keeps trying meanwhile
Works on the tasks in TASKS and leaves every other one alone.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from robot_core import Frame

TASKS = ("OpenDrawer", "TurnOnSinkFaucet")
SAME = 0.16             # m: a sighting this close to the side of the last aim is the same thing
MOVED = 0.04            # m a drawer must stand further out, or less far, to count as moved
WIDE_OPEN = 0.20        # m out: another pull that adds nothing means this drawer is open and it was not the one
DULL = 4                # attempts on one thing without progress before the aim moves
AIMS = {"OpenDrawer": ((0, 0, 0), (0, 0, -0.018), (0, 0, 0.018), (0.02, 0, 0), (-0.02, 0, 0)),
        "TurnOnSinkFaucet": ((0, 0, 0), (0, 0.02, 0), (0, 0.02, -0.015), (0, 0, 0.015), (-0.015, 0.01, 0))}
MOST = {"aim": (0.06, 0.06, 0.06), "stance": (0.12, 0.12)}      # a mind may ask for no more than this


def base(sid):
    return sid[:-2] if sid.endswith("_m") else sid


class Rethink:
    def __init__(self, path=Path(__file__).with_name("rethink.json")):
        self.mode = json.loads(path.read_text())["mode"]
        self.reset("")

    def reset(self, task):
        self.task, self.tries, self.events = task, [], []
        self.struck, self.gone = {}, []         # motion -> why it is off the list; places of targets given up
        self.aim, self.aims, self.stance = (0.0, 0.0, 0.0), 0, (0.0, 0.0)
        self.first = None                       # where this target was first aimed at: how far out it stands is counted from there
        self.dull, self.asked, self.wish = 0, 0, None
        self.goal = None                        # a place to work at that no sighting may argue with

    @property
    def on(self):
        return self.task in TASKS

    # ---- what the eye may offer
    def same(self, t):
        """Is this sighting what we were working on? None when there is nothing to compare with."""
        if self.first is None:
            return None
        x, y, z = self.first.into((t["x"], t["y"], t["z"]))
        return abs(x) < SAME and abs(z) < 0.12

    def refused(self, t):
        return any(math.dist((t["x"], t["y"]), g[:2]) < SAME and abs(t["z"] - g[2]) < 0.12 or abs(g[3].into((t["x"], t["y"], t["z"]))[0]) < SAME and abs(t["z"] - g[2]) < 0.12 for g in self.gone)

    # ---- the attempt that is over
    def begin(self, frame):
        """A reach starts at `frame` (before any nudge). Settles what the last one came to: only now has the eye looked again."""
        last = self.tries[-1] if self.tries and "out" not in self.tries[-1] else None
        if self.first is None:
            self.first = frame
        x, y, z = self.first.into((frame.x, frame.y, frame.z))
        if y > 0.02 and not (last and last["word"] == "air"):
            self.first, y = frame, 0.0          # it stands deeper than ever: that is what shut looks like
        if last:
            self._settle(last, -y)
        self.was = -y

    def _settle(self, n, out):
        n["out"] = round(out, 3)                # how far it stands out now
        if self.task == "OpenDrawer" and n["word"] in ("met", "early"):
            came = out - n["was_out"]
            n["came"] = round(came, 3)
            n["word"] = "part" if came > MOVED else "shoved" if came < -MOVED else "slipped" if n["word"] == "met" else "early"
        progress = n["word"] == "part"
        self.dull = 0 if progress else self.dull + 1
        if progress and self.struck:
            self.struck = {}                    # something changed: every motion gets another chance
        self.events.append({"name": "task.outcome", "payload": {k: v for k, v in n.items() if k not in ("was", "log")}})
        if self.mode != "sense":
            self._react(n)

    def miss(self, n):
        """The ledger's entry for a miss, straight after it."""
        if n and self.on:
            n["was_out"] = round(self.was, 3)
            n["aim"], n["stance"] = [round(v, 3) for v in self.aim], [round(v, 3) for v in self.stance]
            n.pop("came", None)
            self.tries.append(n)
            if self.task != "OpenDrawer":       # nothing to look at later: a lever's angle does not show
                n["was_out"] = 0.0
                self._settle(n, 0.0)

    def _alike(self, n):
        """Attempts on this target since the last progress that ended the same way as n, with the same motion and aim (left or right hand)."""
        out = 0
        for t in reversed(self.tries):
            if t["word"] == "part" or t.get("target") != n.get("target"):
                break
            out += base(t["id"]) == base(n["id"]) and t["word"] == n["word"] and t["aim"] == n["aim"]
        return out

    def _react(self, n):
        out = n.get("out", 0.0)
        full = self.task == "OpenDrawer" and out > WIDE_OPEN and n["word"] == "slipped"
        n["target"] = len(self.gone)
        if self.mode == "rule":
            if self._alike(n) >= 2 and base(n["id"]) not in self.struck:
                self.struck[base(n["id"])] = n["word"]
                self._say("strike", motion=base(n["id"]), why=n["word"])
            if full and sum(t.get("out", 0) > WIDE_OPEN and t["word"] == "slipped" for t in self.tries[-2:]) >= 2:
                self._drop("it is open and the task is not done")
            elif self.dull >= DULL:
                self._shift()
        elif self.mode == "mind" and (self._alike(n) >= 2 or self.dull >= 2 and len({t["word"] for t in self.tries[-2:]}) == 1) and self.dull and not self.wish:
            self.asked += 1
            self.wish = self.asked
            self.events.append({"name": "task.stuck", "payload": {"request": self.asked, "task": self.task}})

    def _say(self, what, **more):
        self.events.append({"name": "task.change", "payload": {"what": what, **more}})

    def _shift(self):
        self.dull, self.struck = 0, {}
        self.aims += 1
        aims = AIMS[self.task]
        if self.aims < 3 or self.task != "OpenDrawer":
            self.aim = aims[self.aims % len(aims)]
            self._say("aim", aim=self.aim)
        else:
            self._drop("nothing helped here")

    def _drop(self, why):
        f = self.first
        self.gone.append((f.x, f.y, f.z, f))
        self._say("target", why=why, left=[round(v, 3) for v in (f.x, f.y, f.z)])
        self.first, self.aim, self.aims, self.dull, self.struck, self.goal = None, (0.0, 0.0, 0.0), 0, 0, {}, None

    def none_left(self):
        """Every target in sight has been given up: start over, they deserve another try."""
        if self.gone:
            self._say("again", targets=len(self.gone))
            self.gone = []

    # ---- the next attempt
    def allowed(self, pool):
        if not self.on or not self.struck:
            return pool
        return [s for s in pool if base(s["id"]) not in self.struck and s["id"] not in self.struck] or pool

    def nudged(self, f):
        dx, dy = f.turn_out(self.aim[0], self.aim[1])
        return Frame(f.x + dx, f.y + dy, f.z + self.aim[2], f.yaw)

    def advice(self, p, pool):
        """One change from the mind. Anything malformed or out of bounds is cut to size, never trusted."""
        self.wish = None
        num = lambda v, most: tuple(max(-m, min(m, float(a))) for a, m in zip(v, most))
        try:
            if p.get("aim"):
                self.aim = num(p["aim"], MOST["aim"])
            if p.get("stance"):
                self.stance = num(p["stance"], MOST["stance"])
            ids = {s["id"] for s in pool}
            if p.get("order"):
                keep = [i for i in p["order"] if i in ids]
                self.struck = {i: "mind" for i in ids if keep and i not in keep}
            if p.get("target") and self.first:
                f, (x, y, z) = self.first, (float(v) for v in p["target"])
                if math.dist((x, y), (f.x, f.y)) < 1.2 and 0.3 < z < 1.3:
                    self._drop("the mind said so")
                    self.goal = Frame(x, y, z, f.yaw)
            self.dull = 0
            self._say("mind", aim=self.aim, stance=self.stance, struck=sorted(self.struck), goal=p.get("target"))
        except (TypeError, ValueError) as err:
            self._say("mind", refused=repr(err)[:120])

    def pop_events(self):
        out, self.events = self.events, []
        return out
