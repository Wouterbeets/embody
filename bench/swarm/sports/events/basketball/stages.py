"""Training for the two stages after the catch. BANK holds states in which the stage before ended (see bank.py)."""
import numpy as np

import event
from event import HOOP, miss


class After(event.Train):
    BANK = "/tmp/r/bank_catch.npz"

    def setup(self):
        super().setup()
        z = np.load(self.BANK)
        self.bank = {k: z[k] for k in ("qpos", "qvel", "last", "side")}

    def from_bank(self, i, x=None, y=0.0, turn=0.0):
        """Put a banked state on the floor at (x, y), turned by `turn` relative to its own heading (None keeps it)."""
        d, b = self.d[i], self.bank
        j = self.rng.integers(len(b["side"]))
        p, v = b["qpos"][j].copy(), b["qvel"][j].copy()
        if x is not None:
            c, s = np.cos(turn), np.sin(turn)
            R = np.array([[c, -s], [s, c]])
            o = p[:2].copy()
            for a in (0, len(p) - 7):
                p[a:a + 2] = R @ (p[a:a + 2] - o) + [x, y]
                w, q1, q2, q3 = p[a + 3:a + 7]
                ch, sh = np.cos(turn / 2), np.sin(turn / 2)
                p[a + 3:a + 7] = ch * w - sh * q3, ch * q1 - sh * q2, ch * q2 + sh * q1, ch * q3 + sh * w
            for a in (0, len(v) - 6):
                v[a:a + 2] = R @ v[a:a + 2]
        p[self.qa] += self.rng.normal(0, 0.005, len(self.qa))
        d.qpos[:], d.qvel[:] = p, v
        self.last[i] = self.prev[i] = b["last"][j]
        self.side[i], self.touched[i] = b["side"][j], True
        return j


class CarryBody(event.Body):
    HORIZON, CADENCE, RATE = 450, 1.4, 0.3
    SPEED, SPOT = 1.4, 0.75      # walking speed, and how far in front of the hoop to stop

    def flipped(self):
        return self.phase >= 0.5


class ShootBody(event.Body):
    HORIZON, CADENCE = 120, 0


class Carry(CarryBody, After):
    def reset_state(self, i):
        if self.train and self.rng.random() < 0.5:
            self.from_bank(i, self.rng.uniform(0, HOOP[0] - self.SPOT), self.rng.uniform(-0.6, 0.6), self.rng.uniform(-0.8, 0.8))
        else:
            self.from_bank(i)
        self.phase[i] = self.rng.random()

    def reward(self):
        off = self.official()
        to = np.array([HOOP[0] - self.SPOT, 0]) - self.qpos[:, :2]
        dist = np.linalg.norm(to, axis=1)
        want = to / np.maximum(dist, 1e-6)[:, None] * np.minimum(self.SPEED, 1.5 * dist)[:, None]
        err = np.linalg.norm(self.qvel[:, :2] - want, axis=1)
        aim = np.arctan2(HOOP[1] - self.qpos[:, 1], np.maximum(HOOP[0] - self.qpos[:, 0], 0.3))
        yaw = np.arctan2(np.sin(self.heading() - aim), np.cos(self.heading() - aim))
        gone = (self.bp[:, 2] < 0.8) | (np.linalg.norm(self.rel[:, :2], axis=1) > 0.9)
        dead = gone | (self.headz < 1.3) | (self.upright < 0.6)
        r = 0.3 + 1.5 * np.exp(-2 * err ** 2) + 0.5 * np.maximum(0, (self.qvel[:, :2] * want).sum(1)) / self.SPEED \
            + 0.5 * self.stand() + 0.5 * self.near() + 0.5 * self.held * np.exp(-(self.relv ** 2).sum(1)) \
            + 0.3 * self.gait(0.55) - 0.6 * np.minimum(np.abs(yaw), 1) - 0.05 * self.smooth() \
            - 0.01 * (self.qvel[:, 3:6] ** 2).sum(1)
        return r, dead, {"official": off, "kept": ~gone * 1.0, "fell": (self.headz < 1.3) * 1.0, "dist": dist,
                         "arrived": (dist < 0.25) * 1.0}


class Shoot(ShootBody, After):
    NEAR, FAR = 0.6, 1.3
    PACE = 0.3

    def reset_state(self, i):
        r, a = self.rng.uniform(self.NEAR, self.FAR), self.rng.normal(0, 0.12)
        x, y = HOOP[0] - r * np.cos(a), r * np.sin(a)
        j = self.from_bank(i, 0.0, 0.0, 0.0)
        # the banked heading is removed, then the robot faces the hoop give or take 0.15 rad
        w, qx, qy, qz = self.d[i].qpos[3:7]
        yaw = np.arctan2(2 * (w * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz))
        state = self.rng.bit_generator.state
        p, v = self.bank["qpos"][j], self.bank["qvel"][j]
        keep = self.bank
        self.bank = {"qpos": p[None], "qvel": v[None], "last": keep["last"][j][None], "side": keep["side"][j][None]}
        self.from_bank(i, x, y, -yaw - a + self.rng.normal(0, 0.15))
        self.bank = keep
        self.paid = getattr(self, "paid", np.zeros(self.k, bool)); self.paid[i] = False
        self.gapr = getattr(self, "gapr", np.full(self.k, 3.0)); self.gapr[i] = 3.0

    def reward(self):
        off = self.official()
        gap, ok, apex = miss(self.bp, self.bv)
        high = apex > HOOP[2] + 0.17
        good = np.where(ok & high, np.exp(-gap / 0.4), 0)
        lift = np.clip((apex - 1.2) / 1.25, 0, 1)
        out = (self.free == 3) & ~self.paid & ~self.hit_hoop
        self.paid |= out
        self.gapr = np.where(out, np.where(ok & high, gap, 3.0), self.gapr)
        score = self.gap3 < 0.05
        low = self.bp[:, 2] < 0.9
        fell = (self.headz < 1.2) | (self.upright < 0.5)
        r = -self.PACE + 0.3 * self.stand() + 0.6 * ~self.paid * (good + 0.5 * lift ** 2) \
            + out * (5 * lift + 15 * good + 40 * np.where(ok & high, np.exp(-(gap / 0.08) ** 2), 0)) \
            + 100 * score - 10 * fell - 5 * (low & ~self.paid) - 0.03 * self.smooth()
        return r, score | low | fell, {"official": off + 1000 * score, "basket": score * 1.0, "shot": self.paid * 1.0,
                                       "gap": self.gapr.copy(), "fell": fell * 1.0}
