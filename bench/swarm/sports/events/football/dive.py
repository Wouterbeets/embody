"""Dives: joint-target key poses found by search in the trainer's physics. `python dive.py` builds the library (dives.npz, all to the left);
in a match the nearest dives are rehearsed against the real shot, varied a little, and the best one is done."""
import sys
from pathlib import Path

import mujoco
import numpy as np

from flight import aim, cross
from gait import FLIP, KD, KP, MIRROR, Q0
from pitch import BALL_R, GOAL_H, GOAL_W, SPOT, Physics, Robot, build

HERE = Path(__file__).parent
TEE = BALL_R + 0.005                    # a shot starts clear of the turf: MuJoCo's sliding contact would pop it up
LINE = SPOT - 0.12                      # the keeper's pelvis stands this far out, facing the spot
JOINT = np.array([0, 1, 3, 6, 7, 9, 10, 12, 13, 15, 16, 18, 22, 23, 25])      # hips, knees, right ankle, waist, shoulders, elbows
WIDTH = np.array([0.5, 0.5, 0.6, 0.5, 0.5, 0.6, 0.3, 0.4, 0.4, 0.8, 0.8, 0.6, 0.8, 0.8, 0.6])
KNOTS = np.array([0.0, 0.18, 0.45, 0.8])                                       # s after the shot; the first pose is the stance
N = len(JOINT) * (len(KNOTS) - 1)


def poses(x, t):
    """Joint targets (k, 29) at t seconds for dives x (k, N), leftwards."""
    knots = x.reshape(len(x), -1, len(JOINT))
    q = np.tile(Q0, (len(x), 1))
    j = np.searchsorted(KNOTS, t, "right") - 1
    if j >= len(KNOTS) - 1:
        q[:, JOINT] += knots[:, -1]
    else:
        f = (t - KNOTS[j]) / (KNOTS[j + 1] - KNOTS[j])
        q[:, JOINT] += (knots[:, j - 1] if j else 0) * (1 - f) + knots[:, j] * f
    return q


def turned(q, right):
    """The same pose to the other side."""
    return q[:, MIRROR] * FLIP if right else q


class Diver:
    def __init__(self, count=64, seed=0):
        self.k, self.rng = count, np.random.default_rng(seed)
        self.m = build(robots=(("", (0, 0, 0), 0.0),), fast=True, tumble=True)
        self.d = [mujoco.MjData(self.m) for _ in range(count)]
        self.r = Robot(self.m, self.d)
        self.p = Physics(self.m, self.d, [self.r], KP, KD)
        b = lambda n: self.m.body(n).id
        self.parts = [b(f"{s}_{j}") for s in ("left", "right") for j in ("wrist_yaw_link", "wrist_roll_link", "elbow_link", "shoulder_yaw_link", "knee_link",
                                                                         "ankle_roll_link", "hip_yaw_link")] + [b("torso_link"), b("pelvis")]
        self.map = None

    def load(self, m, d, prefix=""):
        if self.map is None:
            q, v = [], []
            for j in range(self.m.njnt):
                n = self.m.joint(j).name
                a, w = m.joint(n if n == "ball" else prefix + n), (7, 6) if self.m.jnt_type[j] == 0 else (1, 1)
                q += range(a.qposadr[0], a.qposadr[0] + w[0]); v += range(a.dofadr[0], a.dofadr[0] + w[1])
            self.map = np.array(q), np.array(v)
        self.start = d.qpos[self.map[0]].copy(), d.qvel[self.map[1]].copy()

    def play(self, x, right, t0=0.0, until=1.3):
        """From the loaded state, t0 seconds after the shot. Returns for each dive: saved, how near a
        limb's middle came to the ball, and how far in front of the line the ball was stopped."""
        for d in self.d:
            d.time, d.qpos[:], d.qvel[:], d.qacc_warmstart[:] = 1.0, *self.start, 0
        gap, saved, deep = np.full(self.k, 9.0), np.ones(self.k, bool), np.full(self.k, -9.0)
        for n in range(int((until - t0) / 0.02)):
            q = np.clip(turned(poses(x, t0 + n * 0.02 + 0.02), right), self.r.lo, self.r.hi)
            self.p.advance(q)
            self.p.read()
            b = self.p.ball
            deep = np.maximum(deep, b[:, 0])
            if b[:, 0].max() > SPOT - 2.5:
                part = np.array([d.xpos[self.parts] for d in self.d])
                gap = np.minimum(gap, np.linalg.norm(part - b[:, None], axis=2).min(1))
            saved &= ~((b[:, 0] > SPOT + BALL_R) & (np.abs(b[:, 1]) < GOAL_W / 2) & (b[:, 2] < GOAL_H))
        saved &= np.array([d.time > 1.0 for d in self.d])                     # MuJoCo restarts a world that blew up
        # a save by a hair in one model is a goal in the other: search() asks for the middle of a limb, well in front of the line
        return saved, gap, SPOT - deep

    def search(self, x0, right, t0, until, rounds, width=1.0):
        """Cross-entropy search from the dives x0 (n, N). Returns (value, dive, saved)."""
        mean, sd, best = np.mean(x0, 0), np.tile(WIDTH, len(KNOTS) - 1) * width, (-99.0, x0[0], False)
        for n in range(rounds):
            x = mean + sd * self.rng.standard_normal((self.k, N))
            if n == 0:
                x[:len(x0)] = x0
            else:
                x[0], x[1] = best[1], mean
            x = np.clip(x, -2.6, 2.6)
            saved, gap, room = self.play(x, right, t0, until)
            y = 1.0 * saved + 1.0 * np.clip(room / 0.4, 0, 1) - 2.0 * np.maximum(gap - 0.05, 0) - 0.004 * (x ** 2).sum(1)
            order = np.argsort(-y)
            if y[order[0]] > best[0]:
                best = float(y[order[0]]), x[order[0]].copy(), bool(saved[order[0]])
            top = x[order[:max(6, self.k // 8)]]
            mean, sd = top.mean(0), 0.4 * sd + 0.6 * top.std(0)
        return best


def shoot(m, d, bq, bv, v):
    d.qpos[bq:bq + 3] = 0, 0, TEE
    d.qvel[bv:bv + 6] = [*v, 0, 0, 0]


def cells(z):
    """One worker's share of the library: every speed and reach at one height."""
    w = Diver(96, int(z * 100))
    r, d = w.r, w.d[0]
    r.put(0, d, (LINE, 0, 0.765), np.pi, Q0)
    for _ in range(25):                                                 # settle on the feet
        w.p.advance(np.tile(Q0, (w.k, 1)))
    out = []
    base = d.qpos.copy(), d.qvel.copy()
    for speed in (12.5, 11.2, 10.0):
        last = np.zeros(N)
        for y in (0.0, 0.35, 0.7, 1.05, 1.4, 1.75, 2.1, 2.45):
            v = aim(-y, z, speed)                                       # the keeper faces the spot: its left is -y
            at = cross([[0, 0, TEE]], [v], SPOT, h=0.01, until=2.5)[0]
            if not np.isfinite(at).all():
                continue
            d.qpos[:], d.qvel[:] = base
            shoot(w.m, d, w.p.bq, w.p.bv, v)
            w.start = d.qpos.copy(), d.qvel.copy()
            value, x, saved = w.search(np.array([last]), False, 0.0, at[2] + 0.2, 14)
            out.append(np.r_[abs(at[0]), at[1], at[2], value, saved, x])
            print(f"z {at[1]:.2f} y {abs(at[0]):.2f} in {at[2]:.2f} s: saved {saved} value {value:.2f}", flush=True)
            last = x
    return out


if __name__ == "__main__":
    import multiprocessing as mp
    with mp.Pool(4) as pool:
        rows = np.array(sum(pool.map(cells, (BALL_R, 0.6, 1.1, 1.55), chunksize=1), []))
    if (HERE / "dives.npz").exists() and "--fresh" not in sys.argv:       # keep what earlier searches found
        z = np.load(HERE / "dives.npz")
        old = np.c_[z["at"], z["value"], z["saved"], z["dive"]]
        rows = np.r_[rows, old[z["saved"]]]
    np.savez_compressed(HERE / "dives.npz", at=rows[:, :3], value=rows[:, 3], saved=rows[:, 4].astype(bool), dive=rows[:, 5:].astype(np.float32))
    print(f"{len(rows)} dives, {int(rows[:, 4].sum())} of them saves in the trainer's physics")
