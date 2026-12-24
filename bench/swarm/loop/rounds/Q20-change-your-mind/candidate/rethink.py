"""Notice that it isn't working, and change something. Sits between the outcomes of the attempts and the choice of the next one.

mode (rethink.json)
  sense   only the outcome: a drawer that came along is reached for again where the hand lost it, with the motion that brought it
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
WIDE_OPEN = 0.20        # m out: another pull that adds nothing means this drawer is open and it was not the one
FRONT = {"drawer_hook": -0.017, "drawer_pinch": -0.03}      # m before the handle where the hand of each motion stands when it touches
DULL = 2                # attempts on one thing without progress before the aim moves
AIMS = {"OpenDrawer": ((0, 0, 0), (0, 0, -0.03), (0.02, 0, -0.015), (-0.02, 0, -0.015), (0, 0, 0.018)),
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
        self.keep = None                        # the motion that just brought it along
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
        """A reach starts at `frame` (before any nudge)."""
        if self.first is None:
            self.first = frame
        self.was = -self.first.into((frame.x, frame.y, frame.z))[1]     # how far out it stands, as far as we know

    def miss(self, n, frame):
        """The ledger's entry for a miss, straight after it. What came along stands where the hand lost it, and that is where to go on: with the
        same motion, for it worked. Returns that place, or None when nothing moved."""
        if not n or not self.on:
            return None
        n["aim"], n["stance"], n["target"] = [round(v, 3) for v in self.aim], [round(v, 3) for v in self.stance], len(self.gone)
        n["was_out"], n["out"] = round(self.was, 3), round(self.was + n["came"], 3)
        self.tries.append(n)
        progress = n["word"] == "part"
        self.dull = 0 if progress else self.dull + 1
        self.keep = n["id"] if progress else None
        if progress:
            self.struck = {}                    # something changed: every motion gets another chance
        self.events.append({"name": "task.outcome", "payload": dict(n)})
        if self.dull >= 2 or self.task != "OpenDrawer":
            self.goal = None                    # it isn't where the hand lost it after all: the eye may have it back
        if progress and self.task == "OpenDrawer":
            dx, dy = frame.turn_out(0.0, -n["came"])
            self.goal = Frame(frame.x + dx, frame.y + dy, frame.z, frame.yaw)
        if self.mode != "sense":
            self._react(n)
        return self.goal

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
        if self.aims < 4 or self.task != "OpenDrawer":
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
        if not self.on:
            return pool
        out = self.tries[-1]["out"] if self.tries else 0.0
        over = [s for s in pool if s.get("out", 0.0) and out >= s["out"] and not any(base(t["id"]) == base(s["id"]) and t["word"] != "part" for t in self.tries[-3:])]
        if over:               # far enough out for a better grip than the one that brought it here
            return over
        pool = [s for s in pool if not s.get("out")]
        if self.keep:
            return [s for s in pool if s["id"] == self.keep] or pool
        if not self.struck:
            return pool
        return [s for s in pool if base(s["id"]) not in self.struck and s["id"] not in self.struck] or pool

    def nudged(self, f):
        dx, dy = f.turn_out(self.aim[0], self.aim[1])
        return Frame(f.x + dx, f.y + dy, f.z + self.aim[2], f.yaw)

    def eased(self, skill):
        """A drawer that stands out rolls shut under a hand that feels for it with a few newtons. Where it stands is known: go right there instead."""
        if not (self.on and self.goal and skill["id"].startswith(("drawer_hook", "drawer_pinch"))):
            return skill
        depth, steps = FRONT[base(skill["id"])], []
        for s in skill["steps"]:
            if "probe" in s:
                at = steps[-1]["to"]
                s = {"to": [at[0], depth, at[2]], "t": 0.8, "need": 0.02}
            steps.append(s)
        return dict(skill, steps=steps)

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
