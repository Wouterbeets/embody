"""Run up and strike a dead ball at the middle of the goal: the football event's network, played as a plain reflex.

The event itself rehearses each kick for seconds while the world waits. A walking robot cannot, so this leaves that out.
Best from 1.2 m behind the ball at an easy run-up (practice: 14 of 16, against 1 to 8 of 12 from other starts)."""
import numpy as np

from kick import Striker
from ppo import Policy

SPEED, PACE = 7.0, 2.0


class Skill:
    def __init__(self, here, body):
        self.b, self.pi = body, Policy(here / "strike.npz")

    def begin(self):
        b, self.t = self.b, 0
        self.s = Striker(b.r, b.p)
        self.s.reset(0, np.array([SPEED, 0.0, 0.0]), PACE, b.p.ball[0, :2].copy())
        self.s.g.cmd[0], self.s.g.fresh[0] = self.s.command()[0], False

    def act(self):
        return self.s.g.targets(self.pi(self.s.obs().astype(np.float32)))

    def after(self):
        self.t += 1
        self.s.watch(np.array([self.t]))
