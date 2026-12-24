"""h1-walk: at least 1 m/s for 20 s. Faster than 1 m/s earns nothing more, so quiet joints decide the rest."""
import numpy as np

from h1 import Event


class Body(Event):
    MODEL, CADENCE = "h1_pos_walk", 1.1

    def official(self):
        return self.small_control() * self.stand() * self.move(1.0)


class Train(Body):
    def setup(self):
        self.carry_hands((self.seed - 1) % 4 / 3)          # one share per training process

    def reward(self):
        yaw, y, off = self.heading(), self.qpos[:, 1], self.official()
        over = np.clip(self.com_v[:, 0] - 1.4, 0, 2)
        r = 2 * off + 0.2 * self.gait(0.55) * (self.t > 25) + 0.2 - 0.1 * self.smooth() - 0.3 * yaw ** 2 \
            - 0.1 * np.minimum(np.abs(y), 2) - 0.02 * (self.qvel[:, 3:5] ** 2).sum(1) - 0.5 * over
        dead = (self.headz < 1.1) | (self.upright < 0.4)
        return r, dead, {"official": off, "speed": self.com_v[:, 0].copy()}
