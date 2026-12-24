"""The lean body and its world: a G1 that can walk where it is told, look after its own balance, and load skills while it walks."""
import importlib.util
import os
import sys
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(v, "1")
from pin import HERE, SPORTS

os.environ.setdefault("MENAGERIE", str(Path.home() / "men/mujoco_menagerie"))
sys.path[:0] = [str(SPORTS / "events/football"), str(SPORTS / "kit")]
import mujoco
import numpy as np

import g1
from gait import KD, KP, Q0, Gait
from pitch import BALL_R, GOAL_H, GOAL_W, SPOT, Physics, Robot, build
from ppo import Policy

sys.path.remove(str(SPORTS / "events/football"))        # the body owns the pitch and the gait; a skill must bring everything else

TICK, WALK, BEHIND, RACE = 0.02, 2.0, 1.2, 30.0     # s per decision; walking speed m/s; where to stop before the ball; race length m


def load(here, name):
    """Import a skill's code under names of its own, so that two skills may both bring a `body.py`. Returns the module."""
    before = set(sys.modules)
    sys.path.insert(0, str(here))
    try:
        spec = importlib.util.spec_from_file_location(f"skill_{name.replace('-', '_')}", here / "skill.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(here))
        for k in set(sys.modules) - before:
            f = getattr(sys.modules[k], "__file__", None)
            if f and Path(f).is_relative_to(here):
                del sys.modules[k]
    return mod


class Body:
    """Robot, ball and pitch, plus the one skill that is always there: walking."""

    MODEL = None

    def __init__(self, seed, place="ball"):
        if Body.MODEL is None:
            Body.MODEL = build()
        self.m, self.d = Body.MODEL, mujoco.MjData(Body.MODEL)
        self.r, self.rng, self.place = Robot(self.m, [self.d]), np.random.default_rng(seed), place
        self.p = Physics(self.m, [self.d], [self.r], KP, KD)
        u = self.rng.uniform
        x = -14.0 if place == "ball" else -45.0
        self.r.put(0, self.d, (x, u(-1, 1), 0.765), u(-0.3, 0.3), Q0 + self.rng.normal(0, 0.02, 29))
        self.spot = np.array([0.0, 0.0]) if place == "ball" else np.array([x + 14.0, 0.0])
        self.put_ball(place == "ball")
        mujoco.mj_forward(self.m, self.d)
        self.look()
        self.g, self.walker = Gait(self.r), Policy(g1.HERE / "g1_run.npz")
        self.g.reset(0)
        self.t, self.goal, self.start, self.prev = 0, False, self.r.pos[0, :2].copy(), self.p.ball[0].copy()
        self.calm_for, self.falls, self.was_up, self.low = 0, 0, True, 0

    # ---- senses
    def look(self):
        self.r.read(); self.p.read()

    def gyro(self):
        return self.d.qvel[self.r.v0 + 3:self.r.v0 + 6]

    def soles(self):
        """Force under each foot, N."""
        out, f = [0.0, 0.0], np.zeros(6)
        for c in range(self.d.ncon):
            k = self.d.contact[c]
            pair = self.m.geom_bodyid[k.geom1], self.m.geom_bodyid[k.geom2]
            for s in (0, 1):
                if self.r.feet[s] in pair and 0 in pair:
                    mujoco.mj_contactForce(self.m, self.d, c, f)
                    out[s] += float(f[0])
        return out

    def up(self):
        return bool(self.r.pos[0, 2] > 0.55 and self.r.R[0, 2, 2] > 0.7)

    def facts(self, ready=False):
        return {"up": self.up(), "calm": self.calm_for >= 10, "ready": ready, "goal": self.goal,
                "line": bool(np.hypot(*(self.r.pos[0, :2] - self.start)) > RACE), "moved": round(float(np.hypot(*(self.r.pos[0, :2] - self.start))), 2),
                "ball_moved": round(float(np.hypot(*self.p.ball[0, :2])), 2)}

    # ---- one decision
    def step(self, q):
        """Send joint targets, let 20 ms pass."""
        self.last_q = np.asarray(q, float).reshape(1, 29)
        self.p.advance(self.last_q)
        self.look()
        self.t += 1
        b, a = self.p.ball[0], self.prev
        self.goal |= bool(a[0] < SPOT + BALL_R <= b[0] and abs(b[1]) < GOAL_W / 2 and b[2] < GOAL_H)
        self.prev = b.copy()
        still = self.r.pos[0, 2] > 0.66 and self.r.R[0, 2, 2] > 0.92 and np.hypot(*self.r.v[0, :2]) < 0.5
        self.calm_for = self.calm_for + 1 if still else 0
        now = self.up()
        self.low = 0 if now else self.low + 1
        if self.low == 10:                       # down for 0.2 s
            self.falls += 1

    def put_ball(self, here=True):
        q, v = self.p.bq, self.p.bv
        self.d.qpos[q:q + 7] = [0, 0 if here else 40, BALL_R, 1, 0, 0, 0]
        self.d.qvel[v:v + 6] = 0
        self.p.read()
        self.goal, self.prev = False, self.p.ball[0].copy()

    # ---- walking
    def begin_walk(self):
        self.g.reset(0)

    def walk(self, forward, turn, side=0.0):
        """Joint targets for a walking command."""
        self.g.tick(np.array([[forward, side, turn]]))
        return self.g.targets(self.walker(self.g.obs().astype(np.float32)))

    def approach(self):
        """Along the line y = 0 to the stopping point; the last metre slowly. Returns targets, or None on arrival."""
        gap = self.spot[0] - BEHIND - self.r.pos[0, 0]
        if gap <= 0:
            return None
        err = -np.clip(0.5 * self.r.pos[0, 1], -0.5, 0.5) - self.r.yaw()[0]
        err = np.arctan2(np.sin(err), np.cos(err))
        return self.walk(min(WALK, max(0.3, 1.2 * gap)) * max(0.0, np.cos(err)), np.clip(3 * err, -1, 1))

    def go_back(self):
        """Walk to 4 m behind the ball's spot. Returns targets, or None once there."""
        to = self.spot - [4.0, 0.0] - self.r.pos[0, :2]
        if self.r.pos[0, 0] < self.spot[0] - 3.4 and abs(self.r.pos[0, 1]) < 1.5:
            return None
        err = np.arctan2(to[1], to[0]) - self.r.yaw()[0]
        err = np.arctan2(np.sin(err), np.cos(err))
        return self.walk(1.5 * max(0.0, np.cos(err)), np.clip(3 * err, -1, 1))
