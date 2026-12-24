"""The thrower's body: three frozen swings, a ballistic plan, and a bet on every stage of a throw.

Reads joint angles, pelvis pose and the target. The ball's place in the hand comes from the arm's own angles.
"""
import json
import math
from pathlib import Path

import numpy as np

from aim import command
from rig import BALL

HERE = Path(__file__).parent


def flight(p, v, z=BALL["radius"], cd=.5, dt=.005):
    """Where a ball released at p with velocity v first reaches height z."""
    k = .5 * 1.2 * cd * math.pi * BALL["radius"] ** 2 / BALL["mass"]
    p, v = np.array(p, float), np.array(v, float)
    while p[2] > z or v[2] > 0:
        a = -k * np.linalg.norm(v) * v - [0, 0, 9.81]
        q = p + v * dt + .5 * a * dt * dt
        v = v + a * dt
        if q[2] <= z:
            return (p + (q - p) * (p[2] - z) / (p[2] - q[2]))[:2]
        p = q
    return p[:2]


class Body:
    """One robot at the line. `plan` before a throw, `facts` during it, `learn` after it."""

    def __init__(self, thrower, event):
        self.T, self.event = thrower, event
        self.f = np.load(HERE / f"{event}.npz")
        self.cal = json.loads((HERE / "calibration.json").read_text())[event]
        self.shift = np.zeros(2)               # what this robot has learned about its own misses, in metres
        self.seen = 0

    def plan(self, target=None):
        """The command for this throw and what it should produce."""
        self.target = target
        self.hand, self.last, self.v = None, None, None
        c = self.cal
        if self.event != "aim":
            self.want = dict(speed=c["speed"], angle=c["angle"], land=np.array(c["land"]))
            return self.f["x"], {}
        aim = np.array(target) - self.shift
        d, b = math.hypot(*aim), math.atan2(aim[1], aim[0])
        self.cmd = invert(c["map"], d, b)
        x, kw = command(self.f["z"], *self.cmd)
        u = np.array([1, d, d * d])
        self.want = dict(speed=float(u @ c["speed"]), angle=float(u @ c["angle"]), land=np.array(target))
        return x, kw

    def watch(self, t, rel):
        """Called every step: the grip point's path from forward kinematics."""
        g, d = self.T.g, self.T.d
        p = d.xpos[g.palm] + d.xmat[g.palm].reshape(3, 3) @ self.T.grip_x
        if self.last is not None and self.hand is None and t >= rel + self.cal["lag"]:
            v = (p - self.last[1]) / (t - self.last[0])
            self.hand = p, v
        if t < rel + self.cal["lag"] - .008 or self.last is None:
            self.last = t, p

    def predict(self):
        """Landing point from the hand's state at release, through the fitted map."""
        p, v = self.hand
        if self.T.g.kind == "ball":
            raw = flight(p, v if v[2] > -20 else v)
        else:
            raw = np.r_[p[0] + v[0] * .8, p[1] + v[1] * .8]
        A = np.array(self.cal["predict"])
        return A @ np.r_[1, raw, v]

    def learn(self, landed):
        """After an accuracy throw: move the next aim by a share of the miss."""
        self.seen += 1
        self.shift += (np.array(landed) - self.want["land"] ) * self.cal.get("gain", 0) / self.seen ** .5


def features(d, b):
    return np.array([1, d, d * d, b, b * d, b * b])


def invert(M, d, b):
    """Commanded distance and bearing whose average landing is (d, b)."""
    M, c = np.array(M), np.array([d, b])
    for _ in range(20):
        c = c + .8 * (np.array([d, b]) - M @ features(*c))
        c = np.clip(c, [1.5, -.6], [10, .6])
    return c
