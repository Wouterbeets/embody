"""Practice for the pen: try finger moves, remember for every wanted direction the move that held it best.

The pen always starts in the same place and only the wanted direction changes, so one try is a lesson about every
direction the pen passed through. This is a quality-diversity search (MAP-Elites) with a grid of 21 x 21 goals.
Tries count against nobody's seeds: no goal of the benchmark is ever drawn here, only the grid.

  python practice.py SECONDS [JOBS]     continues from moves.npz if it is there
A move is four hand postures (24 motor commands each, -1..1), reached one after the other, the last one kept.
Every try is made with a slightly different push on the commands, so moves that only work by luck lose their place.
"""
import os
import sys
import time
from multiprocessing import get_context
from pathlib import Path

for v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS'):
    os.environ.setdefault(v, '1')
import numpy as np

HERE = Path(__file__).resolve().parent
G = 21
A, B = (g.ravel() for g in np.meshgrid(np.linspace(-1, 1, G), np.linspace(-1, 1, G), indexing='ij'))
TIMES = np.array([25, 55, 85, 115])
CENTRE = np.array([0, -.2, .25])
env = None


def goals():
    """Unit vectors the benchmark would ask for at each grid point, by its own euler2quat."""
    from gymnasium_robotics.utils.rotations import euler2quat
    from scipy.spatial.transform import Rotation
    return np.array([Rotation.from_quat(euler2quat(np.array([a, b, 0.])), scalar_first=True).as_matrix()[:, 2] for a, b in zip(A, B)])


def commands(keys, t, start):
    """Straight lines between postures."""
    k = int(np.searchsorted(TIMES, t))
    if k >= len(TIMES):
        return keys[-1]
    t0, a = (0, start) if k == 0 else (TIMES[k - 1], keys[k - 1])
    return a + (keys[k] - a) * (t - t0) / (TIMES[k] - t0)


def attempt(job):
    """Play one move. Returns how good it is for every goal: ticks held with some margin, up to 1 per tick."""
    global env
    keys, seed, wobble = job
    if env is None:
        import gymnasium
        import gymnasium_robotics
        gymnasium.register_envs(gymnasium_robotics)
        env = gymnasium.make('AdroitHandPenSparse-v2').unwrapped
        env.goals = goals()
    env.reset(seed=0)
    rng = np.random.default_rng(seed)
    d, m = env.data, env.model
    start = (0 - env.act_mean) / env.act_rng
    push = rng.normal(0, wobble, 24)
    score = np.zeros(len(A))
    for t in range(1, 201):
        a = np.clip(commands(keys, t, start) + push + rng.normal(0, wobble, 24), -1, 1)
        env.do_simulation(env.act_mean + a * env.act_rng, env.frame_skip)
        p = d.xpos[env.obj_body_id]
        if p[2] < .12:
            break
        axis = d.site_xpos[env.obj_t_site_id] - d.site_xpos[env.obj_b_site_id]
        dot = env.goals @ (axis / np.linalg.norm(axis))
        if np.linalg.norm(p - CENTRE) < .07:
            score += np.clip((dot - .95) / .03, 0, 1)
    return score


def main():
    limit, jobs = float(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 4
    file, rng, began = HERE / 'moves.npz', np.random.default_rng(int(time.time())), time.time()
    if file.exists():
        z = np.load(file)
        keys, best, tries = z['keys'].astype(float), z['best'].astype(float), int(z['tries'])
    else:
        keys, best, tries = np.zeros((len(A), 4, 24)), np.zeros(len(A)), 0
    said = 0
    with get_context('spawn').Pool(jobs) as pool:
        while time.time() - began < limit:
            batch = []
            for _ in range(64):
                have = np.flatnonzero(best > 0)
                if len(have) == 0 or rng.random() < .03:
                    k = np.repeat(rng.uniform(-1, 1, (1, 24)), 4, 0) * rng.uniform(.2, 1) + rng.normal(0, .3, (4, 24))
                else:                                   # start from a neighbour of a goal that is still poorly served
                    poor = np.exp(-best / 25)
                    want = rng.choice(len(A), p=poor / poor.sum())
                    dist = np.hypot(A[have] - A[want], B[have] - B[want])
                    parent = have[np.argmin(dist + rng.exponential(.25, len(have)) - best[have] / 400)]
                    k = keys[parent].copy()
                    if rng.random() < .3:
                        other = keys[rng.choice(have)]
                        cut = rng.random((4, 24)) < rng.random() * .5
                        k[cut] = other[cut]
                    who = rng.random((4, 24)) < rng.choice([.05, .15, .5])
                    k += who * rng.normal(0, rng.choice([.05, .15, .4]), (4, 24))
                    if rng.random() < .3:
                        k[2:] = k[2] + (k[3] - k[2]) * rng.random()
                batch.append(np.clip(k, -1, 1))
            once = pool.map(attempt, [(k, int(rng.integers(1 << 30)), .02) for k in batch], chunksize=4)
            tries += len(batch)
            good = [i for i, s in enumerate(once) if (s > best + 1).any()]
            again = pool.map(attempt, [(batch[i], int(rng.integers(1 << 30)), .02) for i in good for _ in range(2)], chunksize=1)
            tries += len(again)
            for n, i in enumerate(good):                # keep it only if it works three times out of three
                s = np.minimum(once[i], np.minimum(again[2 * n], again[2 * n + 1]))
                win = s > best + .5
                keys[win], best[win] = batch[i], s[win]
            if time.time() - began > said:
                said += 30
                print(f'{time.time() - began:5.0f}s tries {tries} goals held >25 ticks {np.mean(best > 25):.2f} any {np.mean(best > 1):.2f} mean {best.mean():.0f}', flush=True)
                np.savez_compressed(file, keys=keys.astype(np.float32), best=best.astype(np.float32), tries=tries)
    np.savez_compressed(file, keys=keys.astype(np.float32), best=best.astype(np.float32), tries=tries)
    print(np.array2string(best.reshape(G, G).astype(int), max_line_width=200))


if __name__ == '__main__':
    main()
