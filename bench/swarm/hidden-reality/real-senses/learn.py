"""The ways to spend a few real tries. Each starts from the body that heavy domain randomisation gave, and sees reality only through Reality.tries.

    calibrate   correct the simulator from every mismatch so far, practise in it, spend the next tries with the new body
    direct      no simulator: change the body on reality itself, keep moving in the direction that scores better
    pick        practise 8 bodies beforehand, each in another guessed world; use the real tries to find out which suits reality
Each returns {tries used: body} at the checkpoints, plus a diary.
"""
import time

import numpy as np

import beliefs
import calibrate as cal
from sim import GOALS, QUIET, SEG, TICKS, make_trial, sensed_score
from train import body, practise

CHECK = (3, 10, 30)


def calibrated(pool, real, x0, seed, batches=(1, 2, 7, 20), generations=8, spread=1., whole=True, say=print):
    x, tries, k, out, diary = x0, [], beliefs.MEAN, {}, []
    cov, nets, worlds, miss = np.diag(beliefs.SD ** 2), [], None, None
    for b, n in enumerate(batches):
        # The bet: what this simulator expects from the next tries, written down before they happen.
        rng = np.random.default_rng([9, seed, b])
        net = body(x)
        bet = [pool.trial(net.struct(), w, make_trial(f"bet:{seed}:{b}:{i}")) for i, w in enumerate(worlds * 2 if worlds else sample(k, cov, spread, rng, 16))]
        t0 = time.time()
        got = real.tries([net] * n)
        tries += [(log, net.meta["kp"], net.meta["kd"]) for log, _ in got]
        nets += [net] * n
        k, cov, before, after = cal.fit(pool, tries, k0=k, seed=seed)
        if whole:
            worlds, miss = explain(pool, k, cov, nets, [t[0] for t in tries], np.random.default_rng([10, seed, b]))
        x = practise(pool, x, lambda r: worlds[r.integers(len(worlds))] if whole else sample(k, cov, spread, r, 1)[0], generations, seed * 100 + b)
        used = len(tries)
        row = dict(tries=used, bet_score=float(np.mean([r.sensed_score for r in bet])), bet_falls=float(np.mean([r.fell for r in bet])),
                   got_score=float(np.mean([sensed_score(log) for log, _ in got])), got_falls=float(np.mean([f for _, f in got])),
                   mismatch=float(np.mean((after / before)[:63])), whole=miss, belief=cal.table(k, cov), seconds=round(time.time() - t0))
        diary.append(row)
        say(f"  calibrate {used}: bet {row['bet_score']:.2f}/{row['bet_falls']:.2f} got {row['got_score']:.2f}/{row['got_falls']:.2f} {row['seconds']}s")
        if used in CHECK:
            out[used] = x
    return out, diary


def explain(pool, k, cov, nets, logs, rng, candidates=48, keep=8, look=8, doubt=.4):
    """Worlds that also get whole tries right. Windows of 40 ms can fit well while the simulator still promises walks that end in a fall:
    then something is going on that no setting describes. So doubt the fitted numbers, replay the same tries in many worlds near
    them, and keep the worlds in which the tries go as they went. Returns those worlds, and the mean error of all and of the kept ones."""
    v = rng.multivariate_normal(k, cov + np.diag((doubt * beliefs.SD) ** 2), candidates, method="cholesky")
    v[:, :13] *= rng.uniform(.5, 1.1, (candidates, 1))
    v[0] = k
    worlds = [beliefs.world(a) for a in v]
    these = np.unique(np.linspace(max(0, len(logs) - 2 * look), len(logs) - 1, look).round().astype(int))
    jobs = []
    for w in worlds:
        for i in these:
            jobs.append((nets[i].struct(), w, same_commands(logs[i], int(rng.integers(1 << 30)))))
    r = pool.map(pool.trial, jobs)
    got = np.array([(q.sensed_score, q.t / TICKS) for q in r]).reshape(candidates, len(these), 2)
    real = np.array([(sensed_score(logs[i]), len(logs[i]) / TICKS) for i in these])
    error = np.abs(got - real).sum(2).mean(1)
    best = np.argsort(error)[:keep]
    return [worlds[i] for i in best], dict(fitted=float(error[0]), kept=float(error[best].mean()), strength=float((v[best, :13].mean() / k[:13].mean())))


def same_commands(log, seed):
    """The try again, as far as the robot knows it: the commands it heard, and other sensor noise."""
    e = make_trial(seed)
    for i in range(GOALS):
        t = QUIET + i * SEG
        if t < len(log):                        # a command it never lived to hear can't matter
            e.goals[i][:] = [float(a) for a in log[t, 100:103]]
    return e


def sample(k, cov, spread, rng, n):
    if not spread:
        return [beliefs.world(k)] * n
    return [beliefs.world(v) for v in rng.multivariate_normal(k, cov * spread ** 2, n, method="cholesky")]


def direct(real, x0, seed, step=.25, lr=1.):
    """Pairs of opposite changes; the body moves along each change by how much better one side did. An odd try is spent on the body as it is."""
    rng = np.random.default_rng([8, seed])
    x, out, used, moves = np.array(x0), {}, 0, []
    while used < CHECK[-1]:
        if used + 2 > CHECK[-1] or used + 1 in CHECK:
            real.tries([body(x)])
            used += 1
        else:
            e = rng.standard_normal(len(x))
            (a, fa), (b, fb) = real.tries([body(x + step * e), body(x - step * e)])
            used += 2
            d = sensed_score(a) - sensed_score(b)
            moves.append(d)
            x = x + lr * step * np.clip(d / .1, -1, 1) * e
        if used in CHECK:
            out[used] = x.copy()
    return out, moves


def pick(real, library, seed):
    """Play every body once, then keep playing the ones whose mean is still among the best."""
    scores, out = [[] for _ in library], {}
    for used in range(1, CHECK[-1] + 1):
        fresh = [i for i, s in enumerate(scores) if not s]
        mean = [np.mean(s) if s else -1 for s in scores]
        i = fresh[0] if fresh else int(np.argmax([m + .15 / len(s) ** .5 for m, s in zip(mean, scores)]))
        scores[i].append(sensed_score(real.tries([body(library[i])])[0][0]))
        if used in CHECK:
            out[used] = library[int(np.argmax([np.mean(s) if s else -1 for s in scores]))]
    return out, [[round(v, 3) for v in s] for s in scores]
