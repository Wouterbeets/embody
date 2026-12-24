"""The bat body: watch the pitch, foresee where it crosses the plate, bend the learned swing to meet it there."""
import json
from pathlib import Path

import numpy as np

from arm import ARM, quintic
from flight import Flight, Tracker
from pitch import PLATE
from swing import HERE, Batter, Swing, ref


def terms(y, z):
    """What the swing's own systematic error may depend on: where the ball crosses."""
    y, z = np.clip(y / .12, -1.3, 1.3), np.clip((z - PLATE[2]) / .12, -1.3, 1.3)
    return np.array([1, y, z, y * y, z * z, y * z])


def bends(d):
    """Rows of changes to the eight contact joints; out come the terms of a second-order map."""
    d = np.atleast_2d(d)
    i, j = np.triu_indices(d.shape[1])
    return np.concatenate([np.ones((len(d), 1)), d, d[:, i] * d[:, j]], 1)


class Hitter(Batter):
    """Bends swing.json to each pitch. adapt=False swings the same way at an average moment, which is the baseline.

    How a change of the planned joints moves the real bat, hips, lag and all, was learned by practice.py (bat_map.json).
    """

    def __init__(self, rig, base=str(HERE / "base_bat.npz"), swing=str(HERE / "swing.json"), habit=str(HERE / "bat_habit.json"),
                 map=str(HERE / "bat_map.json"), adapt=True, tune=None):
        super().__init__(rig, base)
        spec, m = json.loads(Path(swing).read_text()), json.loads(Path(map).read_text())
        self.sw, self.adapt = Swing(spec["z"]), adapt
        self.habit = np.array(json.loads(Path(habit).read_text())) if habit and Path(habit).exists() else np.zeros((2, 6))
        # how far the bat passes under the ball, how early it swings, how much of the barrel may be used
        self.tune = {"drop": -.011, "early": .001, "barrel": .10, "last": .10, **(tune or {})}
        self.lo, self.hi = rig.lo[ARM], rig.hi[ARM]
        self.back = np.clip(self.sw.back, self.lo + .05, self.hi - .05)
        self.map, self.speed = np.array(m["map"]), m["speed"]
        self.flight = Flight("base", table=False)
        self.tr = Tracker(self.flight, spin_sd=20.0)
        self.stand_at = PLATE[:2] - self.map[0, :2]

    def begin(self, seed=0):
        self.stand(self.sw.turn, self.back, seed, self.stand_at)
        self.tr.reset()
        o = 0 * self.back
        self.plan, self.done, self.path = None, False, [(0.0, quintic(self.back, o, o, self.back, o, o, 1.0), 1.0)]
        self.thrown = None

    def new_ball(self, target=None):
        self.thrown = self.rig.t

    def meet(self):
        """When and where the ball crosses the plate."""
        if self.tr.fit() is None:
            return None
        ts, o = self.tr.ahead(self.tr.T[0] + 1.4)
        k = np.argmax(o[:, 0] < PLATE[0])
        if not k:
            return None
        f = (o[k - 1, 0] - PLATE[0]) / (o[k - 1, 0] - o[k, 0])
        return ts[k - 1] + f * (ts[k] - ts[k - 1]), o[k - 1] * (1 - f) + o[k] * f

    def aim(self, want):
        """The smallest change to the contact joints that brings the real bat through this point, seen from where the robot stands."""
        d, i, j = np.zeros(8), *np.triu_indices(8)
        for _ in range(12):
            x = (bends(d) @ self.map)[0]
            J = self.map[1:9].copy()
            np.add.at(J, i, d[j, None] * self.map[9:]); np.add.at(J, j, d[i, None] * self.map[9:])
            e = want - x
            e[1] -= np.clip(e[1], -self.tune["barrel"], self.tune["barrel"])        # any point of the barrel will do
            d = np.clip(d + J @ np.linalg.solve(J.T @ J + 2e-4 * np.eye(3), e + J.T @ d) - d, -.35, .35)
        return np.clip(self.sw.at + d, self.lo + .03, self.hi - .03), float(np.linalg.norm(e))

    def react(self, s):
        """Every 10 ms: when and where will the ball be, what joints put the bat there."""
        m = self.meet() if self.adapt else (self.thrown + .80, np.r_[PLATE, -11, 0, 0, 0, 0, 0])
        if m is None:
            return
        ahead, high = self.habit @ terms(*m[1][1:3])
        t_c = m[0] - self.tune["early"] + ahead / self.speed                       # a bat that gets ahead of the ball starts later
        left = t_c - s["t"]
        if left < self.tune["last"]:
            return
        at, e = self.aim(m[1][:3] - np.r_[self.stand_at, self.tune["drop"] + high])
        self.plan = {"t": m[0], "swing": t_c, "ball": m[1], "q": at, "dq": self.sw.rate, "miss_mm": e * 1e3}
        moving = left < self.sw.T
        self.path = self.sw.path(t_c, self.lo, self.hi, at, start=tuple(ref(self.path, s["t"])) if moving else None, t0=s["t"])

    def tick(self, s):
        if self.thrown is not None and not self.done:
            fresh = self.tr.add(s["ball"])
            if (fresh and len(self.tr.T) >= 10 and self.k % 5 == 0) or (not self.adapt and self.plan is None):
                self.react(s)
            if self.plan and s["t"] > self.plan["t"]:
                self.done = True
        t_c = self.plan["swing"] if self.plan else s["t"] + 1.0
        sw = type("P", (), {"at": self.plan["q"], "rate": self.plan["dq"]}) if self.plan else self.sw
        super().tick(s, self.path, t_c, sw)
