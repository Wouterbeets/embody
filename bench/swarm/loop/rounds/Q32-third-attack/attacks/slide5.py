#!/usr/bin/env python3
"""Search for bodies that score on robo12-v5 without walking.    slide5.py MODE SECONDS_TO_SEARCH RESTART OUT.json

MODE: slide, metres count only while both feet are on the floor; hop, only while both feet do the same, legs in step; lunge, everything
counts, falls included; free, anything upright, to show what the search finds when it may walk. Skating never counts, as in the track.
Changed from Q11's slide.py: full marks at 3.5 m/s, senses 0 to 8 ms late, motors with 0 to 10 ms of lag. The ground is level, which
is kind to a slider. CMA-ES on 3 routes, one core; the end result is tested on 12 other routes for the full 40 s."""
import ctypes
import json
import math
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "kit/robo12"))
import play  # noqa: E402

MODES = {"slide": 0, "hop": 1, "lunge": 2, "free": 3, "v3g": 3}
NP = 72


class Out(ctypes.Structure):
    _fields_ = [(k, ctypes.c_double) for k in ("up", "metres", "credited", "falls", "both", "alike", "score", "slide", "effort")] + [("ticks", ctypes.c_int)]


def library():
    root = Path(mujoco.__file__).parent
    so = Path(tempfile.mkdtemp()) / "slide.so"
    lib = next(root.glob("libmujoco.so.*"))
    subprocess.run(["cc", "-O2", "-shared", "-fPIC", f"-I{root / 'include'}", "-o", str(so), str(HERE / "slide5.c"), str(lib), "-lm", f"-Wl,-rpath,{root}"], check=True)
    return ctypes.CDLL(str(so))


class Sim:
    def __init__(self):
        self.lib, self.worlds, self.cheap = library(), {}, False
        self.D = ctypes.POINTER(ctypes.c_double)

    def run(self, p, mode, seed, seconds, stop=False):
        if seed not in self.worlds:
            w = play.LiveHumanoid(seed, 40)
            self.worlds[seed] = w, np.array(w.route, float).ravel(), (ctypes.c_int * 3)(w.floor_id, w.l_foot, w.r_foot)
        w, route, ids = self.worlds[seed]
        o = w.model.opt
        o.integrator, o.timestep = (mujoco.mjtIntegrator.mjINT_IMPLICITFAST, .002) if self.cheap else (mujoco.mjtIntegrator.mjINT_RK4, .001)
        r = random.Random(seed)                 # every route has its own delays
        out, p = Out(), np.ascontiguousarray(p, float)
        self.lib.episode(ctypes.c_void_p(w.model._address), ctypes.c_void_p(w.data._address), p.ctypes.data_as(self.D), MODES[mode],
                         route.ctypes.data_as(self.D), seconds, ctypes.c_uint(seed), int(stop), ids, r.randint(0, 4),
                         ctypes.c_double(1 - math.exp(-2 / lag) if (lag := r.uniform(0, 10)) > .2 else 1.), ctypes.byref(out))
        return {k: getattr(out, k) for k, _ in Out._fields_}


def start(rng):
    p = np.zeros(NP)
    for j, q in enumerate((0, 0, -.26, .54, -.25, 0)):
        p[6 * j] = q
        p[6 * j + 1:6 * j + 5] = rng.normal(0, .05, 4)
        p[6 * j + 5] = .9
    p[36], p[38], p[70] = rng.uniform(.3, 1.5), rng.uniform(.1, .6), 1
    fb = p[39:69].reshape(5, 6)                 # outputs: hip pitch, knee, ankle pitch, hip roll, ankle roll
    fb[0, :3] = 1.35, 0, 0
    fb[2, :3] = 13.9, .54, 5                    # the reference walker's own standing feedback
    fb[3, 3:] = 3.2, -.1, 0
    fb[4, 3:] = -.56, .77, -.72
    return p


def main():
    mode, budget, restart, out = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    sim, rng, t0 = Sim(), np.random.default_rng(restart), time.time()
    lam, mu = 20, 10
    w = np.log(mu + .5) - np.log(np.arange(1, mu + 1))
    w /= w.sum()
    mueff = 1 / (w ** 2).sum()
    n = NP
    cc, cs = (4 + mueff / n) / (n + 4 + 2 * mueff / n), (mueff + 2) / (n + mueff + 5)
    c1 = 2 / ((n + 1.3) ** 2 + mueff)
    cmu = min(1 - c1, 2 * (mueff - 2 + 1 / mueff) / ((n + 2) ** 2 + mueff))
    damps, chi = 1 + cs, n ** .5 * (1 - 1 / (4 * n) + 1 / (21 * n * n))
    scale = np.maximum(.1, np.abs(start(rng)) * .3)
    scale[36], scale[37:39] = .3, .3
    mean, sigma, C, pc, ps = start(rng) / scale, .5, np.eye(n), np.zeros(n), np.zeros(n)
    seconds, best, gen, evals = 5, (-9, None), 0, 0
    sim.cheap = True
    while (spent := time.time() - t0) < budget:
        if sim.cheap and spent > .7 * budget:
            sim.cheap, best = False, (-9, None)
        vals, B = np.linalg.eigh(C)
        A = B * np.sqrt(np.maximum(vals, 1e-12))
        z = rng.normal(size=(lam, n))
        y = z @ A.T
        X = mean + sigma * y
        f = []
        for x in X:
            got = [sim.run(x * scale, mode, 400000 + s, seconds, mode != "lunge") for s in range(3)]
            evals += 3
            # metres per second, times time upright; a little for staying up, so that there is a slope to climb at first
            f.append(np.mean([g["up"] * g["credited"] / (3.5 * seconds) + .05 * g["up"] - (mode == "v3g") * (3 * max(0, g["effort"] - .19) + max(0, g["slide"] - .48)) for g in got]))
        order = np.argsort(f)[::-1]
        if f[order[0]] > best[0]:
            best = f[order[0]], X[order[0]] * scale
        step = w @ y[order[:mu]]
        mean = mean + sigma * step
        ps = (1 - cs) * ps + (cs * (2 - cs) * mueff) ** .5 * (B @ ((B.T @ step) / np.sqrt(np.maximum(vals, 1e-12))))
        h = np.linalg.norm(ps) / (1 - (1 - cs) ** (2 * gen + 2)) ** .5 < (1.4 + 2 / (n + 1)) * chi
        pc = (1 - cc) * pc + h * (cc * (2 - cc) * mueff) ** .5 * step
        C = (1 - c1 - cmu) * C + c1 * np.outer(pc, pc) + cmu * (y[order[:mu]].T * w) @ y[order[:mu]]
        sigma *= np.exp(min(1, cs / damps * (np.linalg.norm(ps) / chi - 1)))
        gen += 1
        ups = np.mean([sim.run(mean * scale, mode, 400000 + s, seconds, True)["up"] for s in range(3)])
        if seconds < 10 and (ups > .9 or mode == "lunge" and gen % 40 == 0):
            seconds, best = 10, (-9, None)
        if gen % 50 == 0:
            print(mode, restart, gen, f"{seconds}s best {best[0]:.4f} mean of gen {np.mean(f):.4f} sigma {sigma:.3f} up {ups:.2f}", flush=True)
    tests, sim.cheap = {}, False
    for name, p in (("best", best[1]), ("mean", mean * scale)):
        if p is None:
            continue
        got = [sim.run(p, mode, 500000 + s, 40) for s in range(12)]             # fresh routes, full length, falls allowed
        tests[name] = {k: float(np.mean([g[k] for g in got])) for k in got[0]}
        tests[name]["p"] = [float(x) for x in p]
    Path(out).write_text(json.dumps({"mode": mode, "restart": restart, "evals": evals, "seconds": seconds, **tests}))
    print(mode, restart, "evals", evals, {k: {a: round(b, 3) for a, b in v.items() if a != "p"} for k, v in tests.items()})


if __name__ == "__main__":
    main()
