"""Walk onto a place and stop there: velocities for the walk part, and when planted feet may take over."""
import math

import numpy as np

import robot_core as core


class Goto:
    """Velocity toward a place, then two quiet feet on it. The walk steps on the spot for long and drifts when told to stop, so it is steered
    to the end, and planted feet take over in the first double support near the goal where the body's momentum stays between the feet."""
    NEAR, YAW = 0.02, 0.04

    def __init__(self, x, y, yaw):
        self.goal, self.trace, self.near, self.done, self.n, self.sum, self.err = (x, y, yaw), [], 0, False, 0, np.zeros(3), None
        self.best, self.best_n, self.waits = 1e9, 0, {}

    def stuck(self):
        """No nearer for 4 s, or 18 s in all: something stands in the way."""
        return self.err is not None and (self.n - self.best_n > 2000 and math.hypot(*self.err[:2]) > 0.08 or self.n >= 9000)

    def tick(self, s):
        b = s["body"]
        w, x, y, z = b["pelvis_quat"]
        here, a = np.array(b["pelvis_pos"][:2]), math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
        self.trace = (self.trace + [(*here, a)])[-330:]
        self.n += 1
        T, goal = np.array(self.trace), np.array(self.goal[:2])
        yaw = a + np.mean([core.wrap(v - a) for v in T[::10, 2]])
        d, e = goal - T[:, :2].mean(0) - 0.5 * (T[-1, :2] - T[0, :2]), core.wrap(self.goal[2] - yaw)
        fwd, left = d @ (math.cos(yaw), math.sin(yaw)), d @ (-math.sin(yaw), math.cos(yaw))
        self.err, far = (fwd, left, e), math.hypot(fwd, left)
        slack = max(1.0, min(self.n / 1000, 4.0))                    # what cannot be reached is let go: a cabinet at the toes, a walk that hovers
        close, turned = self.NEAR * slack, self.YAW * slack
        self.near = self.near + 1 if far < close and abs(e) < turned else 0
        fl, fr, v = np.array(b["l_foot"]), np.array(b["r_foot"]), np.array(b["pelvis_vel"][:2])
        u, l = np.array((math.cos(a), math.sin(a))), np.array((-math.sin(a), math.cos(a)))
        c, step = here + 0.27 * v - 0.5 * (fl + fr)[:2], fl - fr
        ok = {"near": self.near > 50, "load": min(b["foot_fn"]) > 60, "slow": np.hypot(*v) < 0.30, "over": -0.05 < c @ u < 0.08 and abs(c @ l) < 0.08,
              "flat": abs(step[2]) < 0.01, "even": abs(step[:2] @ u) < 0.08,
              "here": math.hypot(*(goal - here)) < 1.8 * close and abs(core.wrap(self.goal[2] - a)) < 1.8 * turned}
        self.done = self.done or all(ok.values())
        if self.near > 50:                                           # what keeps it stepping on the spot, for the log
            self.waits["n"] = self.waits.get("n", 0) + 1
            for name, yes in ok.items():
                alone = not yes and sum(ok.values()) == len(ok) - 1
                self.waits[name], self.waits[name + "!"] = self.waits.get(name, 0) + (not yes), self.waits.get(name + "!", 0) + alone
        k = min(1.0, 0.45 / max(1e-6, 1.8 * far))
        if k == 1:
            self.sum = np.clip(self.sum + 0.001 * np.array((fwd, left, e)), -0.1, 0.1)
        if far < self.best - 0.02:
            self.best, self.best_n = far, self.n
        # Steered on, it can step on the spot for ever with hardly a moment on both feet. Told nothing, the walk's clock stops at a double support;
        # it drifts a little until then, so the two take turns.
        if self.near > 50 and self.waits["n"] % 800 > 200:
            return 0.0, 0.0, 0.0
        return 1.8 * k * fwd + self.sum[0], float(np.clip(1.8 * k * left + self.sum[1], -0.3, 0.3)), float(np.clip(1.8 * e + self.sum[2], -0.9, 0.9))
