"""The bat swing: a coiled pose, a contact pose with joint speeds, and a follow-through. Searched with CMA-ES in the judge's world.

    python swing.py --minutes 10 --out swing.json          # fastest bat through a hittable point, robot still standing after
"""
import argparse
import json
import multiprocessing as mp
import os
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

from arm import ARM, along, quintic
from body import HERE, Base, servo

UP = np.array([np.cos(.55), 0, np.sin(.55)])                  # where the ball should leave to, before a search bends it


class Swing:
    """theta: turn of the stance, wind-up joints 8, contact joints 8, contact speeds 8, time of the downswing."""
    N = 26
    MID = np.r_[-.5, -.9, .3, -.7, -.6, .5, .3, .3, -.3, .5, -.2, -1.2, -.3, .3, .2, 0, 0, np.r_[9, -9, 2, 4, 0, 0, 3, -3], .30]
    SD = np.r_[.4, np.full(8, .4), np.full(8, .4), np.full(8, 5.0), .06]

    def __init__(self, z):
        t = self.MID + self.SD * np.asarray(z)
        self.turn, self.back, self.at, self.rate, self.T = t[0], t[1:9], t[9:17], t[17:25], float(np.clip(t[25], .15, .6))

    def path(self, t_c, lo, hi, at=None, rate=None, start=None, t0=0.0, back_in=.9):
        """Pieces (begin, coefficients, length): coiled, downswing to the ball at t_c, follow-through, back to the coil."""
        o, at, rate = np.zeros(8), self.at if at is None else at, self.rate if rate is None else rate
        first = start or (self.back, o, o)
        t1 = max(t0, t_c - self.T) if start is None else t0
        end = np.clip(at + .12 * rate, lo + .05, hi - .05)
        hold = [(t0, quintic(self.back, o, o, self.back, o, o, 1.0), 1.0)] if t1 > t0 else []
        return hold + [(t1, quintic(*first, at, rate, o, t_c - t1), t_c - t1), (t_c, quintic(at, rate, o, end, o, o, .30), .30),
                       (t_c + .30, quintic(end, o, o, self.back, o, o, back_in), back_in)]


def ref(path, t):
    t0, c, T = next((p for p in reversed(path) if t >= p[0] - 1e-9), path[0])
    r = along(c, np.clip(t - t0, 0, T))
    if t - t0 > T:
        r[1:] = 0
    return r


class Batter:
    """Legs from base.py, arm along a swing path, gravity and inertia fed forward."""

    def __init__(self, rig, base):
        from body import Player
        self.rig, self.base = rig, Base(base)
        rig.set_gains(*servo(rig.kp, rig.kd))
        import mujoco
        self.dyn = mujoco.MjData(rig.m)
        self.torque = lambda s, r: Player.torque(self, s, r)

    def stand(self, turn, back, seed=0, at=(0.0, 0.0)):
        """A fresh stand, turned, with the feet as base.py knows them."""
        q = self.base.b.Q0.copy(); q[ARM] = back
        self.rig.reset(seed, q=q, x=at[0], y=at[1])
        d = self.rig.d
        d.qpos[3:7] = [np.cos(turn / 2), 0, 0, np.sin(turn / 2)]
        import mujoco
        mujoco.mj_forward(self.rig.m, d)
        self.turn, self.k, self.base.last[:], self.q, self.at0 = turn, 0, 0, q, np.r_[at, 0]
        c, s = np.cos(turn), np.sin(turn)
        self.R = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])           # world to stance

    def own(self, s):
        """The state as seen from the stance, which is the frame the legs were trained in."""
        s = dict(s)
        s["pos"], s["vel"] = self.R @ (s["pos"] - self.at0) + [-.45, 0, 0], self.R @ s["vel"]
        a, (w, x, y, z) = -self.turn / 2, s["quat"]
        s["quat"] = np.array([np.cos(a) * w - np.sin(a) * z, np.cos(a) * x - np.sin(a) * y, np.cos(a) * y + np.sin(a) * x, np.cos(a) * z + np.sin(a) * w])
        return s

    def tick(self, s, path, t_c, sw):
        r = ref(path, s["t"])
        if self.k % 10 == 0:
            self.q = self.base(self.own(s), [-.45, 0], t_c - s["t"], r[0], r[1], sw.at, sw.rate)
        self.k += 1
        q, dq, tau = self.q.copy(), np.zeros(29), np.zeros(29)
        q[ARM], dq[ARM], tau[ARM] = r[0], r[1], self.torque(s, r)
        self.rig.aim(q, dq, tau)


RIG = None


def score(job):
    """Bat speed along the launch direction at the planned contact, less penalties, one of them for joints that are not where
    the plan says: batter.py can only aim a swing that goes where it is told. No ball."""
    global RIG
    z, base, t_c = job
    if RIG is None:
        from rig import Rig
        RIG = Batter(Rig("bat", "base"), base)
    b, sw = RIG, Swing(z)
    r = b.rig
    lo, hi = r.lo[ARM], r.hi[ARM]
    out = np.maximum(0, np.r_[lo + .08 - sw.back, sw.back - hi + .08, lo + .08 - sw.at, sw.at - hi + .08]).sum() + np.maximum(0, np.abs(sw.rate) / r.rated[ARM] - .85).sum()
    b.stand(sw.turn, np.clip(sw.back, lo + .05, hi - .05))
    path, best, prev = sw.path(t_c, lo, hi), None, r.d.site_xpos[r.sweet].copy()
    while r.t < t_c + 1.3:
        b.tick(r.see(), path, t_c, sw); r.tick()
        x = r.d.site_xpos[r.sweet].copy(); v, prev = (x - prev) / .002, x
        if abs(r.t - t_c) < .0011:                                  # at the planned moment, where the batter will count on it
            q, dq = r.d.qpos[r.qa][ARM], r.d.qvel[r.va][ARM]
            ax = r.d.site_xmat[r.sweet].reshape(3, 3)[:, 2].copy()
            n = UP - ax * (ax @ UP); n /= np.linalg.norm(n)                # the way the ball leaves: square to the bat
            s = v @ n - 25 * (1 - n @ UP) - 25 * max(0, .75 - x[2]) - 25 * max(0, x[2] - 1.05) - 8 * abs(ax[2]) ** 2 - 15 * max(0, -x[0])
            off = np.abs(q - sw.at).sum(), np.abs((dq - sw.rate) / r.rated[ARM]).sum()
            best = (s - 12 * max(0, off[0] - .15) - 4 * max(0, off[1] - .3), off, x, v, ax, q.copy(), dq.copy())
        if r.fallen:
            break
    pen = 8 * out + (6 + 6 * (t_c + 1.3 - r.t) if r.fallen else 0) + 3 * float(np.linalg.norm(r.d.qpos[:2])) + 15 * max(0, float(r.peak.max()) - .97)
    best = best or (-40, (9, 9), x, v, x, sw.at, sw.rate)
    return best[0] - pen, {"speed": float(np.linalg.norm(best[3])), "through": float(np.linalg.norm(best[3] - best[4] * (best[3] @ best[4]))), "at": best[2].round(3).tolist(), "astray": np.round(best[1], 2).tolist(), "v": best[3].round(2).tolist(),
                           "axis": best[4].round(2).tolist(), "fell": r.fallen, "peak": round(float(r.peak.max()), 2), "drift": r.d.qpos[:2].round(2).tolist(), "q": best[5].round(4).tolist(), "dq": best[6].round(3).tolist()}


def main():
    import cma
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=10); ap.add_argument("--out", default=str(HERE / "swing.json"))
    ap.add_argument("--base", default=str(HERE / "base.npz")); ap.add_argument("--pop", type=int, default=32); ap.add_argument("--init")
    ap.add_argument("--cores", type=int, default=4); ap.add_argument("--sigma", type=float, default=.7); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    x0 = json.loads(Path(a.init).read_text())["z"] if a.init else np.zeros(Swing.N)
    es, t0, top = cma.CMAEvolutionStrategy(x0, a.sigma, {"popsize": a.pop, "seed": a.seed, "verbose": -9}), time.time(), -1e9
    with mp.get_context("spawn").Pool(a.cores) as pool:
        g = 0
        while time.time() - t0 < 60 * a.minutes:
            Z = es.ask()
            res = pool.map(score, [(z, a.base, 1.0) for z in Z], chunksize=1)
            es.tell(Z, [-r[0] for r in res]); g += 1
            i = int(np.argmax([r[0] for r in res]))
            if res[i][0] > top:
                top = res[i][0]
                Path(a.out).write_text(json.dumps({"score": top, "z": list(map(float, Z[i])), "info": res[i][1]}, indent=1) + "\n")
            if g % 10 == 1:
                print(g, round(top, 2), round(float(np.mean([r[0] for r in res])), 2), round(es.sigma, 3), res[i][1], round((time.time() - t0) / 60, 1), flush=True)


if __name__ == "__main__":
    main()
