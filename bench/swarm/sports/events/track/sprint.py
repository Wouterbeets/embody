"""100 m: the running policy, fine-tuned until it runs under Unitree's measured torque-speed curves."""
import numpy as np

from g1 import Lane

# what the policy was first trained with: rated torque up to 0.77 of rated speed, gone at 0.88 (torque, rated speed)
SOFT = [(88, 32), (88, 20), (88, 32), (139, 20), (50, 30), (50, 30)] * 2 + [(88, 32), (50, 30), (50, 30)] + ([(25, 37)] * 5 + [(5, 22)] * 2) * 2


class Body(Lane):
    HORIZON = 1000

    def reset_state(self, i):
        self.d[i].qpos[1] = self.rng.uniform(-0.1, 0.1)
        a = self.rng.uniform(-0.05, 0.05) / 2
        self.d[i].qpos[3:7] = np.cos(a), 0, 0, np.sin(a)


class Train(Body):
    HARDEN = 0.4            # share of the run over which the motors go from SOFT to measured
    SMOOTH, TOUCH, PAY, POWER, FALL = 0.004, True, 0.5, 0.0005, 10
    progress = 0.0

    def setup(self):
        t, v = np.array(SOFT, float).T
        s = self.servo
        self.soft, self.hard = np.stack([t, t, 0.77 * v, 0.88 * v]), np.stack([s.y1[:29], s.y2[:29], s.x1[:29], s.x2[:29]])

    def step(self, act):
        c = min(1.0, self.progress / self.HARDEN) if self.HARDEN else 1.0
        s = self.servo
        s.y1[:29], s.y2[:29], s.x1[:29], s.x2[:29] = self.soft * (1 - c) + self.hard * c
        super().step(act)

    def reward(self):
        v, w = self.qvel[:, :3], self.qvel[:, 3:6]
        down = self.fallen() | (np.abs(self.qpos[:, 1]) > 0.6) | (self.info[:, 4] > 0) & self.TOUCH
        r = self.PAY * v[:, 0] + 0.3 - self.SMOOTH * ((self.last - self.prev) ** 2).mean(1) - 1.5 * np.abs(self.qpos[:, 1]) \
            - 0.02 * (w[:, 0] ** 2 + w[:, 2] ** 2) - self.POWER * self.info[:, 7] - self.FALL * down
        return r, down, {"official": 0.02 * v[:, 0], "dist": self.qpos[:, 0].copy(), "speed": v[:, 0].copy()}
