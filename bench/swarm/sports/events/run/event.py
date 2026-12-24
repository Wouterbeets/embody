"""h1-run: 20 s at 5 m/s. Official reward plus gait shaping while training."""
import numpy as np

from h1 import Event


class Body(Event):
    MODEL, SPEED = "h1_pos_run", 5.0

    def official(self):
        return self.small_control() * self.stand() * self.move(self.SPEED)


class Train(Body):
    SELF = True              # without it the arms learn to swing through the legs
    def setup(self):
        self.carry_hands((self.seed - 1) % 4 / 3)          # one share per training process

    def reward(self):
        yaw, y = self.heading(), self.qpos[:, 1]
        off = self.official()
        r = 2 * off + 0.3 * self.gait() * (self.t > 25) + 0.2 \
            - 0.05 * self.smooth() - 0.3 * yaw ** 2 - 0.1 * np.minimum(np.abs(y), 2) - 0.02 * (self.qvel[:, 3:5] ** 2).sum(1)
        r = r - 5 * np.clip(0.24 - self.hand_clearance(), 0, 0.2)
        dead = (self.headz < 1.1) | (self.upright < 0.4)
        return r, dead, {"official": off, "speed": self.com_v[:, 0].copy(), "dist": self.qpos[:, 0].copy()}
