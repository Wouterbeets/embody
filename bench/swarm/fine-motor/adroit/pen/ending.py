"""How the frozen body's confirm episodes end: does the pen stay in the goal, or is it dropped? Reads the simulator, so only for reporting."""
import os
import sys
from multiprocessing import get_context
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / 'kit')]
os.environ['MUJOCO_GL'] = 'egl'
import numpy as np  # noqa: E402


def episode(job):
    eyes, seed = job
    from embody import Loop
    from run import load, plain
    from worlds import make
    world = make('AdroitHandPenSparse-v2', eyes=eyes)
    obs = world.reset(seed)
    m, d = world.sim()
    body, loop, done = load(HERE / 'body.py')(), Loop(), False
    body.reset(obs, SimpleNamespace(dt=world.dt, limit=world.limit, task='pen'))
    wins, heights = [], []
    while not done:
        loop.tick(plain(body.sense(obs)), body.propose)
        obs, done, win = world.step(body.move(obs, loop.pending.get('pen')))
        wins.append(win)
        heights.append(world.env.unwrapped.data.xpos[world.env.unwrapped.obj_body_id][2])
    run = best = 0
    for w in wins:
        run = run + 1 if w else 0
        best = max(best, run)
    # the task's own dense reward calls the pen dropped below 0.075 m
    return seed, any(wins), sum(wins), best, wins[-1], min(heights) < .075


if __name__ == '__main__':
    seeds = [b + i for b in (1_000_000, 2_000_000, 3_000_000) for i in range(50)]
    with get_context('spawn').Pool(4) as p:
        for eyes in ('exact', 'camera'):
            r = np.array(p.map(episode, [(eyes, s) for s in seeds], chunksize=5))
            print(eyes, 'any %.1f  over 20 steps %.1f  over 20 in a row %.1f  in the goal at the last step %.1f  dropped %.1f  dropped after success %.1f' % tuple(
                100 * np.mean(c) for c in (r[:, 1], r[:, 2] > 20, r[:, 3] > 20, r[:, 4], r[:, 5], r[:, 5] & (r[:, 1] > 0))),
                'median in a row', np.median(r[:, 3]), flush=True)
            print('  dropped:', r[r[:, 5] > 0, 0].tolist())
