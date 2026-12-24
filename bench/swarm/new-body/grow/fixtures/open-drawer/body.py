"""From the floor to a held fixture task: get up, walk to the stance, let the hand work, hold. The place of the thing comes from `eye`:
eye(state) -> (world place, heading of a body facing it) or None."""
import math

import numpy as np

from arms import Arms, FOLD
from fixtures import Fixtures
from getup import GetUp, is_down
from walk import Walk

# While walking up to a cabinet the hands hang beside the hips: held forward they meet its doors and keep the body 10 cm away
TUCK = np.array((0, 0, 0, .6, .5, 0, .95, .6, -.5, 0, .95))
wrap = lambda a: math.remainder(a, math.tau)


class Goto:
    """Velocity toward a place, then two quiet feet on it."""
    NEAR, YAW = 0.02, 0.04

    def __init__(self, x, y, yaw): self.goal, self.trace, self.near, self.done, self.n, self.sum = (x, y, yaw), [], 0, False, 0, np.zeros(3)

    def tick(self, s):
        b = s["body"]; w, x, y, z = b["pelvis_quat"]
        self.trace.append((*b["pelvis_pos"][:2], math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))); self.trace = self.trace[-330:]
        self.n += 1
        a = self.trace[-1][2]
        T = np.array(self.trace); yaw = a + np.mean([wrap(v - a) for v in T[::10, 2]]); mid = T[:, :2].mean(0) + .5 * (T[-1, :2] - T[0, :2])
        d, e = np.array(self.goal[:2]) - mid, wrap(self.goal[2] - yaw)
        fwd, left = d @ (math.cos(yaw), math.sin(yaw)), d @ (-math.sin(yaw), math.cos(yaw))
        self.err = fwd, left, e
        slack = max(1., min(self.n / 1000, 4.))              # what cannot be reached is let go: a cabinet at the toes, a policy that hovers
        # The walk steps on the spot for long and drifts when told to stop. So it is steered to the end, and planted feet take over in the
        # first double support near the goal where the body's momentum stays between the feet.
        fl, fr, v = np.array(b["l_foot"]), np.array(b["r_foot"]), np.array(b["pelvis_vel"][:2])
        now, turn = np.array(self.goal[:2]) - b["pelvis_pos"][:2], wrap(self.goal[2] - a)
        u, l = np.array((math.cos(a), math.sin(a))), np.array((-math.sin(a), math.cos(a)))
        c = np.array(b["pelvis_pos"][:2]) + .27 * v - .5 * (fl + fr)[:2]; f = b["foot_fn"]
        self.near = self.near + 1 if math.hypot(fwd, left) < self.NEAR * slack and abs(e) < self.YAW * slack else 0
        if self.near > 50 and min(f) > 60 and np.hypot(*v) < .30 and -.05 < c @ u < .08 and abs(c @ l) < .08 and abs(fl[2] - fr[2]) < .01 \
                and abs((fl - fr)[:2] @ u) < .08 and math.hypot(*now) < 1.8 * self.NEAR * slack and abs(turn) < 1.8 * self.YAW * slack: self.done = True
        k = min(1., .45 / max(1e-6, 1.8 * math.hypot(fwd, left)))
        self.sum = np.clip(self.sum + .002 * .5 * np.array((fwd, left, e)), -.1, .1) if k == 1 else self.sum
        return 1.8 * k * fwd + self.sum[0], float(np.clip(1.8 * k * left + self.sum[1], -.3, .3)), float(np.clip(1.8 * e + self.sum[2], -.9, .9))


class Body:
    HANDOVER = 15

    def __init__(self, eye, task, side="r"):
        self.eye, self.task, self.side = eye, task, side
        self.getup, self.walk, self.arms, self.log = GetUp(), Walk(), Arms(), []
        self.mode, self.hand, self.go, self.tries, self.good, self.known, self.up, self.calm = "down", None, None, 0, 0, None, 0, 0

    def say(self, s, what, **k): self.log.append({"t": round(s["tick"] * .002, 2), "what": what, **k})

    def tick(self, s):
        self.good = self.good + 1 if s["task"]["success"] else 0
        if self.mode != "down" and is_down(s["body"]): self.say(s, "fell", mode=self.mode); self.mode = "down"; self.getup.reset()
        if self.mode == "down":
            c = self.getup.tick(s)
            b = s["body"]; self.calm = self.calm + 1 if b["pelvis_pos"][2] > .68 and b["upright"] > .93 and max(map(abs, b["pelvis_angvel"])) < 2 else 0
            if self.calm < self.HANDOVER: return c                # the walk brakes a rise that still runs forward; the getup would run into the counter
            self.walk.reset(); self.mode, self.up = "steady", s["tick"]; self.say(s, "up")
        if self.mode == "steady":                                 # prove the stand, and look: from a metre away, then from other places
            n = s["tick"] - self.up
            if n > 250 and not self.good:
                self.known = self.eye(s)
                if self.known is not None:
                    self.say(s, "found", at=np.round(self.known[0], 3).tolist())
                    self.go = Goto(*Fixtures.stance(self.task, *self.known, self.side)); self.mode = "walk"
                    return self.walk.tick(s, (0, 0, 0))
            view = self.eye.view(n // 1500) if hasattr(self.eye, "view") else None
            if view is None or n < 100 or self.good: return self.walk.tick(s, (0, 0, 0))
            if n % 1500 == 100 or not self.go: self.go = Goto(*view)
            return self.walk.tick(s, self.go.tick(s))
        if self.mode == "walk":
            if s["tick"] % 50 == 0:                                # better known from nearer by
                k = self.eye(s)
                if k is not None and np.linalg.norm(k[0] - self.known[0]) > .004: self.known = k; self.go.goal = Fixtures.stance(self.task, *k, self.side)
            v = self.go.tick(s)
            if self.go.n == 1: self.tuck = np.array(s["motors"]["q"])[[12, 13, 14, 15, 16, 17, 18, 22, 23, 24, 25]]
            self.tuck += np.clip(TUCK - self.tuck, -.004, .004)
            c = self.walk.tick(s, v, arms=self.tuck)
            if not self.go.done and self.go.n < 9000: return c
            self.say(s, "at stance", spot=np.round(self.known[0], 3).tolist(), err=np.round(self.go.err, 3).tolist(), n=self.go.n)
            self.arms.reset(); self.hand = Fixtures(self.arms, self.side); self.arms.fingers[:] = 0
            self.arms.lean[:] = 0; self.arms.tick(s)
            self.hand.start(self.task, *self.known, success=lambda: self.good > 0); self.mode = "act"; self.tries += 1
        if self.mode == "act":
            self.hand.tick(s); c = self.arms.tick(s)
            if self.arms.tipping > 15 and self.good < 200: self.say(s, "tipping", log=self.hand.log[-1:]); self.hand.status = "failed"
            if self.hand.status != "busy":
                self.say(s, "act " + self.hand.status, why=self.hand.why)
                if self.hand.status == "done": self.mode = "hold"
                else: self.mode, self.t0 = "home", s["tick"]; self.arms.pose(self.side, FOLD[self.side], 1.5)
            return c
        if self.mode == "home":
            c = self.arms.tick(s)
            if not self.arms.moving(self.side) or self.arms.tipping > 15: self.walk.reset(); self.mode, self.up = "steady", s["tick"]
            return c
        if self.mode == "hold":
            if not self.good and s["body"]["valid"]: self.say(s, "slipped"); self.mode, self.t0 = "home", s["tick"]; self.arms.pose(self.side, FOLD[self.side], 1.5)
            return self.arms.tick(s)
