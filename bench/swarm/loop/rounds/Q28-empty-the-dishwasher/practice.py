"""Openings for each stage, and one search: CMA-ES as in Q04, Q16 and Q23. Advice sets the start and limits, and fades over half the episodes."""
import pickle

import cma
import mujoco
import numpy as np

import stages
from washer import HERE, Washer

POP, TRIALS, GEN = 12, 4, 48
PRACTICE, FRESH = range(100_000, 100_240), range(9_400_000, 9_400_100)
FULL = mujoco.mjtState.mjSTATE_INTEGRATION
OPENINGS = HERE / "openings.pkl"            # made once by `openings.py`; not in the repository
_open = None


def freeze(w):
    s = np.empty(mujoco.mj_stateSize(w.m, FULL))
    mujoco.mj_getState(w.m, w.d, s, FULL)
    return s, w.t


def opening(stage, seed):
    """A world at the beginning of `stage`. For `lift` and `put` the hand-made motion has done what comes before."""
    global _open
    w = Washer(seed)
    if stage == "pull":
        return w, None
    if _open is None:
        _open = pickle.loads(OPENINGS.read_bytes())
    state, t, begin = _open[stage, seed]
    mujoco.mj_setState(w.m, w.d, state, FULL)
    mujoco.mj_forward(w.m, w.d)
    w.t = t
    return w, {k: np.copy(v) if isinstance(v, np.ndarray) else v for k, v in begin.items()}


def play(stage, v, seed):
    w, begin = opening(stage, seed)
    return stages.play(w, stage, stages.named(stage, v), begin)[0]


def search(stage, advice, seed, episodes):
    """Returns {episodes used: motion} and a short log per candidate."""
    names = [k[0] for k in stages.KNOBS[stage]]
    LOW, HIGH, start, unit = stages.bounds(stage)
    lo, hi = LOW.copy(), HIGH.copy()
    for k, v in advice.get("start", {}).items():
        start[names.index(k)] = v
    for k, (a, b) in advice.get("limits", {}).items():
        i = names.index(k)
        lo[i], hi[i] = max(lo[i], a), min(hi[i], b)
    start = np.clip(start, lo, hi)
    es = cma.CMAEvolutionStrategy(start / unit, 1., {"popsize": POP, "seed": seed + 1, "verbose": -9, "maxiter": 10 ** 9, "tolfun": 0, "tolx": 0, "tolflatfitness": 10 ** 9})
    rng, means, log = np.random.default_rng(seed), {0: start.tolist()}, []
    for g in range(episodes // GEN):
        low, high = (lo, hi) if g * GEN < episodes / 2 else (LOW, HIGH)
        xs, fits = es.ask(), []
        trials = rng.choice(np.array(PRACTICE), TRIALS, replace=False)
        for x in xs:
            p = np.clip(x * unit, low, high)
            rs = [play(stage, p, int(s)) for s in trials]
            sc = float(np.mean([r["score"] for r in rs]))
            fits.append(-sc + .01 * float(np.mean(np.square((x * unit - p) / unit))))
            log.append([round(sc, 3), *(sum(r[k] for r in rs) for k in ("success", "fell", "dropped", "broke"))])
        es.tell(xs, fits)
        means[(g + 1) * GEN] = [round(float(v), 3) for v in np.clip(es.mean * unit, low, high)]
    return means, log
