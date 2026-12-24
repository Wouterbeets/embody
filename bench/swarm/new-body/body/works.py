"""Hands on fixed things: drawers, buttons, levers. Look for the thing, walk to where the hand can work, let the skill run, hold, try again.

A skill is a plan in fixtures.py: start(what, spot, yaw, success), then tick(state) each tick; `status` is busy, done or failed, `why` tells.
STANCE says where the pelvis belongs. A new skill is one more line in SKILL. Every try is a bet on the full hold.
"""
import math

import numpy as np

import robot_core as core
from arms import FOLD, Arms
from fixtures import Fixtures
from motor import TIER

# task -> (plan, what the eye calls it, hand)
SKILL = {"OpenDrawer": ("open_drawer", "drawer", "r"), "CloseDrawer": ("close_drawer", "drawer", "r"),
         "TurnOnSinkFaucet": ("lever", "faucet", "l"), "StartCoffeeMachine": ("press", "coffee", "r")}
VIEWS = (-0.22, 0.0), (-0.15, 0.28), (-0.15, -0.28), (-0.45, 0.0), (0.0, 0.1), (0.0, -0.1)       # ahead and left of where it lay
WIDE, VOTES, LOOK, FIRST = 0.45, 1.5, 1500, 100          # m a thing may lie to the side; votes to believe it; ticks for a view; ticks before the first
AIM = (0.0, 0.0), (0.0, 0.0), (0.012, 0.0), (-0.012, 0.0), (0.0, 0.015), (0.0, -0.015)            # m right and up: a try that failed twice is moved a little
# Walking up to a cabinet the hands hang beside the hips: held forward they meet its doors and keep the body 10 cm away.
TUCK = np.array((0, 0, 0, .6, .5, 0, .95, .6, -.5, 0, .95))
UPPER = [12, 13, 14, 15, 16, 17, 18, 22, 23, 24, 25]


class Goto:
    """Velocity toward a place, then two quiet feet on it. The walk steps on the spot for long and drifts when told to stop, so it is steered
    to the end, and planted feet take over in the first double support near the goal where the body's momentum stays between the feet."""
    NEAR, YAW = 0.02, 0.04

    def __init__(self, x, y, yaw):
        self.goal, self.trace, self.near, self.done, self.n, self.sum, self.err = (x, y, yaw), [], 0, False, 0, np.zeros(3), None

    def tick(self, s):
        b = s["body"]
        w, x, y, z = b["pelvis_quat"]
        here, a = np.array(b["pelvis_pos"][:2]), math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
        self.trace = (self.trace + [(*here, a)])[-330:]
        self.n += 1
        T, goal = np.array(self.trace), np.array(self.goal[:2])
        yaw = a + np.mean([core.wrap(v - a) for v in T[::10, 2]])
        d, e = goal - T[:, :2].mean(0) - 0.5 * (T[-1, :2] - T[0, :2]), core.wrap(self.goal[2] - yaw)
        fwd, left = d @ (math.cos(yaw), math.sin(yaw)), d @ (-math.sin(yaw), math.cos(yaw))
        self.err, far = (fwd, left, e), math.hypot(fwd, left)
        slack = max(1.0, min(self.n / 1000, 4.0))                    # what cannot be reached is let go: a cabinet at the toes, a walk that hovers
        close, turned = self.NEAR * slack, self.YAW * slack
        self.near = self.near + 1 if far < close and abs(e) < turned else 0
        fl, fr, v = np.array(b["l_foot"]), np.array(b["r_foot"]), np.array(b["pelvis_vel"][:2])
        u, l = np.array((math.cos(a), math.sin(a))), np.array((-math.sin(a), math.cos(a)))
        c, step = here + 0.27 * v - 0.5 * (fl + fr)[:2], fl - fr
        self.done = self.done or (self.near > 50 and min(b["foot_fn"]) > 60 and np.hypot(*v) < 0.30 and -0.05 < c @ u < 0.08 and abs(c @ l) < 0.08
                                  and abs(step[2]) < 0.01 and abs(step[:2] @ u) < 0.08 and math.hypot(*(goal - here)) < 1.8 * close
                                  and abs(core.wrap(self.goal[2] - a)) < 1.8 * turned)
        k = min(1.0, 0.45 / max(1e-6, 1.8 * far))
        if k == 1:
            self.sum = np.clip(self.sum + 0.001 * np.array((fwd, left, e)), -0.1, 0.1)
        return 1.8 * k * fwd + self.sum[0], float(np.clip(1.8 * k * left + self.sum[1], -0.3, 0.3)), float(np.clip(1.8 * e + self.sum[2], -0.9, 0.9))


class Works:
    def __init__(self, ctx):
        self.walk, self.arms = ctx.parts.get("walk"), Arms()
        self.tries, self.yaw, self.start = 0, None, None
        self.scene()

    def scene(self):
        self.phase, self.since, self.known, self.goto, self.hand, self.yaw, self.start = "look", None, None, None, None, None, None
        self.tries, self.said, self.walked = 0, 0, None

    # ---- what is known
    def spot(self, ctx, kind):
        """The place of the thing to work on: ahead of where the robot lay, the top one of a stack. After two misses the next best."""
        c, n, found = math.cos(self.yaw), math.sin(self.yaw), []
        for p, doubt, votes, _ in ctx.modules["eye"].find(kind, VOTES):
            d = p[:2] - self.start
            ahead, side = d @ (c, n), abs(d @ (-n, c))
            if 0.2 < ahead < 1.8 and side < WIDE and doubt < 0.06:
                found.append((side + 0.5 * max(0.0, 0.85 - p[2]) + (0.1 if votes < 4 else 0.0), tuple(p)))
        found.sort()
        return np.array(found[self.tries // 2 % len(found)][1]) if found else None

    def skill(self, ctx):
        return SKILL.get(ctx.state.get("task", {}).get("name"))

    def observe(self, ctx):
        s = ctx.s
        if not self.skill(ctx):
            return
        if self.yaw is None:                                          # laid down facing its fixture; rooms are square
            self.yaw, self.start = round(s.yaw / (math.pi / 2)) * math.pi / 2, np.array(s.pos[:2], float)
        if s.down:
            if self.hand is not None:
                self.tries += 1
            self.phase, self.since, self.hand, self.goto = "look", None, None, None

    # ---- what to do
    def _enter(self, phase, ctx):
        self.phase, self.since = phase, ctx.s.tick

    def propose(self, ctx):
        skill = self.skill(ctx)
        if not skill or self.walk is None or self.yaw is None or ctx.s.down or not ctx.modules["recover"].facts(ctx)["up"]:
            return []
        if self.since is None:
            self.since = ctx.s.tick
        return getattr(self, "_" + self.phase)(ctx, *skill) or []

    def _look(self, ctx, plan, kind, side):
        n = ctx.s.tick - self.since
        if ctx.good:                                                   # done already: do not touch it
            return []
        if n > 250:
            self.known = self.spot(ctx, kind)
            if self.known is not None:
                ctx.tell("work.found", what=kind, at=self.known.round(3), tries=self.tries)
                self.goto = Goto(*Fixtures.stance(plan, self.known, self.yaw, side))
                self._enter("go", ctx)
                return self._go(ctx, plan, kind, side)
        if n < FIRST:
            return []
        if n % LOOK == FIRST or self.goto is None:
            (a, l), c, m = VIEWS[(n // LOOK + self.tries) % len(VIEWS)], math.cos(self.yaw), math.sin(self.yaw)
            self.goto = Goto(self.start[0] + a * c - l * m, self.start[1] + a * m + l * c, self.yaw - 0.5 * l)
        return [{"id": "works.look", "tier": TIER["look"], "want": 0.9, "expect": {"held": True}, "within": 10 ** 6, "act": lambda c: self._walk(c, self.goto.tick(c.state))}]

    def _go(self, ctx, plan, kind, side):
        if ctx.s.tick % 50 == 0:                                       # better known from nearer by
            k = self.spot(ctx, kind)
            if k is not None and 0.004 < np.linalg.norm(k - self.known) < 0.25:
                self.known, self.goto.goal = k, Fixtures.stance(plan, k, self.yaw, side)
        if self.goto.done or self.goto.n >= 9000:
            ctx.tell("work.stance", spot=self.known.round(3), err=np.round(self.goto.err, 3), ticks=self.goto.n)
            (dx, dz), c, n = AIM[self.tries % len(AIM)], math.cos(self.yaw), math.sin(self.yaw)
            self.arms.reset()
            self.hand, self.goto, self.said = Fixtures(self.arms, side), None, 0
            self.arms.fingers[:], self.arms.lean[:] = 0, 0
            self.arms.tick(ctx.state)
            self.hand.start(plan, self.known + np.array((dx * n, -dx * c, dz)), self.yaw, success=lambda: ctx.good > 0)
            self._enter("act", ctx)
            return self._act(ctx, plan, kind, side)
        return [{"id": "works.go", "tier": TIER["walk"], "want": 0.9, "expect": {"held": True}, "within": 10 ** 6,
                 "act": lambda c: self._walk(c, self.goto.tick(c.state), tuck=True)}]

    def _act(self, ctx, plan, kind, side):
        h, fail = self.hand, None
        for e in h.log[self.said:]:
            ctx.tell("work.step", **{k: v for k, v in e.items() if k != "name"})
        self.said = len(h.log)
        if self.arms.tipping > 15 and ctx.good < 200:
            fail = "tipping"
        elif h.status == "failed":
            fail = h.why or "failed"
        elif h.status == "done" and not ctx.good:
            fail = "slipped"
        p = {"id": "works." + plan, "tier": TIER["reach"], "want": 1.0, "expect": {"held": True}, "within": 30000, "role": "attempt", "act": self._play}
        if ctx.good >= 495:                                            # settled: only keep holding until the next task comes
            p = {"id": "works.hold", "tier": TIER["reach"], "idle": True, "act": self._play}
        elif fail:
            p["fail"] = fail
        return [p]

    def _home(self, ctx, plan, kind, side):
        if not self.arms.moving(side) or self.arms.tipping > 15 or ctx.s.tick - self.since > 2000:
            self.hand = None
            self._enter("look", ctx)
            return []
        return [{"id": "works.home", "tier": TIER["reach"], "want": 1.0, "expect": {"held": True}, "within": 10 ** 6, "act": lambda c: self._arms(c)}]

    # ---- commands
    def _walk(self, ctx, vel, tuck=False):
        s = ctx.s
        if self.walked is None or s.tick - self.walked > 2:
            self.walk.reset()
            self.tuck = np.array(s.q, float)[UPPER]
        self.walked = s.tick
        ctx.modules["nav"].stance.reset()
        self.tuck += np.clip(TUCK - self.tuck, -0.004, 0.004)
        return self.walk.tick(ctx.state, vel, arms=self.tuck if tuck else None)

    def _arms(self, ctx):
        ctx.modules["nav"].stance.reset()
        return self.arms.tick(ctx.state)

    def _play(self, ctx):
        if self.hand.status == "busy":
            self.hand.tick(ctx.state)
        return self._arms(ctx)

    def settled(self, ctx, r):
        if r.get("role") != "attempt" or not r["id"].startswith("works.") or r["outcome"] == "kept" or self.hand is None:
            return
        self.tries += 1
        if not ctx.s.down:
            self.arms.press.clear()
            self.arms.pose(self.hand.side, FOLD[self.hand.side], 1.5)
            self._enter("home", ctx)

    # ---- what must survive an install
    def record(self):
        return {"yaw": self.yaw, "start": self.start is not None and self.start.round(3).tolist(), "tries": self.tries}

    def restore(self, r):
        if r["start"]:
            self.yaw, self.start, self.tries = r["yaw"], np.array(r["start"]), r["tries"]
