"""Any speed from standing to 5 m/s, turning, braking and recovering from a landing: the skill that catches the robot after a jump."""
import numpy as np

from field import HERE
from g1 import Lane


class Train(Lane):
    HORIZON = 300

    def setup(self):
        self.want = np.zeros((self.k, 3))
        self.states = [dict(np.load(HERE / f)) for f in ("bank.npz", "landings.npz") if (HERE / f).exists()]

    def draw(self, i):
        v = self.rng.choice([0.0, self.rng.uniform(0.3, 2), self.rng.uniform(2, 5.5)], p=[0.45, 0.3, 0.25])
        self.want[i] = v, self.rng.uniform(-0.2, 0.2) * (v < 2), self.rng.uniform(-0.8, 0.8) * (0 < v < 3) * (self.rng.random() < 0.5)

    def reset_state(self, i):
        self.draw(i)
        if self.rng.random() < 0.7:
            b, d = self.states[self.rng.integers(len(self.states))], self.d[i]
            j = self.rng.integers(len(b["qpos"]))
            d.qpos[:36], d.qvel[:35] = b["qpos"][j], b["qvel"][j]
            d.qpos[:2] = 0
            self.last[i], self.phase[i], self.rate[i] = b["last"][j], b["phase"][j], b["rate"][j]
            self.placed = True

    placed = False

    def settle(self, i):
        import mujoco
        if self.placed:
            self.placed = False
            mujoco.mj_forward(self.ms[i], self.d[i])
        else:
            super().settle(i)

    def command(self):
        for i in np.flatnonzero(self.rng.random(self.k) < 0.006):
            self.draw(i)
        v = np.hypot(self.qvel[:, 0], self.qvel[:, 1])
        # brake down a ramp, as the judge's stopping skill does
        self.cmd[:] = self.want
        self.cmd[:, 0] = np.where(v - 1.2 > self.want[:, 0], v - 1.2, self.want[:, 0])

    def reward(self):
        yaw = np.arctan2(self.R[:, 1, 0], self.R[:, 0, 0])
        v, w = self.qvel[:, :3], self.qvel[:, 3:6]
        fwd, side = v[:, 0] * np.cos(yaw) + v[:, 1] * np.sin(yaw), v[:, 1] * np.cos(yaw) - v[:, 0] * np.sin(yaw)
        down = self.fallen() | (self.info[:, 4] > 0) & (self.t > 15)
        e = (fwd - self.cmd[:, 0]) ** 2 + (side - self.cmd[:, 1]) ** 2
        r = np.exp(-2 * e) + 0.5 * np.exp(-0.5 * e) + 0.4 * np.exp(-2 * (w[:, 2] - self.cmd[:, 2]) ** 2) + 0.3 \
            - 0.004 * ((self.last - self.prev) ** 2).mean(1) - 0.02 * (w[:, 0] ** 2 + w[:, 1] ** 2) - 0.0005 * self.info[:, 7] - 5 * down
        return r, down, {"official": r.copy(), "err": np.sqrt(e), "kept_up": (~down).astype(float)}
