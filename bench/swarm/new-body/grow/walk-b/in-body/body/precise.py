"""Walking, turning, standing and shove recovery. Numpy only.

    w = Walk()                        # reads walk.npz beside this file
    cmd = w.tick(state, [vx, vy, wz])   # every 2 ms; None or zeros means stand
    cmd = w.tick(state, stance=[x, y, yaw])   # walk to a stance: midpoint between the soles and heading, world frame; w.placed when there

A model-based stepper (stepper.py) plans foot placement and joint targets at 50 Hz; a small network corrects joints,
footholds and step timing. Targets are held between decisions. A gap of more than 2 ticks resets the memory.
"""
import os
import numpy as np
from stepper import Stepper, KP, KD, NJ, NA

HERE = os.path.dirname(os.path.abspath(__file__))
LIMIT = np.array([[-.6, -.5, -1.3], [1.2, .5, 1.3]])        # trained range
EVERY = 10
FINGERS = np.r_[0, 1.0, 1.5, 0, 0, 0, 0, 0, -1.0, -1.5, 0, 0, 0, 0]      # thumbs folded: held out, they catch on the hips


class Precise:
    def __init__(self, path=None, correct=True):
        z = np.load(path or os.path.join(HERE, "precise.npz"), allow_pickle=False)
        self.L = [(z[f"w{i}"], z[f"b{i}"]) for i in range(int(z["layers"]))]
        self.m, self.s = z["mean"], 1 / np.sqrt(z["var"] + 1e-4)
        self.par = {k: float(v) for k, v in zip(z["par_names"], z["par_values"])}
        self.correct = correct
        self.kp = np.r_[KP, np.full(14, 1.5)].round(3).tolist(); self.kd = np.r_[KD, np.full(14, .1)].round(3).tolist(); self.zero = [0.0] * 43
        self.reset()

    def reset(self):
        self.s_ = Stepper(1, **self.par); self.at = None; self.k = 0; self.out = None; self.stance = None

    def net(self, o):
        x = np.clip((o - self.m) * self.s, -8, 8).astype(np.float32)
        for i, (w, b) in enumerate(self.L):
            x = w @ x + b
            if i < len(self.L) - 1: x = np.where(x > 0, x, np.expm1(np.minimum(x, 0)))        # ELU
        return x

    def limit(self, v):
        """Scale forward and sideways together so that the direction survives."""
        v = np.zeros(3) if v is None else np.nan_to_num(np.asarray(v, float))
        f = 1.0
        for i in (0, 1):
            if v[i] > LIMIT[1, i]: f = min(f, LIMIT[1, i] / v[i])
            if v[i] < LIMIT[0, i]: f = min(f, LIMIT[0, i] / v[i])
        return np.array([v[0] * f, v[1] * f, np.clip(v[2], LIMIT[0, 2], LIMIT[1, 2])])

    def tick(self, state, vel=None, stance=None, arms=None):
        """arms: optional 14 arm targets (left 7, right 7) owned by someone else, already slewed."""
        t = state["tick"]
        if self.at is None or not 0 < t - self.at <= 2: self.reset()
        self.at = t
        if self.k % EVERY == 0:
            stance = None if stance is None else tuple(map(float, stance))
            if stance != self.stance: self.stance = stance; self.s_.set_goal(np.array([0]), None if stance is None else np.array([stance]))
            b, m = state["body"], state["motors"]; A = lambda v: np.array(v, float)[None]
            o = self.s_.pre(A(b["pelvis_pos"]), A(b["pelvis_quat"]), A(b["pelvis_vel"]), A(b["pelvis_angvel"]), A(m["q"][:NJ]), A(m["dq"][:NJ]),
                            np.array([[f > 5 for f in b["foot_fn"]]]), self.limit(vel)[None])
            a = self.net(o[0]) if self.correct else np.zeros(NA)
            q = self.s_.post(a[None])[0]
            if arms is not None:
                q = self.s_.override(q[None], np.asarray(arms, float)[None], np.array([True]))[0]
            self.out = {"q": np.r_[q, FINGERS].round(5).tolist(), "dq": self.zero, "kp": self.kp, "kd": self.kd, "tau": self.zero}
        self.k += 1
        return self.out

    @property
    def miss(self):
        """Largest error of a foot from its print on the wanted stance: metres, radians."""
        e = self.s_.fe[0]; return float(np.hypot(e[:, 0], e[:, 1]).max()), float(np.abs(e[:, 2]).max())

    @property
    def placed(self):
        """True while standing on the wanted stance, both feet within tolerance."""
        return bool(self.s_.placed[0] and self.s_.stand[0])   # may slip up to 3 cm under load before it steps again; self.miss tells
