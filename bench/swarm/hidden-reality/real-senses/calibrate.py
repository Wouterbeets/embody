"""Correct the simulator from its mismatches with reality.

A logged try is cut into short windows. The simulator restarts from what the robot sensed at the start of each window, hears the same
commands, and predicts what is sensed next. The differences are fitted by Gauss-Newton with a prior, so that a number that
the tries say nothing about stays at its first guess and stays uncertain.
"""
import numpy as np

from beliefs import HIGH, LOW, MEAN, NAMES, SD, world

H = 20                                          # ticks in a window: 40 ms
UNIT = np.ones(5)
STEP = np.array([.08] * 13 + [1., 1., .1, .1, .1, .5, .3])


def smooth(log, half=4):
    """Offline smoothing of what was sensed (a local quadratic over 18 ms). Commands stay as they were sent."""
    t = np.arange(-half, half + 1.)
    c = np.linalg.pinv(np.stack([t ** 0, t, t ** 2], 1))[0]
    out, pad = log.copy(), np.pad(log[:, :71], ((half, half), (0, 0)), "edge")
    out[:, :71] = sum(a * pad[i:i + len(log)] for i, a in enumerate(c))
    out[:, :4] /= np.linalg.norm(out[:, :4], axis=1, keepdims=True)
    return out


def windows(log, rng, most):
    s = np.arange(40, len(log) - H - 1, H)
    return np.sort(rng.choice(s, most, replace=False)) if len(s) > most else s


def residuals(pool, ks, tries, starts):
    """Prediction errors for each belief in ks: array (beliefs, windows, sensed channels)."""
    jobs = [(world(k), kp, kd, log, s, H, UNIT) for k in ks for (log, kp, kd), s in zip(tries, starts)]
    out = pool.map(pool.replay, jobs)
    n = len(tries)
    return np.array([np.concatenate(out[i * n:(i + 1) * n]) for i in range(len(ks))])


def fit(pool, tries, k0=MEAN, total=300, rounds=7, seed=0, inflate=4.):
    """tries: [(log, kp, kd)]. Returns belief, its covariance, and the mismatch per channel before and after."""
    rng = np.random.default_rng([5, seed])
    starts = [windows(t[0], rng, max(20, total // len(tries))) for t in tries]
    tries = [(smooth(log), kp, kd) for log, kp, kd in tries]
    keep = [i for i, s in enumerate(starts) if len(s)]
    tries, starts = [tries[i] for i in keep], [starts[i] for i in keep]
    k, scale, before = np.array(k0, float), None, None
    for it in range(rounds):
        r = residuals(pool, [k] + [k + d for d in np.diag(STEP)], tries, starts)
        r0 = r[0]
        if before is None:
            before = np.median(np.abs(r0), 0) * 1.48
        scale = np.median(np.abs(r0), 0) * 1.48 + 1e-6
        J = (r[1:] - r0) / STEP[:, None, None] / scale
        e = r0 / scale
        w = 1 / np.maximum(1, np.abs(e) / 2) / np.maximum(1, np.abs(J * STEP[:, None, None]).max(0) / 5)     # large errors and chaotic windows count less
        A = np.einsum("iab,jab,ab->ij", J, J, w) / inflate + np.diag(1 / SD ** 2)
        g = np.einsum("iab,ab,ab->i", J, e, w) / inflate + (k - MEAN) / SD ** 2
        step = np.clip(-np.linalg.solve(A, g), -1.5 * SD, 1.5 * SD)
        k = np.clip(k + step, LOW, HIGH)
        if np.abs(step / SD).max() < .03:
            break
    before += 1e-9
    after = np.median(np.abs(residuals(pool, [k], tries, starts)[0]), 0) * 1.48
    return k, np.linalg.inv(A), before, after


def table(k, cov):
    return {n: (round(float(a), 3), round(float(b), 3)) for n, a, b in zip(NAMES, k, np.sqrt(np.diag(cov)))}
