"""The kitchen body's running policy as legs: stand, step sideways and catch balance while something else owns the arms."""
import json

import numpy as np

from rig import LEGS

MIRROR = np.r_[6:12, 0:6, 12, 13, 14, 22:29, 15:22]
FLIP = np.array([-1. if i in (1, 2, 5, 7, 8, 11, 12, 13, 16, 17, 19, 21, 23, 24, 26, 28) else 1. for i in range(29)])
FLIP_HEAD = np.array((-1, 1, -1, 1, -1, 1, 1, -1, -1, 1, -1, 1, 1, -1, -1, 1.))


class Legs:
    HZ = 50

    def __init__(self):
        p = self.p = json.loads((LEGS / "run_policy.json").read_text())
        w, self.net, at = np.fromfile(LEGS / "run_policy.bin", np.float32).astype(float), [], 0
        for n, k in zip(p["dims"], p["dims"][1:]):
            self.net.append((w[at:at + n * k].reshape(n, k), w[at + n * k:at + n * k + k])); at += (n + 1) * k
        self.q0, self.scale, self.gain = (np.array(p[k]) for k in ("q0", "scale", "gain"))
        self.reset()

    def reset(self):
        self.k, self.phase, self.rate, self.act, self.cmd = 0, 0.0, 1.0, np.zeros(29), np.zeros(3)

    def __call__(self, s, cmd=(0, 0, 0), lent=()):
        """lent: joints someone else drives. The policy is shown its own rest pose there: told the truth, it wanders off."""
        w, x, y, z = s["quat"]
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                      [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
        n = max(1e-6, np.hypot(R[0, 0], R[1, 0])); c, sn = R[0, 0] / n, R[1, 0] / n
        v, g, cmd = s["vel"], s["gyro"], np.asarray(cmd, float)
        vx, vy = v[0] * c + v[1] * sn, -v[0] * sn + v[1] * c
        speed = np.hypot(vx, vy)
        still = lambda u: np.abs(u).sum() < .05 and speed < .4
        if self.k and not still(self.cmd):
            pace = max(np.hypot(*self.cmd[:2]) + .3 * abs(self.cmd[2]), speed)
            self.phase = (self.phase + .02 * (1.1 + .28 * pace) * self.rate) % 1
        self.k += 1; self.cmd = cmd
        rest, th = still(cmd), 2 * np.pi * self.phase
        head = np.array([.25 * g[0], .25 * g[1], .25 * g[2], -R[2, 0], -R[2, 1], -R[2, 2], .3 * cmd[0], cmd[1], .5 * cmd[2], .3 * vx, vy, v[2], 5 * (s["pos"][2] - .75),
                         0 if rest else np.sin(th), 0 if rest else np.cos(th), 1. if rest else 0.])
        parts, flip = [s["q"] - self.q0, .05 * s["dq"], .5 * self.act], self.phase >= .5
        parts[0][list(lent)] = parts[1][list(lent)] = 0
        if flip:
            head, parts = head * FLIP_HEAD, [FLIP * p[MIRROR] for p in parts]
        a = np.zeros(self.p["dims"][0])            # the last 25 inputs are unused
        a[:len(self.gain)] = self.gain * np.r_[head, parts[0], parts[1], parts[2]]
        for i, (W, b) in enumerate(self.net):
            a = a @ W + b
            if i < len(self.net) - 1:
                a = np.where(a < 0, np.expm1(np.minimum(a, 0)), a)
        self.act = FLIP * a[:29][MIRROR] if flip else a[:29]
        self.rate = 1 + self.p["cad"] * np.clip(.5 * a[29], -1, 1)
        return self.q0 + self.scale * self.act
