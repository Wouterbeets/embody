"""Evolution strategies on 116 numbers of the walking body: offset, output scale, kp and kd of each of its 29 joints.

Every method that practises uses this one trainer. What differs is only the world it practises in.
"""
import time

import numpy as np

from sim import NB, Net, make_trial

SIGMA = np.r_[np.full(NB, .08), np.full(NB, .08), np.full(2 * NB, .10)]
BASE = Net()


def body(x):
    """x: 116 numbers in units of SIGMA -> network."""
    v = x * SIGMA
    return BASE.changed(v[:NB], np.exp(v[NB:2 * NB]), np.exp(v[2 * NB:3 * NB]), np.exp(v[3 * NB:]))


def score(pool, xs, worlds, trials):
    """Mean score and falls of each body over the paired (world, trial) list."""
    nets = [body(x).struct() for x in xs]
    rs = pool.map(pool.trial, [(n, w, copy_trial(e)) for n in nets for w, e in zip(worlds, trials)])
    a = np.array([(r.score, r.fell, r.effort) for r in rs]).reshape(len(xs), len(worlds), 3)
    return a


def copy_trial(e):
    return type(e).from_buffer_copy(e)          # threads write the start pose into it


def practise(pool, x0, draw_world, generations, seed, pairs=24, each=4, lr=.15, say=None):
    """Climb the mean score over worlds from draw_world(rng). Returns the average of the last third of the path, which is less noisy than its end."""
    rng = np.random.default_rng([77, seed])
    x, m, v, path, t0 = np.array(x0, float), np.zeros(len(SIGMA)), 0., [], time.time()
    for g in range(1, generations + 1):
        eps = rng.standard_normal((pairs, len(x)))
        jobs = []
        for e in eps:
            wt = [(draw_world(rng), make_trial(f"practice:{rng.integers(1 << 40)}")) for _ in range(each)]
            for side in (1, -1):
                n = body(x + side * e).struct()
                jobs += [(n, w, copy_trial(t)) for w, t in wt]
        r = np.array([q.score for q in pool.map(pool.trial, jobs)]).reshape(pairs, 2, each)
        d = (r[:, 0] - r[:, 1]).mean(1) / 2
        d = np.clip(d, -4 * np.median(np.abs(d)), 4 * np.median(np.abs(d)))
        grad = (d[:, None] * eps).mean(0)
        m, v = .8 * m + .2 * grad, .9 * v + .1 * (grad ** 2).mean()
        x = x + lr * (m / (1 - .8 ** g)) / max(1e-9, np.sqrt(v / (1 - .9 ** g)))
        path.append(x.copy())
        if say and g % say == 0:
            print(f"  gen {g} practice score {r.mean():.3f} size {np.sqrt((x ** 2).mean()):.2f} {time.time() - t0:.0f}s", flush=True)
    return np.mean(path[-max(1, generations // 3):], 0) if path else x
