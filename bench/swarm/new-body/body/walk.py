"""The learned walking and standing policy at 50 Hz, numpy only.  w = Walk("walk.npz"); cmd = w.tick(state, [fwd, left, turn])"""
import os
import numpy as np
import gait as G

FULLQ = np.zeros(43); FULLQ[G.ACT] = G.Q0
KP = np.array([j["default_kp"] for j in G.SPEC]); KD = np.array([j["default_kd"] for j in G.SPEC])


class Walk:
    def __init__(self, path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "walk.npz")):
        z = np.load(path); self.mean, self.std = z["mean"], z["std"]
        n = sum(k.startswith("w") for k in z.files); self.L = [(z[f"w{k}"].T.copy(), z[f"b{k}"]) for k in range(n)]
        assert self.L[0][0].shape[0] == G.NO and self.L[-1][0].shape[1] == G.NA
        self.reset()

    def reset(self):
        self.clock, self.last, self.next, self.seen, self.cmd = G.Clock(1), np.zeros((1, G.NA)), None, None, None

    def net(self, x):
        x = np.clip((x - self.mean) / self.std, -8, 8)
        for w, b in self.L[:-1]: x = x @ w + b; x = np.where(x > 0, x, np.expm1(np.minimum(x, 0)))
        w, b = self.L[-1]; return x @ w + b

    def tick(self, state, vel=(0, 0, 0), arms=None):
        """arms: optional 11 targets (waist 3, left shoulder 3 + elbow, right shoulder 3 + elbow) owned by someone else, already slewed."""
        t = state["tick"]
        if self.seen is None or t < self.seen or t - self.seen > 4: self.reset(); self.next = t
        self.seen = t
        if t < self.next: return self.cmd
        self.next = t + 10
        b, m = state["body"], state["motors"]
        A = lambda x: np.asarray(x, float)[None]
        q, dq = A(m["q"])[:, G.ACT], A(m["dq"])[:, G.ACT]
        pos, w = A(b["pelvis_pos"]), A(b["pelvis_angvel"])
        _, g, v, feet = G.features(pos, A(b["pelvis_quat"]), A(b["pelvis_vel"]), A(b["l_foot"]), A(b["r_foot"]))
        s, c = self.clock.step(A(vel), v, w[:, 2], feet)
        o = G.observe(g, w, v, pos[:, 2], self.clock.cmd, s, c, self.clock.on.astype(float), (A(b["foot_fn"]) > 5).astype(float), feet, q, dq, self.last)
        ref = G.reference(s)
        y = self.net(np.concatenate([o, o[:, G.OBS_P] * G.OBS_S])); act = (y[:1] + y[1:, G.JP] * G.JS) / 2   # exactly left-right symmetric
        tgt = np.clip(ref + np.clip(act, -6, 6) * G.SCALE, G.LO, G.HI)
        if arms is not None: tgt[0, 12:] = arms
        self.last = (tgt - ref) / G.SCALE
        full = FULLQ.copy(); full[G.ACT] = tgt[0]
        self.cmd = {"q": full, "dq": np.zeros(43), "kp": KP, "kd": KD, "tau": np.zeros(43)}
        return self.cmd
