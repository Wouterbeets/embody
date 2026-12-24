"""Training for the two stages after the catch. BANK holds states in which the stage before ended (see bank.py)."""
import numpy as np

import event
from event import HOOP, miss


def flight(p, v, dt, tick=0.02):
    """Will this free ball score? The official check on every tick of its path, and clear of the front of the ring."""
    n = np.arange(1, 60) * tick
    x = p[:, None, 0] + v[:, None, 0] * n - HOOP[0]
    y = p[:, None, 1] + v[:, None, 1] * n
    z = p[:, None, 2] + v[:, None, 2] * n - 4.905 * n * (n + dt) - HOOP[2]
    hit = x ** 2 + y ** 2 + z ** 2 < 0.05 ** 2
    ring = (np.hypot(np.maximum(np.abs(x + 0.105) - 0.275, 0), np.maximum(np.abs(y) - 0.24, 0)) < 0.13) \
        & ((np.abs(x + 0.105) > 0.15) | (np.abs(y) > 0.12)) & (z < 0.12) & (z > -0.52)
    first = np.where(hit.any(1), hit.argmax(1), 99)
    block = np.where(ring.any(1), ring.argmax(1), 99)
    return first < block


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
    SPEED, SPOT = 1.4, 1.3      # walking speed, and how far in front of the hoop to stop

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
            + 0.3 * np.where(dist > 0.3, self.gait(0.55), self.contact.all(1)) \
            + 1.0 * np.exp(-dist / 0.3) * (1 + np.exp(-10 * (self.qvel[:, :2] ** 2).sum(1))) - 0.6 * np.minimum(np.abs(yaw), 1) - 0.05 * self.smooth() \
            - 0.01 * (self.qvel[:, 3:6] ** 2).sum(1)
        return r, dead, {"official": off, "kept": ~gone * 1.0, "fell": (self.headz < 1.3) * 1.0, "dist": dist,
                         "arrived": (dist < 0.25) * 1.0}


class Shoot(ShootBody, After):
    NEAR, FAR = 1.05, 1.55       # closer than this the ball meets the underside of the ring
    PACE = 0.3
    AS_IS = False
    CUT = True          # end the episode at release and work the flight out on paper: 15 steps instead of 65

    def reset_state(self, i):
        if self.AS_IS:                 # start exactly where the carry left off
            self.from_bank(i)
            self.paid[i], self.gapr[i], self.top[i], self.lifted[i], self.aimed[i] = False, 3.0, 0, 0, 0
            return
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
        self.paid[i], self.gapr[i], self.top[i], self.lifted[i], self.aimed[i] = False, 3.0, 0, 0, 0

    def setup(self):
        super().setup()
        self.paid = np.zeros(self.k, bool)
        self.gapr, self.top, self.lifted, self.aimed = (np.zeros(self.k) for _ in range(4))

    def reward(self):
        off = self.official()
        gap, ok, apex = miss(self.bp, self.bv)
        # a throw that stays below the hoop is judged where it peaks, so aim is learned before height is certain
        t_up = np.maximum(self.bv[:, 2], 0) / 9.81
        peak = np.hypot(self.bp[:, 0] + self.bv[:, 0] * t_up - HOOP[0], self.bp[:, 1] + self.bv[:, 1] * t_up)
        g = np.where(ok, gap, peak)
        high = apex > HOOP[2] + 0.17
        good = np.clip((apex - 1.8) / 0.62, 0, 1) * (0.5 * np.clip(1 - g / 3, 0, 1) + 0.25 * np.exp(-g / 0.5) + 0.25 * np.exp(-g / 0.12))
        lift = np.clip((apex - 1.35) / 1.1, 0, 1)
        # pays once for each new best while the ball is still in the arms, so there is nothing to gain by waiting
        mine = ~self.paid & (self.t > 1)
        more = 20 * np.maximum(lift - self.lifted, 0) * mine + 30 * np.maximum(good - self.aimed, 0) * mine
        self.lifted = np.where(mine, np.maximum(self.lifted, lift), self.lifted)
        self.aimed = np.where(mine, np.maximum(self.aimed, good), self.aimed)
        out = (self.free == 3) & ~self.paid & ~self.hit_hoop
        self.paid |= out
        self.gapr = np.where(out, np.where(ok & high, gap, 3.0), self.gapr)
        self.top = np.where(out, apex, self.top)
        real = self.gap3 < 0.05
        paper = out & flight(self.bp, self.bv, self.m.opt.timestep)
        score = paper if self.CUT else real
        low = self.bp[:, 2] < 0.9
        fell = (self.headz < 1.2) | (self.upright < 0.5)
        r = -self.PACE + 0.3 * self.stand() + more - 0.03 * self.smooth() \
            + out * (10 * lift + 80 * good + 60 * np.where(ok & high, np.exp(-(gap / 0.07) ** 2), 0)) \
            + 60 * score - 10 * fell - 5 * (low & ~self.paid) \
            - out * self.CUT * (np.minimum((self.qvel[:, 3:5] ** 2).sum(1), 10) + 10 * (1 - self.upright))
        if self.CUT:
            low = low | out
        return r, score | low | fell, {"official": off + 1000 * score, "basket": score * 1.0, "shot": self.paid * 1.0,
                                       "gap": self.gapr.copy(), "apex": self.top.copy(), "fell": fell * 1.0}


class LandBody(event.Body):
    HORIZON, CADENCE = 70, 0


class Land(LandBody, After):
    """After the release: stay up until the ball arrives (about 40 steps), and after it."""
    BANK = "/tmp/r/bank_release.npz"

    def reset_state(self, i):
        self.from_bank(i)

    def reward(self):
        z = self.qpos[:, 2]
        dead = z < 0.5
        r = 1.0 + 1.0 * np.clip((z - 0.5) / 0.4, 0, 1) + 1.0 * np.clip(self.upright, 0, 1) + 1.0 * self.stand() \
            - 0.03 * self.smooth() - 0.01 * np.minimum((self.qvel[:, 3:6] ** 2).sum(1), 50)
        return r, dead, {"official": self.t * 1.0, "stood": (self.headz > 1.3) * 1.0, "sunk": dead * 1.0}
