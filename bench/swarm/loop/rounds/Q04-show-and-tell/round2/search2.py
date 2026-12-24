"""Round 1's search on the bad-knee robot, able to stop for a second look. Same optimiser, settings and dice."""
import cma
import numpy as np

from badknee import play
from reach import HIGH, LOW, SCALE, START  # noqa: F401
from search import FEATURES, POP, SIGMA, TRIALS, bonus, setup

GEN = POP * TRIALS


def stage(advice, seed, episodes, fade_over, rng, spent=0, weight=.5):
    """CMA-ES from the advised start. The advice fades to nothing over `fade_over` episodes. Returns means and every attempt."""
    start, lo, hi = setup(advice)
    es = cma.CMAEvolutionStrategy(start / SCALE, SIGMA, {"popsize": POP, "seed": seed + 1, "verbose": -9, "maxiter": 10 ** 9,
                                                         "tolfun": 0, "tolx": 0, "tolflatfitness": 10 ** 9})
    means, attempts = {}, []
    for g in range(episodes // GEN):
        fade = max(0., 1 - g * GEN / fade_over)
        low, high = (lo, hi) if fade > 0 else (LOW, HIGH)
        xs, fits = es.ask(), []
        trials = [int(s) for s in rng.integers(100_000, 1_000_000, TRIALS)]
        for x in xs:
            p = np.clip(x * SCALE, low, high)
            rs = [play(p, s) for s in trials]
            sc = float(np.mean([r["score"] for r, _ in rs]))
            add = weight * fade * float(np.mean([bonus(advice, t) for _, t in rs])) if fade and advice.get("rewards") else 0.
            fits.append(-(sc + add) + .01 * float(np.mean(np.square((x * SCALE - p) / SCALE))))
            traces = [t for _, t in rs if t]
            attempts.append({"score": round(sc, 3), "falls": sum(r["fell"] for r, _ in rs), "gave_way": sum(r["gave_way"] for r, _ in rs),
                             **{k: round(float(np.mean([f(t) for t in traces])), 3) for k, f in FEATURES.items()}})
        es.tell(xs, fits)
        spent += GEN
        means[spent] = [round(float(v), 3) for v in np.clip(es.mean * SCALE, low, high)]
    return means, attempts
