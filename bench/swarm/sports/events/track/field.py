"""Jumps: standing long, running long, high. One body, x = 0 is the take-off line (or the bar's plane); training classes below."""
from pathlib import Path

import numpy as np

from g1 import DT, FLIP, MIRROR, N, Lane

HERE = Path(__file__).parent
G = 9.81
SENSE = '<sensor><subtreelinvel name="com_v" body="pelvis"/></sensor>'


class Jump(Lane):
    """Adds to the running senses: distance to the line, in the air, landed, bar height. Keeps the referee's marks."""

    EXTRA, EXTRA_XML = 6, SENSE
    RUNUP = (3.0, 7.0)
    lopsided = 1.0                               # 0: left and right joints move as mirror images
    REACH = 0.0                                  # predicted flight that earns nothing yet
    AFTER = 50                                   # decisions between the landing and the end of the attempt

    def setup(self):
        k = self.k
        self.air, self.landed, self.since = np.zeros(k, bool), np.zeros(k, bool), np.zeros(k, int)
        self.mark, self.takeoff = np.full(k, np.nan), np.full(k, np.nan)      # rearmost mark beyond the line; last contact before it
        self.last_foot = np.zeros((k, 2), bool)                              # which feet made that last contact
        self.aim = np.zeros(k)                                               # metres the skill is told the line is further on
        self.push, self.seen = np.zeros(k), np.zeros((k, 2))                  # when each foot last touched before the landing
        self.reach, self.h, self.over = np.zeros(k), np.zeros(k), np.zeros(k, bool)
        self.com, self.com_v = np.zeros((k, 3)), np.zeros((k, 3))

    def begin(self, i):
        self.air[i] = self.landed[i] = False
        self.push[i] = self.seen[i] = 0
        self.since[i], self.mark[i], self.takeoff[i], self.reach[i] = 0, np.nan, np.nan, self.REACH

    def joints(self, act):
        if self.lopsided < 1:                    # a two-footed jump: left and right mostly do the same
            a = np.clip(act[:, :N], -12, 12)
            even = (a + a[:, MIRROR] * FLIP) / 2
            act = np.concatenate([even + np.where(self.landed, 1, self.lopsided)[:, None] * (a - even), act[:, N:]], 1)
        return super().joints(act)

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
        self.seen[before] = np.where(self.last_foot[before], self.t[before, None] + o[before, 16:18] / self.nsub, self.seen[before])
        self.mark[first] = 1e9
        self.landed |= first
        self.was = self.distance()
        m = touch & self.landed & (self.since < 1 / DT)
        self.mark[m] = np.minimum(self.mark[m], o[m, 8])
        self.since += self.landed

    def extra_obs(self):
        x = self.qpos[:, 0] - self.aim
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
    MIN_SPEED, RUNUP = 4.0, (1.2, 5.0)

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
        flat = self.fallen()                             # after the landing a fall is played out: what the body touches is the mark
        down = flat & ~self.landed
        pred = self.range()
        ok = self.air & ~self.landed & (self.last_foot.sum(1) == 1) & (np.nan_to_num(self.takeoff, nan=-9) > -1.5)
        gain = np.where(ok, np.maximum(pred - self.reach, 0), 0)
        self.reach = np.where(ok, np.maximum(self.reach, pred), self.reach)
        d = self.distance()
        jump = d - self.was
        done = self.landed & (self.since >= self.AFTER)
        w = self.qvel[:, 3:6]
        vz = np.maximum(self.com_v[:, 2], 0)
        push = np.where(self.landed | (self.com[:, 0] < -1.5), 0, np.clip(self.com_v[:, 0], 0, 6) * vz)
        launch, self.push = np.maximum(push - np.maximum(self.push, 1), 0), np.maximum(self.push, push)
        board = 4 * (self.since == 1) * np.clip(1 + np.nan_to_num(self.takeoff, nan=-1), 0, 1)       # leaving close to the line
        r = 0.02 * self.qvel[:, 0] * ~self.landed + 0.5 * launch + 3.0 * gain + 10 * jump + board + 0.1 * (self.landed & ~flat) - 0.003 * ((self.last - self.prev) ** 2).mean(1) \
            - 0.1 * np.abs(self.qpos[:, 1]) - 0.004 * (w[:, 0] ** 2 + w[:, 2] ** 2) - 3 * down
        return r, down | done, {"official": np.where(down | done, d, 0), "up": (~flat).astype(float), "board": np.nan_to_num(self.takeoff), "reach": self.reach.copy(), "push": self.push.copy()}


class StandLong(Jump):
    HORIZON, REACH, CROUCHED, STAY, lopsided = 110, -0.1, 0.3, 0.4, 0.1

    def still(self):
        return np.ones(self.k, bool)

    def command(self):
        self.cmd[:] = 0

    def reset_state(self, i):
        self.begin(i)
        self.phase[i] = 0
        d = self.d[i]
        d.qpos[0] = -0.17                               # toes end 5 cm behind the line
        a = self.rng.uniform(-0.05, 0.05) / 2
        d.qpos[3:7] = np.cos(a), 0, 0, np.sin(a)
        if self.train and self.rng.random() < self.CROUCHED:      # practice from the middle of the jump: crouched, tipping forward
            deep, lean, v = self.rng.uniform(0, 1), self.rng.uniform(0, 0.5), self.rng.uniform(0, 1.3)
            for leg in (0, 6):
                d.qpos[7 + leg] -= 0.8 * deep + 0.4 * lean
                d.qpos[7 + leg + 3] += 1.1 * deep
                d.qpos[7 + leg + 4] -= 0.3 * deep + 0.3 * lean
            d.qpos[3:7] = np.cos(lean / 2), 0, np.sin(lean / 2), 0
            for arm in (15, 22):
                d.qpos[7 + arm] += self.rng.uniform(0, 1.2)       # arms back
            d.qvel[0], d.qvel[4] = v, v / 0.6

    def reward(self):
        flat = self.fallen()                             # after the landing a fall is played out: what the body touches is the mark
        down = flat & ~self.landed
        pred = self.range()
        ok = self.air & ~self.landed
        gain = np.where(ok, np.maximum(pred - self.reach, 0), 0)
        self.reach = np.where(ok, np.maximum(self.reach, pred), self.reach)
        d = self.distance()
        lag = np.abs(self.seen[:, 0] - self.seen[:, 1])                            # both feet must leave together
        jump = (d - self.was) * np.maximum(1 - lag / 10, 0) * np.where(lag > 0.8, 0.3, 1)
        done = self.landed & (self.since >= self.AFTER)
        step = self.landed & ((d <= 0) | (lag > 8))                               # walked over the line
        done |= step
        w = self.qvel[:, 3:6]
        # upward and forward speed together, still on the ground: a standing robot never leaves it by chance
        vz = np.maximum(self.com_v[:, 2], 0)
        push = np.where(self.landed, 0, np.clip(self.com_v[:, 0], 0, 3) * vz + 0.05 * vz ** 2)
        launch, self.push = np.maximum(push - self.push, 0), np.maximum(self.push, push)
        # landing with the centre of mass (and where it is heading) behind the feet means sitting down
        behind = np.where(self.landed & (self.since < 25), np.clip(np.minimum(self.feet[:, :, 0].min(1), 9) - self.com[:, 0] - 0.2 * self.com_v[:, 0], 0, 1), 0)
        r = 1.0 * launch + 5.0 * gain + 8 * jump - 0.5 * behind - 0.03 * self.air * w[:, 1] ** 2 + self.STAY * (self.landed & ~flat) * np.clip(self.R[:, 2, 2], 0, 1) - 0.02 * ~self.landed - 0.002 * ((self.last - self.prev) ** 2).mean(1) \
            - 0.004 * (w[:, 0] ** 2 + w[:, 2] ** 2) - 2 * down - 2 * step
        return r, down | done, {"official": np.where((down | done) & (lag <= 1), d, 0), "far": d, "lag": lag.astype(float), "up": (~flat).astype(float), "reach": self.reach.copy(), "push": self.push.copy()}


class High(Jump, Bank):
    """Over a bar that ends the attempt when touched. The bar rises as each robot's own clearances allow."""

    HORIZON, RUNUP, AFTER = 170, (3.0, 5.5), 40
    LOW, TOP, START = 0.04, 1.0, 0.08
    # thicker than the real bar (25 mm radius against 15) so that a pass leaves room; its top is at h
    ARENA = '<body name="prop0" mocap="true" pos="0 0 .1"><geom name="prop0" type="capsule" euler="1.5707963 0 0" size=".025 1.9" contype="1" conaffinity="2" rgba=".95 .75 .1 1"/></body>'

    def setup(self):
        super().setup()
        self.load()
        self.level = np.full(self.k, self.START)
        self.bodies = self.ms[0].body("prop0").id

    def reset_state(self, i):
        self.begin(i)
        self.draw(i, -self.rng.uniform(*self.RUNUP))
        self.h[i] = self.rng.uniform(max(self.LOW, self.level[i] - 0.12), self.level[i] + 0.02)
        self.d[i].mocap_pos[0] = 0, 0, self.h[i] - 0.025

    settle = RunLong.settle

    def reward(self):
        x = np.stack([d.xpos[1:self.bodies, 0].min() for d in self.d])                        # the robot without the bar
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
