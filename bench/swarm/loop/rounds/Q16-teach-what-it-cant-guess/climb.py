"""The same CMA-ES as Q04 for every arm of a world. Advice sets where it starts, limits and a posture bonus, and fades away."""
import sys
from pathlib import Path

import cma
import numpy as np

import facts                                                        # noqa: F401  (sets the path)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Q04-show-and-tell" / "kit" / "lowrack"))
import importlib.util                                               # noqa: E402

_s = importlib.util.spec_from_file_location("q04_search", Path(__file__).resolve().parents[1] / "Q04-show-and-tell/kit/lowrack/search.py")
q04 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(q04)
FEATURES, bonus = q04.FEATURES, q04.bonus
POP, TRIALS, GEN = 12, 4, 48


def setup(world, advice, base=None):
    start, lo, hi = np.array(world.start if base is None else base, float), world.low.copy(), world.high.copy()
    for name, v in advice.get("start", {}).items():
        start[world.names.index(name)] = v
    for name, (a, b) in advice.get("limits", {}).items():
        i = world.names.index(name)
        lo[i], hi[i] = max(lo[i], a), min(hi[i], b)
        assert lo[i] <= hi[i], name
    for r in advice.get("rewards", []):
        assert r["feature"] in FEATURES and r["from"] != r["to"], r
    return np.clip(start, lo, hi), lo, hi


def stage(world, advice, seed, episodes, fade_over, rng, sigma, spent=0, base=None, weight=.5):
    start, lo, hi = setup(world, advice, base)
    es = cma.CMAEvolutionStrategy(start / world.scale, sigma, {"popsize": POP, "seed": seed + 1, "verbose": -9, "maxiter": 10 ** 9,
                                                               "tolfun": 0, "tolx": 0, "tolflatfitness": 10 ** 9})
    means, attempts, last = {}, [], None
    for g in range(episodes // GEN):
        fade = max(0., 1 - g * GEN / fade_over)
        low, high = (lo, hi) if fade > 0 else (world.low, world.high)
        xs, fits = es.ask(), []
        trials = [int(s) for s in rng.integers(100_000, 1_000_000, TRIALS)]
        for x in xs:
            p = np.clip(x * world.scale, low, high)
            rs = [world.play(p, s) for s in trials]
            sc = float(np.mean([r["score"] for r, _ in rs]))
            add = weight * fade * float(np.mean([bonus(advice, t) for _, t in rs])) if fade and advice.get("rewards") else 0.
            fits.append(-(sc + add) + .01 * float(np.mean(np.square((x * world.scale - p) / world.scale))))
            tr = [t for _, t in rs if t]
            attempts.append({"score": round(sc, 3), "falls": sum(r["fell"] for r, _ in rs), "worked": sum(r["success"] for r, _ in rs),
                             "closest_cm": round(float(np.mean([min(x["gap"] for x in t) for t in tr])) * 100, 1),
                             **({"point_moved_cm": round(float(np.mean([t[-1]["moved"] for t in tr])), 1)} if "moved" in tr[0][0] else {}),
                             **{k: round(float(np.mean([f(t) for t in tr])), 3) for k, f in FEATURES.items()}})
            bad = [t for r, t in rs if not r["success"] and t]
            last = bad[0] if bad else last              # one failure, moment by moment, for the reader who looks
        es.tell(xs, fits)
        spent += GEN
        means[spent] = [round(float(v), 3) for v in np.clip(es.mean * world.scale, low, high)]
    return means, attempts, last
