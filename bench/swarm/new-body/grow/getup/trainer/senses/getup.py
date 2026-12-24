"""Getting up from the floor: one learned policy, 50 decisions a second, owning the whole body from a fall until a calm stand.

    g = GetUp(); command = g.tick(state)      # every 2 ms tick while it is in charge
    down(state)      True when the body needs getting up
    g.done(state)    True after 0.2 s of unbroken calm; hand over then
    g.reset()        call when another skill drove the body in between

It keeps standing if nobody takes over. Inputs: posture, speeds, one contact bit per foot, its own last action,
and, where lidar and finger cells exist, what stands around it (around.py). Trained by train.py.
"""
import json
import math
import os
from pathlib import Path

import numpy as np

try: from around import Around
except ImportError: Around = None

HERE = Path(__file__).resolve().parent


def down(s):
    b = s["body"]
    z = b["pelvis_pos"][2]
    return b["upright"] < .72 or z < .45 or (z < .55 and sum(b["foot_fn"]) < 200)


class GetUp:
    def __init__(self, weights=HERE / "getup.npz"):
        w = np.load(weights)
        self.layers = [(w[f"W{i}"], w[f"b{i}"]) for i in range(int(w["layers"]))]
        self.mean, self.std = w["mean"], w["std"]
        self.nom, self.scale, self.lo, self.hi = w["nom"], w["scale"], w["lo"], w["hi"]
        self.kp, self.kd = w["kp"].tolist() + [0.0] * 14, w["kd"].tolist() + [.1] * 14   # fingers limp
        self.rated, self.tmax = w["rated"], w["tau"]
        self.zero = [0.0] * 43
        self.around = Around() if Around and "sense" in w.files and bool(w["sense"]) else None
        self.reset()

    def reset(self):
        self.last = np.zeros(29, np.float32)
        self.next_tick = None
        self.command = None
        self.calm = self.low = self.shake = 0
        self.rng = np.random.default_rng(0)
        self.push = np.zeros(29)

    def observe(self, s):
        b, m = s["body"], s["motors"]
        w, x, y, z = b["pelvis_quat"]
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                      [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                      [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
        q, dq = np.array(m["q"][:29]), np.array(m["dq"][:29])
        o = np.concatenate([-R[2], np.array(b["pelvis_angvel"]) * .25, np.array(b["pelvis_vel"]) @ R * .5, [b["pelvis_pos"][2]],
                            [float(f > 5) for f in b["foot_fn"]], q - self.nom, dq * .05, self.last])
        if self.around: o = np.concatenate([o, self.around.vector(s)])
        return np.nan_to_num(o)

    def policy(self, o):
        h = np.clip((o - self.mean) / self.std, -8, 8).astype(np.float32)
        for i, (W, b) in enumerate(self.layers):
            h = W @ h + b
            if i < len(self.layers) - 1: h = np.where(h > 0, h, np.expm1(np.minimum(h, 0)))
        return h

    def tick(self, s):
        t = s["tick"]
        self._calm(s)
        if self.around: self.around.tick(s)
        if self.next_tick is None or t >= self.next_tick or t < self.next_tick - 10:
            self.next_tick = t + 10
            a = self.policy(self.observe(s))
            self.last = np.clip(a + self._unstick(s), -6, 6)
            q = np.clip(self.nom + self.scale * self.last, self.lo, self.hi)
            self.command = {"q": q.tolist() + [0.0] * 14, "dq": self.zero, "kp": self.kp, "kd": self.kd, "tau": self.zero}
        return self._limit(s)

    def _unstick(self, s):
        """Wedged, a fixed policy repeats itself. After 2 s low it gets half a second of random push, different each time."""
        self.low = self.low + 1 if s["body"]["pelvis_pos"][2] < .5 else 0
        if self.low and self.low % 100 == 0: self.shake, self.push = 25, self.rng.normal(0, 1.0, 29)
        self.shake = max(0, self.shake - 1)
        return self.push * (self.shake > 0)

    def _limit(self, s):
        """Fade driving torque from 83% to 94% of rated joint speed, then brake with 5% of full torque. Braking torque is never touched."""
        dq = np.array(s["motors"]["dq"][:29]); r = np.abs(dq) / self.rated
        hot = np.flatnonzero(r > .83)
        if not len(hot): return self.command
        c = dict(self.command, q=list(self.command["q"]))
        for i in hot:
            q, kp, kd = s["motors"]["q"][i], self.kp[i], self.kd[i]
            t = min(max(kp * (c["q"][i] - q) - kd * dq[i], -self.tmax[i]), self.tmax[i])
            if t * dq[i] > 0:
                t = t * (.94 - r[i]) / .11 if r[i] < .94 else -math.copysign(.05 * self.tmax[i], dq[i])
                c["q"][i] = float(q + (t + kd * dq[i]) / kp)
        return c

    def _calm(self, s):
        b = s["body"]
        v, w = b["pelvis_vel"], b["pelvis_angvel"]
        ok = b["pelvis_pos"][2] > .66 and b["upright"] > .92 and math.hypot(v[0], v[1]) < .5 and abs(w[0]) < 1 and abs(w[1]) < 1 and min(b["foot_fn"]) > 5
        self.calm = self.calm + 1 if ok else 0

    def done(self, s):
        return self.calm >= 100
