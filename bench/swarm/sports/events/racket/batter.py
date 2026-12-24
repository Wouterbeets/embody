"""The bat body: watch the pitch, foresee where it crosses the bat's path, bend the learned swing to meet it there."""
import json

import numpy as np

from arm import ARM, Arm, quintic
from flight import Flight, Tracker
from pitch import PLATE
from swing import HERE, Swing, Batter, ref


class Hitter(Batter):
    """Bends swing.json to each pitch. adapt=False swings the same way at an average moment, which is the baseline."""

    def __init__(self, rig, base=str(HERE / "base_bat.npz"), swing=str(HERE / "swing.json"), adapt=True, tune=None, **over):
        super().__init__(rig, base)
        spec = json.loads(open(swing).read())
        self.sw, self.adapt = Swing(spec["z"]), adapt
        # where bat and ball should meet, seen from the stance's pelvis; how far the bat passes under the ball; clock and speed trims
        t = self.tune = {"drop": .012, "early": 0.0, "scale": 1.0, "loft": 0.0, **spec.get("tune", {}), **(tune or {})}
        self.lo, self.hi = rig.lo[ARM], rig.hi[ARM]
        self.back = np.clip(self.sw.back, self.lo + .05, self.hi - .05)
        self.arm, self.flight = Arm(rig, col=2), Flight("base", table=False)
        self.tr = Tracker(self.flight, spin_sd=20.0)
        q = self.base.b.Q0.copy(); q[ARM] = self.sw.at
        self.arm.body(np.array([0, 0, .755]), [np.cos(self.sw.turn / 2), 0, 0, np.sin(self.sw.turn / 2)], q)
        x, ax, Jp, _ = self.arm.fk(self.sw.at, True)
        self.nominal, self.axis, self.v_bat = x.copy(), ax.copy(), Jp @ self.sw.rate * t["scale"]
        self.stand_at = np.array([0 - x[0], PLATE[1] - x[1]]) + spec.get("shift", [0, 0])

    def begin(self, seed=0):
        self.stand(self.sw.turn, self.back, seed, self.stand_at)
        self.tr.reset()
        self.plan, self.done, self.path = None, False, [(0.0, quintic(self.back, 0 * self.back, 0 * self.back, self.back, 0 * self.back, 0 * self.back, 1.0), 1.0)]
        self.thrown = None

    def new_ball(self, target=None):
        self.thrown = self.rig.t

    def meet(self):
        """When and where the ball crosses the plane in which the bat is fastest."""
        if self.tr.fit() is None:
            return None
        ts, o = self.tr.ahead(self.tr.T[0] + 1.4)
        k = np.argmax(o[:, 0] < self.x_hit)
        if not k:
            return None
        f = (o[k - 1, 0] - self.x_hit) / (o[k - 1, 0] - o[k, 0])
        return ts[k - 1] + f * (ts[k] - ts[k - 1]), o[k - 1] * (1 - f) + o[k] * f

    def react(self, s):
        """Every 10 ms: where will the ball be, where will the hip be, what joints put the bat there."""
        self.x_hit = 0.0
        m = self.meet() if self.adapt else (self.thrown + .80, np.r_[PLATE, -11, 0, 0, 0, 0, 0])
        if m is None:
            return
        t_c, b = m[0] - self.tune["early"], m[1]
        left = t_c - s["t"]
        if left < .015:
            return
        h = min(left, .1)
        yaw = np.array([np.cos(self.turn / 2), 0, 0, np.sin(self.turn / 2)])
        pos, quat = (s["pos"] + s["vel"] * h, s["quat"]) if left < .12 else (np.r_[self.stand_at, .755], yaw)
        want = b[:3] - [0, 0, self.tune["drop"]] - b[3:6] * 0
        self.arm.body(pos, quat, self.q if left > .12 else s["q"])
        at, e, a = self.arm.ik(want, self.axis, self.sw.at if self.plan is None else self.plan["q"], self.sw.at, 15, waist=True)
        _, _, Jp, _ = self.arm.fk(at, True)
        rate = self.sw.rate * self.tune["scale"]
        rate = rate + np.linalg.pinv(Jp, rcond=.1) @ (self.v_bat + [0, 0, self.tune["loft"]] - Jp @ rate)
        self.plan = {"t": m[0], "ball": b, "q": at, "dq": rate, "miss_mm": e * 1e3, "tilt": a}
        now = ref(self.path, s["t"])
        moving = left < self.sw.T
        self.path = self.sw.path(t_c, self.lo, self.hi, at, rate, start=tuple(now) if moving else None, t0=s["t"])

    def tick(self, s):
        if self.thrown is not None and not self.done:
            fresh = self.tr.add(s["ball"])
            if (fresh and len(self.tr.T) >= 10 and self.k % 5 == 0) or (not self.adapt and self.plan is None):
                self.react(s)
            if self.plan and s["t"] > self.plan["t"]:
                self.done = True
        t_c = self.plan["t"] - self.tune["early"] if self.plan else s["t"] + 1.0
        sw = type("P", (), {"at": self.plan["q"], "rate": self.plan["dq"]}) if self.plan else self.sw
        super().tick(s, self.path, t_c, sw)
