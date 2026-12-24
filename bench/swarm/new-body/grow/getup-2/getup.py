"""Getting up from the floor: one learned network, 50 decisions a second, holding joint targets in between.

    g = GetUp(); command = g.tick(state); g.done(state)

Weights with 111 inputs also use state["around"]: closeness of the nearest obstacle (0 clear at 1.5 m, 1 touching) in 12 level
directions around the pelvis, counted left from where the robot will face once up. Without it they work blind.

The same network also stands, so it may keep the body after it is up. Weights and their history: getup.npz, getup.json.
"""
import math
from pathlib import Path

import numpy as np

EVERY = 10            # wire ticks per decision
RAYS = 12             # directions in the optional obstacle ring
WEDGED = 1250         # ticks low before trying the mirror image
ROLL_YAW = (1, 2, 5)  # leg joints that change sign when left and right swap


def _mirror():
    """Index and sign that swap the body's left and right, for the 29 body joints."""
    idx = [*range(6, 12), *range(6), 12, 13, 14, *range(22, 29), *range(15, 22)]
    sign = np.ones(29)
    for leg in (0, 6): sign[[leg + j for j in ROLL_YAW]] = -1
    sign[[12, 13]] = -1
    for arm in (15, 22): sign[[arm + j for j in (1, 2, 4, 6)]] = -1
    return np.array(idx), sign


SWAP, SIGN = _mirror()


def _to_body(quat, v):
    w, u = quat[0], -quat[1:]
    t = 2 * np.array([u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]])
    return v + w * t + np.array([u[1] * t[2] - u[2] * t[1], u[2] * t[0] - u[0] * t[2], u[0] * t[1] - u[1] * t[0]])


def is_down(body):
    """The one fall predicate. A deep crouch on loaded feet is not a fall."""
    z = body["pelvis_pos"][2]
    return body["upright"] < .72 or z < .45 or (z < .55 and sum(body["foot_fn"]) < 200)


class GetUp:
    def __init__(self, weights=Path(__file__).with_name("getup.npz")):
        z = np.load(weights)
        self.layers = [(z[f"w{i}"], z[f"b{i}"]) for i in range(sum(k.startswith("w") for k in z.files))]
        self.mean, self.inv = z["mean"], z["inv_std"]
        self.nominal, self.scale, self.lo, self.hi = z["nominal"], z["scale"], z["lo"], z["hi"]
        if len(self.mean) != self.layers[0][0].shape[1] or self.layers[-1][0].shape[0] != 29: raise ValueError("getup weights have the wrong size")
        self.kp, self.kd = z["kp"].tolist(), z["kd"].tolist()
        self.reset()

    def reset(self):
        self.last, self.next, self.seen, self.command = np.zeros(29), None, None, None
        self.low, self.calm, self.mirrored = 0, 0, False

    def _decide(self, s):
        b, m = s["body"], s["motors"]
        quat, vel, omega = np.array(b["pelvis_quat"]), np.array(b["pelvis_vel"]), np.array(b["pelvis_angvel"])
        g, v = _to_body(quat, np.array([0., 0., -1.])), _to_body(quat, vel)
        q, dq, touch = np.array(m["q"][:29]), np.array(m["dq"][:29]), [float(f > 5) for f in b["foot_fn"]]
        if self.mirrored:
            g, v, omega = g * [1, -1, 1], v * [1, -1, 1], omega * [-1, 1, -1]
            q, dq, touch = q[SWAP] * SIGN, dq[SWAP] * SIGN, touch[::-1]
        around = np.array(s.get("around") or [0.0] * RAYS)
        if self.mirrored: around = around[-np.arange(RAYS) % RAYS]
        x = np.concatenate([g, omega * .25, v * .5, [b["pelvis_pos"][2]], touch, q - self.nominal, dq * .05, self.last, around[:len(self.mean) - 99]])
        x = np.clip((x - self.mean) * self.inv, -8, 8)
        for i, (w, c) in enumerate(self.layers):
            x = w @ x + c
            if i < len(self.layers) - 1: x = np.where(x > 0, x, np.expm1(np.minimum(x, 0)))
        self.last = np.clip(x, -8, 8)
        target = np.clip(self.nominal + self.scale * self.last, self.lo, self.hi)
        if self.mirrored: target = target[SWAP] * SIGN
        self.command = {"q": target.tolist() + [0.0] * 14, "dq": [0.0] * 43, "kp": self.kp, "kd": self.kd, "tau": [0.0] * 43}

    def tick(self, state):
        t, b = state["tick"], state["body"]
        if self.seen is not None and not 0 < t - self.seen <= 50: self.reset()   # a gap in telemetry: forget
        gone = 1 if self.seen is None else t - self.seen
        self.seen = t
        self.low = self.low + gone if b["pelvis_pos"][2] < .45 else 0
        if self.low > WEDGED:   # the same motion would only fail the same way: push the other way
            self.mirrored, self.low, self.last, self.next = not self.mirrored, 0, np.zeros(29), None
        calm = (b["pelvis_pos"][2] > .66 and b["upright"] > .92 and math.hypot(*b["pelvis_vel"][:2]) < .5
                and max(map(abs, b["pelvis_angvel"][:2])) < 1 and min(b["foot_fn"]) > 0)
        self.calm = self.calm + gone if calm else 0
        if self.next is None or t >= self.next:
            self._decide(state)
            self.next = t + EVERY
        return self.command

    def done(self, state):
        """True after 0.2 s of unbroken calm standing."""
        return self.calm >= 100 and not is_down(state["body"])
