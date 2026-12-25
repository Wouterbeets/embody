"""Notice that it isn't working, and change something. Sits between the outcomes of the attempts and the choice of the next one.

mode (rethink.json)
  sense   only the outcome: a drawer that came far is reached for again where the hand lost it, over its edge; one that came a little is pulled again the same way once
  rule    sense, and two attempts with the same outcome strike that motion; when nothing is left, or nothing helps, the aim moves, then the target
  mind    sense, and two such attempts ask a mind for one change (task.stuck out, task.advice in); the body keeps trying meanwhile
Works on the tasks in TASKS and leaves every other one alone.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from outcome import GRIP
from robot_core import Frame

TASKS = ("OpenDrawer",)      # not on taps: 5 of 12 against the champion's 4 of 11 on two hard ones, and more falls
SAME = 0.16             # m: a sighting this close to the side of the last aim is the same thing
FAR = 0.10              # m out: from here a hand fits behind the front, and the drawer is worth going on with where it stands
WIDE_OPEN = 0.36        # m out: this drawer is open and the task is not done, so it was not the one
DULL = 2                # attempts on one thing without progress before the aim moves
# what to change when nothing gets a grip: the aim (right, into the front, up) and how much lower to stand, for a low knob meets the hand at another slant
AIMS = {"OpenDrawer": ((0, 0, 0, 0), (0, 0, 0, 0.06), (0, 0.015, -0.02, 0.06), (0.02, 0.015, 0, 0.03), (-0.02, 0.015, 0, 0.06)),
        "TurnOnSinkFaucet": ((0, 0, 0, 0), (0, 0.02, 0, 0), (0, 0.02, -0.015, 0), (0, 0, 0.015, 0), (-0.015, 0.01, 0, 0))}
MOST = {"aim": (0.06, 0.06, 0.06), "stance": (0.12, 0.12)}      # a mind may ask for no more than this


def base(sid):
    return sid[:-2] if sid.endswith("_m") else sid


class Rethink:
    def __init__(self, path=Path(__file__).with_name("rethink.json")):
        self.mode = json.loads(path.read_text())["mode"]
        self.reset("")

    def reset(self, task):
        self.task, self.tries, self.events = task, [], []
        self.nth = 0                            # which target this is, counted from the first
        self.struck, self.gone = {}, []         # motion -> why it is off the list; places of targets given up
        self.aim, self.aims, self.stance, self.low = (0.0, 0.0, 0.0), 0, (0.0, 0.0), 0.0
        self.first = None                       # where this target was first aimed at: how far out it stands is counted from there
        self.dull, self.asked, self.wish = 0, 0, None
        self.gripped, self.place = False, None  # did a hand ever have hold of this target; where it was last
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
        self.was = self.out(frame)

    def out(self, frame):
        """How far out the thing at `frame` stands, as far as we know."""
        return -self.first.into((frame.x, frame.y, frame.z))[1] if self.first else 0.0

    def miss(self, n, frame):
        """The ledger's entry for a miss, straight after it. Returns where to reach next, or None when the eye should tell.
        A drawer that came far stands where the hand lost it, and that is where to go on. One that came a little is no help: it rolls shut under
        the next hand that feels for it, so start again from shut, with the same motion once more, for that one had a grip."""
        if not n or not self.on:
            return None
        drawer = self.task == "OpenDrawer"
        if n["word"] == "part" and drawer and n["came"] < FAR and self.was < FAR:
            n["word"] = "short"
        n["aim"], n["stance"], n["target"] = [round(v, 3) for v in self.aim], [round(v, 3) for v in self.stance], self.nth
        n["crouch"] = self.low
        n["was_out"], n["out"] = round(self.was, 3), round(self.was + n["came"], 3)
        self.tries.append(n)
        self.gripped = self.gripped or n["load"] > GRIP
        self.place = frame
        progress = n["word"] == "part"
        self.dull = 0 if progress else self.dull + 1
        if progress:
            self.struck = {}                    # something changed: every motion gets another chance
        self.events.append({"name": "task.outcome", "payload": dict(n)})
        self.keep = n["id"] if n["word"] == "short" and self._alike(n) < 2 else None
        self.goal = None
        if progress and drawer:
            dx, dy = frame.turn_out(0.0, -n["came"])
            self.goal = self.place = Frame(frame.x + dx, frame.y + dy, frame.z, frame.yaw)
        elif self.keep:
            self.goal = frame
        elif drawer and self._gave() and self.was < FAR:
            self.goal = self.first              # it gave way from here once, and the hand that felt for it since has rolled it shut: old sightings of it ajar mislead
        if self.mode != "sense":
            self._react(n)
        return self.goal

    def _gave(self):
        """Has this target ever come along? Then it is a drawer that opens, and the aim was right."""
        return any(t["target"] == self.nth and t["word"] in ("short", "part") for t in self.tries)

    def _alike(self, n):
        """Attempts on this target since the last progress that ended the same way as n, with the same motion and aim (left or right hand)."""
        out = 0
        for t in reversed(self.tries):
            if t["word"] == "part" or t.get("target") != n.get("target"):
                break
            out += base(t["id"]) == base(n["id"]) and t["word"] == n["word"] and (t["aim"], t["crouch"]) == (n["aim"], n["crouch"])
        return out

    def _react(self, n):
        out = n.get("out", 0.0)
        full = self.task == "OpenDrawer" and out > WIDE_OPEN
        if self.mode == "rule":
            if self._alike(n) >= 2 and base(n["id"]) not in self.struck:
                self.struck[base(n["id"])] = n["word"]
                self._say("strike", motion=base(n["id"]), why=n["word"])
            if full:
                self._drop("it is open and the task is not done", True)
            elif self.dull >= DULL:
                self._shift()
        elif self.mode == "mind" and (full or self._alike(n) >= 2 or self.dull >= 2 and len({t["word"] for t in self.tries[-2:]}) == 1) and not self.wish:
            self.asked += 1
            self.wish = self.asked
            self.events.append({"name": "task.stuck", "payload": {"request": self.asked, "task": self.task}})

    def _say(self, what, **more):
        self.events.append({"name": "task.change", "payload": {"what": what, **more}})

    def _shift(self):
        self.dull = 0
        self.struck = {m: "never had a grip" for m in {base(t["id"]) for t in self.tries} if self._hopeless(m)}
        self.aims += 1
        aims = AIMS[self.task]
        if self.aims < 4 or self.task != "OpenDrawer" or self._gave():     # one that gave way is not left for a neighbour, unless it opens and was not it
            *aim, self.low = aims[self.aims % len(aims)]
            self.aim = tuple(aim)
            self._say("aim", aim=self.aim, crouch=self.low)
        else:
            self._drop("nothing helped here")

    def _hopeless(self, m):
        """Two tries or more on this target, and it never had hold of anything: a new aim is no reason to expect better."""
        words = [t["word"] for t in self.tries if base(t["id"]) == m and t["target"] == self.nth]
        return len(words) >= 2 and not {"part", "short", "slipped"} & set(words)

    def _drop(self, why, opened=False):
        f = self.first
        self.nth += 1
        self.gone.append((f.x, f.y, f.z, f, opened))
        self._say("target", why=why, left=[round(v, 3) for v in (f.x, f.y, f.z)])
        self.first, self.dull, self.struck, self.goal, self.gripped = None, 0, {}, None, False
        if not opened:                          # what opened the wrong one is what to begin with at the next
            self.aim, self.aims, self.low = (0.0, 0.0, 0.0), 0, 0.0
        won = [t["id"] for t in self.tries if t["word"] == "part" and base(t["id"]) != "drawer_rim"]
        self.keep = won[-1] if opened and won else None

    def none_left(self):
        """Every target in sight has been given up: start over, they deserve another try."""
        if self.gone:
            self._say("again", targets=len(self.gone))
            self.gone = [g for g in self.gone if g[4]] if not all(g[4] for g in self.gone) else []      # an open drawer that did not do it stays given up

    # ---- the next attempt
    def allowed(self, pool, frame):
        if not self.on:
            return pool
        far = self.task == "OpenDrawer" and self.out(frame) >= FAR
        over = [s for s in pool if s.get("out") and self.struck.get(s["id"]) != "mind"]
        if far and over and not all(base(t["id"]) == "drawer_rim" and t["word"] != "part" for t in self.tries[-2:]):
            return over                         # a hand fits behind the front: a better grip than any on a small handle
        pool = [s for s in pool if not s.get("out")]
        if self.keep:
            return [s for s in pool if s["id"] == self.keep] or pool
        if not self.struck:
            return pool
        return [s for s in pool if base(s["id"]) not in self.struck and s["id"] not in self.struck] or pool

    def nudged(self, f, over=False):
        """Where the hand goes: the frame and the change of aim. The grip over a drawer's edge was never what failed, so it stays as it is."""
        if over:
            return f
        dx, dy = f.turn_out(self.aim[0], 0.0 if self.task == "OpenDrawer" else self.aim[1])
        return Frame(f.x + dx, f.y + dy, f.z + self.aim[2], f.yaw)

    def eased(self, skill):
        """The hand feels for a drawer's front anyway, so a deeper aim means to stay pressed into it by that much while the fingers close.
        An edge met too early once may be anything; met there again, it is the front."""
        if self.task != "OpenDrawer" or "out" in skill:
            return skill
        met = any(t["word"] == "early" and base(t["id"]) == base(skill["id"]) and t["target"] == self.nth for t in self.tries)
        ease = lambda s: dict(s, press=s.get("press", 0.0) + self.aim[1], **({"lip": 0.1} if met and "lip" in s else {}))
        return dict(skill, h=skill.get("h", 0.74) - self.low, steps=[ease(s) if "probe" in s else s for s in skill["steps"]])

    def advice(self, p, pool):
        """One change from the mind. Anything malformed or out of bounds is cut to size, never trusted."""
        self.wish = None
        num = lambda v, most: tuple(max(-m, min(m, float(a))) for a, m in zip(v, most))
        try:
            if p.get("aim"):
                self.aim = num(p["aim"], MOST["aim"])
            if p.get("crouch") is not None:
                self.low = max(0.0, min(0.1, float(p["crouch"])))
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
            self._say("mind", aim=self.aim, stance=self.stance, crouch=self.low, struck=sorted(self.struck), goal=p.get("target"))
        except (TypeError, ValueError) as err:
            self._say("mind", refused=repr(err)[:120])

    def pop_events(self):
        out, self.events = self.events, []
        return out
