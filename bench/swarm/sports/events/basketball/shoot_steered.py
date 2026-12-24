"""Practise the throw with the steering switched on, so that the policy learns throws the steering can finish."""
import numpy as np

from shoot_here import Train as Here
from steer import AT, NT, Steer


class Train(Here):
    STEER = "/tmp/r/steer.npz"

    def setup(self):
        super().setup()
        self.steer, self.add = Steer(self.STEER), np.zeros((self.k, NT + 1))

    def step(self, act):
        o = self.obs()
        for t in set(self.t.tolist()) & set(AT):
            i = np.flatnonzero(self.t == t)
            self.add[i, :NT] = self.steer.solve(AT.index(t), o[i], iters=4)[0]
        super().step(act + self.add)
