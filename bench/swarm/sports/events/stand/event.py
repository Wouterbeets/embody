"""h1-stand: keep still and upright for 20 s. No stride, so no mirrored half and no clock."""
import numpy as np

from h1 import Event, tolerance


class Body(Event):
    MODEL, SYMMETRIC, CADENCE = "h1_pos_stand", False, 0.0

    def official(self):
        still = tolerance(self.com_v[:, :2], 0, 0, 2).mean(1)
        return self.small_control() * self.stand() * still


class Train(Body):
    def setup(self):
        self.carry_hands((self.seed - 1) % 4 / 3)          # one share per training process

    def reward(self):
        off = self.official()
        r = 2 * off - 0.2 * self.smooth() - 0.002 * (self.qvel[:, self.va] ** 2).mean(1) - 0.05 * (self.qvel[:, 3:5] ** 2).sum(1)
        dead = (self.headz < 1.1) | (self.upright < 0.4)
        return r, dead, {"official": off}
