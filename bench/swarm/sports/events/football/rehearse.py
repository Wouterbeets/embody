"""Rehearse the last steps before the ball: rough physics plays many small variations of the policy's next half second,
and the variation whose ball goes where it should is the one that is done. Its predicted launch is also the bet.

The rough model is the trainer's (no arm or trunk collisions, welded fingers), but with 1 ms steps and a round friction cone near
the ball. It calls the judge's launch to 1 to 2 degrees from 0.3 s before contact (the trainer's own settings: 4 degrees). Earlier than
that it is useless, so the plan is made anew every few decisions.
Rehearsing takes seconds; the simulated world waits for it.
"""
import mujoco
import numpy as np

from flight import carry, cross
from gait import KD, KP
from kick import Striker
from pitch import LIMB, SPOT, Physics, Robot, build

STEER = np.array([*range(12), 12, 14])            # both legs, waist yaw and pitch: joints that a variation may shift
WIDTH = np.array([0.20, 0.13, 0.20, 0.20, 0.20, 0.10] * 2 + [0.15, 0.10])
SHAKES, SHAKE = 8, 0.03                           # disturbed repeats of each finalist, and by how much (rad)


class Rehearsal:
    def __init__(self, pi, count=128, rounds=3, seed=0):
        self.pi, self.k, self.rounds, self.rng = pi, count, rounds, np.random.default_rng(seed)
        self.m = build(fast=True, goal=False, dt=0.001)
        self.m.opt.cone, self.m.opt.iterations, self.m.opt.ls_iterations = mujoco.mjtCone.mjCONE_ELLIPTIC, 100, 50
        self.d = [mujoco.MjData(self.m) for _ in range(count)]
        self.r = Robot(self.m, self.d)
        self.p = Physics(self.m, self.d, [self.r], KP, KD)
        self.s = Striker(self.r, self.p)
        self.map = None

    def _load(self, m, d, robot, s):
        if self.map is None:                                           # the judge also has fingers, and perhaps a keeper
            q, v = [], []
            for j in range(self.m.njnt):
                n = self.m.joint(j).name
                a = m.joint(n if n == "ball" else robot.prefix + n)
                w = (7, 6) if self.m.jnt_type[j] == 0 else (1, 1)
                q += range(a.qposadr[0], a.qposadr[0] + w[0]); v += range(a.dofadr[0], a.dofadr[0] + w[1])
            self.map = np.array(q), np.array(v)
        q, v, g, own = d.qpos[self.map[0]], d.qvel[self.map[1]], self.s.g, s.g
        for x in self.d:
            x.time, x.qpos[:], x.qvel[:], x.qacc_warmstart[:] = 1.0, q, v, 0
        for name in ("phase", "rate", "act", "was", "cmd"):
            getattr(g, name)[:] = getattr(own, name)[0]
        g.fresh[:] = False
        for name in ("want", "pace", "spot", "t0", "since"):
            getattr(self.s, name)[:] = getattr(s, name)[0]
        mujoco.mj_kinematics(self.m, self.d[0])                         # poses for the first look; the same for all
        self.r.read_one(0, self.d[0])
        for name in ("pos", "quat", "v", "w", "q", "dq", "R", "foot", "hand"):
            getattr(self.r, name)[:] = getattr(self.r, name)[0]
        self.p.read()

    def play(self, shift, horizon=45, after=22):
        """Run all variations. Returns launch velocity and place, whether each stayed up, and whether a foot struck cleanly."""
        k, full = self.k, np.zeros((self.k, 29))
        full[:, STEER] = shift
        v, p0, foul, up = np.full((k, 3), np.nan), np.zeros((k, 3)), np.zeros(k, bool), np.ones(k, bool)
        for t in range(horizon):
            q = self.s.g.targets(self.pi(self.s.obs().astype(np.float32))) + full * (self.s.t0 < 0)[:, None]
            self.p.advance(np.clip(q, self.r.lo, self.r.hi))
            self.r.read(); self.p.read()
            self.s.watch(np.full(k, t))
            now = (self.s.t0 >= 0) & (t == self.s.t0 + 3)
            v[now], p0[now] = self.p.ball_v[now], self.p.ball[now]
            foul |= (self.p.touch & LIMB) > 0
            up &= (self.r.pos[:, 2] > 0.55) & (self.r.R[:, 2, 2] > 0.75)
            if (self.s.t0 >= 0).all() and t > self.s.t0.max() + after:
                break
        up &= np.array([d.time > 1.0 for d in self.d])                        # MuJoCo restarts a world that blew up
        return v, p0, up, foul

    def plan(self, m, d, robot, s, score, warm=None):
        """score(v, p0) -> value of each launch. Returns the best shift found, its value, and the launch it should give.

        All rounds but the last search. The last plays the most promising variations SHAKES times each, slightly disturbed, and keeps
        the one that does best on average: the single best of 128 rehearsals is mostly luck and does not survive the judge."""
        def value(x):
            self._load(m, d, robot, s)
            v, p0, up, foul = self.play(x)
            hit = np.isfinite(v[:, 0])
            return v, np.where(hit, score(np.where(hit[:, None], v, [0.1, 0, 0]), p0), -8.0) - 3.0 * ~up - 1.0 * foul - 0.5 * (x ** 2).sum(1)
        n = len(STEER)
        mean, width = np.zeros(n) if warm is None else warm.copy(), WIDTH.copy() * (1 if warm is None else 0.6)
        seen, worth = np.zeros((1, n)), np.array([-1e9])
        for _ in range(self.rounds - 1):
            x = mean + width * self.rng.standard_normal((self.k, n))
            x[0], x[1] = mean, seen[np.argmax(worth)]
            x = np.clip(x, -0.7, 0.7)
            y = value(x)[1]
            seen, worth = np.concatenate([seen, x]), np.concatenate([worth, y])
            top = x[np.argsort(-y)[:self.k // 8]]
            mean, width = top.mean(0), 0.5 * width + 0.5 * top.std(0)
        x = np.concatenate([mean[None], seen[np.argsort(-worth)[:self.k // SHAKES - 1]]])
        shaken = np.repeat(x, SHAKES, 0)
        shaken += SHAKE * self.rng.standard_normal(shaken.shape) * (np.arange(self.k) % SHAKES > 0)[:, None]
        v, y = value(shaken)
        y = y.reshape(-1, SHAKES).mean(1)
        i = int(np.argmax(y))
        return y[i], x[i], np.median(np.nan_to_num(v.reshape(-1, SHAKES, 3)[i]), 0)


def on_target(target, line=SPOT):
    """Value of a launch when the ball should cross the goal plane at target (y, z)."""
    def score(v, p0):
        at = cross(p0, v, line, h=0.01, until=2.5)
        miss = np.hypot(at[:, 0] - target[0], at[:, 1] - target[1])
        turn = np.abs(np.arctan2(v[:, 1], v[:, 0]) - np.arctan2(target[0], line))
        speed = np.linalg.norm(v, axis=1)
        return np.where(np.isfinite(miss), -np.minimum(miss, 4), -4.5 - 2 * np.minimum(turn, 1.5) + 0.1 * np.minimum(speed, 8)) + 0.05 * np.minimum(speed, 12)
    return score


def far(v, p0):
    """Value of a launch when it only has to fly."""
    return carry(v) + 0.1 * np.linalg.norm(v, axis=1) - 0.05 * np.degrees(np.abs(np.arctan2(v[:, 1], v[:, 0])))
