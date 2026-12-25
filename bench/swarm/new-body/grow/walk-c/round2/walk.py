"""Walking, standing and shove recovery from one learned network (walk-c). numpy only.

    w = Walk(); command = w.tick(state, vel)      # every 2 ms; vel = [forward, left, turn] or None to stand
"""
from pathlib import Path
import json
import numpy as np
from policy_io import ACT, Q0, RAMP, SCALE, VBACK, VMAX, clock, obs, to_heading

_g = json.loads((Path(__file__).resolve().parent / "walk_gains.json").read_text())
KP, KD = _g["kp"], _g["kd"]

OWN = np.array([12, 13, 14, 15, 16, 17, 18, 22, 23, 24, 25])


class Walk:
    def __init__(self, weights=None, trim=.02):
        w = np.load(weights or Path(__file__).resolve().parent / "walk.npz")
        self.mean, self.inv = w["mean"], 1 / (w["std"] + 1e-2)
        self.layers = [(w[f"w{i}"], w[f"b{i}"], w[f"g{i}"], w[f"c{i}"]) for i in range(3)]
        self.head = w["w3"], w["b3"]
        self.seen, self.trim = None, trim
        self.reset()

    def reset(self):
        """Forget the gait. Happens by itself when ticks were missed or something else drove the body."""
        self.cmd, self.last, self.left, self.phase, self.due = np.zeros((1, 3)), None, np.zeros(1), np.zeros(1), 0
        self.wish, self.bias = np.zeros(3), np.zeros(3)

    def net(self, o):
        x = ((o - self.mean) * self.inv).clip(-8, 8)
        for w, b, g, c in self.layers:
            x = w @ x + b; x = x - x.mean(); x = g * x / np.sqrt((x * x).mean() + 1e-5) + c
            x = x / (1 + np.exp(-x))
        return np.tanh(self.head[0] @ x + self.head[1])

    def tick(self, state, vel=None, arms=None):
        """arms: optional 11 targets (waist 3, left shoulder 3 + elbow, right shoulder 3 + elbow) owned by a reach. Move them at 1.5 rad/s at most."""
        t, b = state["tick"], state["body"]
        if self.seen is None or not 0 <= t - self.seen <= 2: self.reset()
        self.seen = t
        if self.due > 0:
            self.due -= 1; return self.out
        self.due = 9
        q, dq = np.array([state["motors"]["q"][:29]]), np.array([state["motors"]["dq"][:29]])
        quat, v = np.array([b["pelvis_quat"]]), np.array([b["pelvis_vel"]])
        if self.last is None: self.last = ((q[:, ACT] - Q0[ACT]) / SCALE).clip(-1, 1)
        else:                                                 # ramp the wish the way training did
            g = np.zeros(3) if vel is None else np.asarray(vel, float)
            lim = np.where(g < 0, np.array([VBACK, VMAX[1], VMAX[2]]), VMAX)
            g = g / np.array([m := max(1., abs(g[0]) / lim[0], abs(g[1]) / lim[1]), m, max(1., abs(g[2]) / lim[2])])
            self.wish = self.wish + np.clip(g - self.wish, -RAMP, RAMP)
            if np.abs(self.wish).max() > .08:                 # slow integral: the network keeps a steady few cm/s of error, so shift its wish
                miss = np.r_[to_heading(quat, v)[0, :2], b["pelvis_angvel"][2]] - self.wish
                if np.abs(miss).max() < .6: self.bias = np.clip(self.bias - self.trim * miss, -.15, .15)
            else: self.bias = self.bias * .9
            self.cmd = (self.wish + self.bias * (np.abs(self.wish).max() > .08))[None]
        on, self.left, self.phase = clock(self.cmd, to_heading(quat, v), self.left, self.phase)
        o = obs(quat, np.array([b["pelvis_angvel"]]), v, np.array([b["pelvis_pos"][2]]), self.cmd, on, self.phase,
                (np.array([b["foot_fn"]]) > 5).astype(float), q, dq, self.last)
        target = np.zeros(43); target[:29] = Q0; target[ACT] += SCALE * self.net(o[0])
        if arms is not None: target[OWN] = arms
        self.last = ((target[ACT] - Q0[ACT]) / SCALE).clip(-4, 4)[None]
        self.out = {"q": target.tolist(), "dq": [0.0] * 43, "kp": KP, "kd": KD, "tau": [0.0] * 43}
        return self.out
