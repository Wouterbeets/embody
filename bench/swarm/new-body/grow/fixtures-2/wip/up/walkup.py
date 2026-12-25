"""From the floor to a held task with one of the overhead skills: get up, look, walk to the stance, act, hold; again if it did not work.

A skill is a class with
    stance(seen, done) -> (x, y, yaw) of the pelvis             start(arms, seen, done) -> runner
and a runner has tick(state) -> command, status "busy" | "done" | "failed", log, and `done`, a set of names of what is finished.
`eye(state)` -> seen, a dict the skill understands, or None."""
import math
import numpy as np
import fbody
from fbody import Goto, TUCK
from getup import GetUp, is_down
from walk import Walk
from overhead import Steady, BACK, UP


class Body:
    HANDOVER = 15

    def __init__(self, eye, skill):
        self.eye, self.skill = eye, skill
        self.getup, self.walk, self.arms, self.log = GetUp(), Walk(), Steady(), []
        self.mode, self.run, self.go, self.tries, self.good, self.seen, self.up, self.calm, self.done, self.off = "down", None, None, 0, 0, None, 0, 0, {}, 0.0

    def say(self, s, what, **k): self.log.append((round(s["tick"] * .002, 2), what, k))

    held_off = 0

    def tick(self, s):
        self.good = self.good + 1 if s["task"]["success"] else 0
        if self.mode != "down" and is_down(s["body"]): self.say(s, "fell", mode=self.mode); self.mode = "down"; self.getup.reset()
        return getattr(self, "_" + self.mode)(s)

    def _down(self, s):
        c, b = self.getup.tick(s), s["body"]
        self.calm = self.calm + 1 if b["pelvis_pos"][2] > .68 and b["upright"] > .93 and max(map(abs, b["pelvis_angvel"])) < 2 else 0
        if self.calm < self.HANDOVER: return c
        self.walk.reset(); self.mode, self.up = "steady", s["tick"]; self.say(s, "up")
        return self._steady(s)

    def _steady(self, s):
        c = self.walk.tick(s, (0, 0, 0))
        if s["tick"] - self.up > 250 and not self.good:
            self.seen = self.eye(s) or self.seen
            if self.seen:
                x, y, a = self.skill.stance(self.seen, self.done)     # as far off as the knees needed last time
                self.go = Goto(x - self.off * math.cos(a), y - self.off * math.sin(a), a); self.mode = "walk"
        return c

    def _walk(self, s):
        v = self.go.tick(s)
        if not hasattr(self, 'tuck') or self.go.n == 1: self.tuck = np.array(s["motors"]["q"])[[12, 13, 14, 15, 16, 17, 18, 22, 23, 24, 25]]
        self.tuck += np.clip(TUCK - self.tuck, -.004, .004)
        c = self.walk.tick(s, v, arms=self.tuck)
        self.held_off = self.held_off + 1 if self.go.n > 1200 and .02 < self.go.err[0] < .12 and abs(self.go.err[1]) < .08 and abs(self.go.err[2]) < .2 else 0
        if (self.held_off > 500 or self.go.n > 6000) and not self.go.done:          # the knees are against something: a little further off
            x, y, a = self.go.goal
            self.go = Goto(x - .025 * math.cos(a), y - .025 * math.sin(a), a); self.go.n, self.held_off = 1500, 0; self.off += .025; self.say(s, "further off")
        if not self.go.done: return c
        self.say(s, "at stance", err=np.round(self.go.err, 3).tolist(), n=self.go.n)
        self.arms = Steady()
        self.run = self.skill.start(self.arms, self.seen, self.done); self.mode = "act"; self.tries += 1
        return self._act(s)

    def _act(self, s):
        c = self.run.tick(s)
        if self.arms.tipping > 150 and self.good < 200: self.say(s, "tipping"); self.run.status = "failed"
        if self.run.status != "busy":
            self.say(s, "act " + self.run.status, log=[x[:3] + tuple(x[3].values()) for x in self.run.log])
            rest = [x for x in getattr(self.run, "all", ()) if x not in self.done]      # the other leaf has its own stance
            self.mode, self.t0, self.way = "hold" if self.run.status == "done" and not rest else "home", s["tick"], [UP, BACK]
        return c

    def _hold(self, s):
        if not self.good and s["tick"] - self.t0 > 600 and s["body"]["valid"]:
            self.say(s, "not done after all"); self.done.clear(); self.mode, self.way = "home", [UP, BACK]
        return self.run.tick(s)

    def _home(self, s):
        a = self.arms
        if self.way and not (a.moving("l") or a.moving("r")):
            for x in "lr": a.push[x][:] = 0; a.pose(x, self.way[0][x], 2.0)
            self.way.pop(0); a.lean[:] = 0; a.bow = a.height = a.bend = a.twist = 0.0
        elif not (a.moving("l") or a.moving("r")) or a.tipping > 15: self.walk.reset(); self.mode, self.up = "steady", s["tick"]
        return a.tick(s)
