"""Jumps: standing long, running long, high. One body, x = 0 is the take-off line (or the bar's plane); training classes below."""
from pathlib import Path

import numpy as np

from g1 import DT, G1, N, Lane

HERE = Path(__file__).parent
G = 9.81
SENSE = '<sensor><subtreelinvel name="com_v" body="pelvis"/></sensor>'


class Jump(Lane):
    """Adds to the running senses: distance to the line, in the air, landed, bar height. Keeps the referee's marks."""

    EXTRA, EXTRA_XML = 6, SENSE
    RUNUP = (3.0, 7.0)
    AFTER = 50                                   # decisions between the landing and the end of the attempt

    def setup(self):
        k = self.k
        self.air, self.landed, self.since = np.zeros(k, bool), np.zeros(k, bool), np.zeros(k, int)
        self.mark, self.takeoff = np.full(k, np.nan), np.full(k, np.nan)      # rearmost mark beyond the line; last contact before it
        self.last_foot = np.zeros((k, 2), bool)                              # which feet made that last contact
        self.reach, self.h, self.over = np.zeros(k), np.zeros(k), np.zeros(k, bool)
        self.com, self.com_v = np.zeros((k, 3)), np.zeros((k, 3))

    def begin(self, i):
        self.air[i] = self.landed[i] = False
        self.since[i], self.mark[i], self.takeoff[i], self.reach[i] = 0, np.nan, np.nan, 0

    def after_step(self):
        o = self.info
        for i, d in enumerate(self.d):
            self.com[i], self.com_v[i] = d.subtree_com[1], d.sensordata[:3]
        touch = (o[:, 8] < 1e8)
        self.air = ~touch
        first = touch & ~self.landed & (o[:, 9] > 0)
        before = touch & ~self.landed & ~first
        self.takeoff[before] = np.maximum(o[before, 12], o[before, 13])
        self.last_foot[before] = o[before][:, 12:14] > -1e8
        self.mark[first] = 1e9
        self.landed |= first
        self.old_mark = np.where(first, 0, self.mark)
        m = touch & self.landed & (self.since < 1 / DT)
        self.mark[m] = np.minimum(self.mark[m], o[m, 8])
        self.since += self.landed

    def extra_obs(self):
        x = self.qpos[:, 0]
        return np.stack([np.clip(x, -8, 4) / 4, np.clip(x, -1, 1), self.air, self.landed, np.minimum(self.since, 50) / 25, 4 * self.h], 1)

    def range(self):
        """Where the centre of mass comes down to 0.5 m if the robot is in free flight now."""
        z, vz = self.com[:, 2] - 0.5, self.com_v[:, 2]
        return self.com[:, 0] + self.com_v[:, 0] * (vz + np.sqrt(np.maximum(vz ** 2 + 2 * G * z, 0))) / G

    def distance(self):
        return np.where(self.landed & (self.mark < 1e8), np.maximum(np.nan_to_num(self.mark), 0), 0)


class Bank:
    """Running states recorded from the sprint policy (bank.py), to start a jump at speed."""

    def load(self):
        z = np.load(HERE / "bank.npz")
        self.bank = {k: z[k] for k in z.files}

    def draw(self, i, x):
        b, d = self.bank, self.d[i]
        j = self.rng.integers(len(b["qpos"]))
        d.qpos[:36], d.qvel[:35] = b["qpos"][j], b["qvel"][j]
        d.qpos[0] = x
        self.last[i], self.phase[i], self.rate[i] = b["last"][j], b["phase"][j], b["rate"][j]
        self.prev[i] = self.last[i]
        self.t[i] = 0


class RunLong(Jump, Bank):
    HORIZON = 180
    MIN_SPEED = 0.0

    def setup(self):
        super().setup()
        self.load()
        keep = self.bank["qvel"][:, 0] > self.MIN_SPEED
        self.bank = {k: v[keep] for k, v in self.bank.items()}

    def reset_state(self, i):
        self.begin(i)
        self.draw(i, -self.rng.uniform(*self.RUNUP))

    def settle(self, i):
        import mujoco
        mujoco.mj_forward(self.ms[i], self.d[i])

    def reward(self):
        down = self.fallen()
        pred = self.range()
        ok = self.air & ~self.landed & (self.last_foot.sum(1) == 1) & (np.nan_to_num(self.takeoff, nan=-9) > -1.5)
        gain = np.where(ok, np.maximum(pred - np.maximum(self.reach, 0), 0), 0)
        self.reach = np.where(ok, np.maximum(self.reach, pred), self.reach)
        d = self.distance()
        jump = np.where(self.landed & (self.old_mark >= 0), d - np.where(self.since == 1, 0, np.minimum(np.nan_to_num(self.old_mark), 1e8)), 0)
        done = self.landed & (self.since >= self.AFTER)
        w = self.qvel[:, 3:6]
        r = 0.05 * self.qvel[:, 0] * ~self.landed + 1.0 * gain + 6 * jump + 0.1 * self.landed - 0.003 * ((self.last - self.prev) ** 2).mean(1) \
            - 0.1 * np.abs(self.qpos[:, 1]) - 0.004 * (w[:, 0] ** 2 + w[:, 2] ** 2) - 3 * (down & (self.since < self.AFTER))
        # a fall after a good landing keeps the jump; the attempt ends there
        return r, down | done, {"official": np.where(down | done, d, 0), "up": (~down).astype(float), "board": np.nan_to_num(self.takeoff)}


class StandLong(Jump):
    HORIZON = 110

    def still(self):
        return np.ones(self.k, bool)

    def command(self):
        self.cmd[:] = 0

    def reset_state(self, i):
        self.begin(i)
        self.phase[i] = 0
        self.d[i].qpos[0] = -0.17                       # toes end 5 cm behind the line
        a = self.rng.uniform(-0.05, 0.05) / 2
        self.d[i].qpos[3:7] = np.cos(a), 0, 0, np.sin(a)

    def reward(self):
        down = self.fallen()
        pred = self.range()
        ok = self.air & ~self.landed
        gain = np.where(ok, np.maximum(pred - np.maximum(self.reach, 0), 0), 0)
        self.reach = np.where(ok, np.maximum(self.reach, pred), self.reach)
        d = self.distance()
        jump = np.where(self.landed, d - np.where(self.since == 1, 0, np.minimum(np.nan_to_num(self.old_mark), 1e8)), 0)
        done = self.landed & (self.since >= self.AFTER)
        w = self.qvel[:, 3:6]
        r = 2.0 * gain + 8 * jump + 0.06 * self.landed - 0.02 * ~self.landed - 0.002 * ((self.last - self.prev) ** 2).mean(1) \
            - 0.004 * (w[:, 0] ** 2 + w[:, 2] ** 2) - 2 * (down & (self.since < self.AFTER))
        return r, down | done, {"official": np.where(down | done, d, 0), "up": (~down).astype(float), "reach": self.reach.copy()}


class High(Jump, Bank):
    """Over a bar that ends the attempt when touched. The bar rises as each robot's own clearances allow."""

    HORIZON, RUNUP, AFTER = 170, (3.0, 5.5), 40
    LOW, TOP, START = 0.15, 1.0, 0.2
    # thicker than the real bar (25 mm radius against 15) so that a pass leaves room; its top is at h
    ARENA = '<body name="prop0" mocap="true" pos="0 0 .1"><geom name="prop0" type="capsule" euler="1.5707963 0 0" size=".025 1.9" contype="1" conaffinity="2" rgba=".95 .75 .1 1"/></body>'

    def setup(self):
        super().setup()
        self.load()
        self.level = np.full(self.k, self.START)

    def reset_state(self, i):
        self.begin(i)
        self.draw(i, -self.rng.uniform(*self.RUNUP))
        self.h[i] = self.rng.uniform(max(self.LOW, self.level[i] - 0.12), self.level[i] + 0.02)
        self.d[i].mocap_pos[0] = 0, 0, self.h[i] - 0.025

    settle = RunLong.settle

    def reward(self):
        x = np.stack([d.xpos[1:, 0].min() for d in self.d])
        hit = self.info[:, 5] > 0
        down = self.fallen() | (self.info[:, 4] > 0) & ~self.landed
        passed = self.landed & (x > 0.1) & ~hit
        done = self.landed & (self.since >= self.AFTER)
        w = self.qvel[:, 3:6]
        one = self.last_foot.sum(1) == 1
        apex = self.com[:, 2] + np.maximum(self.com_v[:, 2], 0) ** 2 / (2 * G)
        ok = self.air & ~self.landed & one
        gain = np.where(ok, np.maximum(apex - np.maximum(self.reach, 0.68), 0), 0)
        self.reach = np.where(ok, np.maximum(self.reach, apex), self.reach)
        first = passed & ~self.over
        self.over |= passed
        r = 0.04 * np.minimum(self.qvel[:, 0], 4) * ~self.landed + 3 * gain + first * (4 + 6 * self.h + 2 * one) + 0.1 * self.over \
            - 0.003 * ((self.last - self.prev) ** 2).mean(1) - 0.1 * np.abs(self.qpos[:, 1]) - 0.004 * (w[:, 0] ** 2 + w[:, 2] ** 2) \
            - 2 * hit - 2 * (down & ~hit)
        end = down | done | hit
        for i in np.flatnonzero(end | (self.t >= self.HORIZON)):
            good = self.over[i] and one[i] and not hit[i]
            self.level[i] = np.clip(self.level[i] + (0.01 if good else -0.01), self.START, self.TOP)
        return r, end, {"official": np.where(end, self.over * self.h, 0), "clear": self.over.astype(float), "level": self.level.copy(),
                        "up": (~down).astype(float), "apex": self.reach.copy()}

    def begin(self, i):
        super().begin(i)
        self.over[i] = False
