"""The thrower's body: three frozen swings, a ballistic plan, and a bet on every stage of a throw.

Reads joint angles, pelvis pose and the target. The ball's place in the hand comes from the arm's own angles.
"""
import json
import math
from pathlib import Path

import numpy as np

from aim import command, invert
from swing import flight

HERE = Path(__file__).parent


class Body:
    """One robot at the line. `plan` before a throw, `facts` during it, `learn` after it."""

    def __init__(self, thrower, event, swing):
        self.T, self.event = thrower, event
        self.f = swing
        self.cal = json.loads((HERE / "calibration.json").read_text())[event]
        self.misses = []                       # what this robot has learned: (metres long, radians left) of every throw so far

    def plan(self, target=None):
        """The command for this throw and what it should produce."""
        self.target = target
        self.hand = None
        c = self.cal
        if self.event != "aim":
            self.want = dict(speed=c["speed"], angle=c["angle"], land=np.array(c["land"]))
            return self.f["x"], {}
        d, b = math.hypot(*target), math.atan2(target[1], target[0])
        if self.misses:                        # shrink towards zero: one throw says a lot about length, little about direction
            m, n = np.sum(self.misses, 0), len(self.misses)
            d, b = d - m[0] / (n + c["doubt"][0]), b - m[1] / (n + c["doubt"][1])
        self.aimed = d, b
        self.cmd = invert(c["map"], d, b)
        x, kw = command(self.f["z"], *self.cmd)
        u = np.array([1, d, d * d])
        self.want = dict(speed=float(u @ c["speed"]), angle=float(u @ c["angle"]), land=np.array(target))
        return x, kw

    def watch(self, t, rel):
        """The grip point and its velocity over 8 ms at the moment the object usually leaves, from the joint angles."""
        if self.hand is None and t >= rel + self.cal["lag"]:
            path, i = self.T.g.c.path, int(round((rel + self.cal["lag"]) * 1000)) - 700
            p, q = np.array(path[i - 1]), np.array(path[i - 9])
            self.hand = p, (p - q) / .008

    def predict(self):
        """Landing point from the hand's state at release, through the fitted map."""
        p, v = self.hand
        if self.T.g.kind == "ball":
            raw = flight(p, v)
        else:
            raw = np.r_[p[0] + v[0] * .8, p[1] + v[1] * .8]
        A = np.array(self.cal["predict"])
        return A @ np.r_[1, raw, v]

    def learn(self, landed):
        """After an accuracy throw: how far off was it from where this command lands on average?"""
        self.misses.append((math.hypot(*landed) - self.aimed[0], math.atan2(landed[1], landed[0]) - self.aimed[1]))
