"""Score a pen body the hard way: does it hold the pen to the end, and does it survive a start or motors that are a little off?

  python steady.py body.py 0:100                 development
  python steady.py body.py 4000000:4000150 --out steady.json
Same worlds as kit/run.py. The disturbance is put into the simulator before the body sees anything. "end": in the goal at the last
of the 200 steps. "dropped": the pen went below 0.075 m, where the task's own dense reward calls it dropped.
"""
import json
import os
import sys
from multiprocessing import get_context
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / 'kit')]
os.environ['MUJOCO_GL'] = 'egl'
import numpy as np  # noqa: E402

CASES = {'standard': (0, 0, 0), 'start 0.5 mm, 0.5 deg': (.0005, .5, 0), 'start 2 mm, 2 deg': (.002, 2, 0),
         'motor noise 0.05': (0, 0, .05), 'start 2 mm, 2 deg, motor noise 0.05': (.002, 2, .05)}


def episode(job):
    path, eyes, case, seed = job
    import mujoco
    from embody import Loop
    from run import load, plain
    from worlds import make
    world = make('AdroitHandPenSparse-v2', eyes=eyes)
    obs = world.reset(seed)
    m, d = world.sim()
    rng, (shift, turn, motor) = np.random.default_rng([seed, 5]), CASES[case]
    if shift:
        d.qpos[-6:-3] += rng.normal(0, shift, 3)
        d.qpos[-3:] += rng.normal(0, np.radians(turn), 3)
        mujoco.mj_forward(m, d)
        world.begin(seed)                                       # the camera's first picture shows the shifted pen
        obs = world.look(world.env.unwrapped._get_obs())
    body, loop, done, wins, low = load(path)(), Loop(), False, [], 9
    body.reset(obs, SimpleNamespace(dt=world.dt, limit=world.limit, task='pen'))
    while not done:
        loop.tick(plain(body.sense(obs)), body.propose)
        a = body.move(obs, loop.pending.get('pen'))
        if motor:
            a = np.clip(a + rng.normal(0, motor, 24), -1, 1)
        obs, done, win = world.step(a)
        wins.append(win)
        low = min(low, d.xpos[world.env.unwrapped.obj_body_id][2])
    return any(wins), sum(wins) > 20, wins[-1], low < .075


if __name__ == '__main__':
    lo, hi = map(int, sys.argv[2].split(':'))
    out = {}
    with get_context('spawn').Pool(4) as p:
        for eyes in ('exact', 'camera'):
            for case in CASES:
                r = 100 * np.mean(p.map(episode, [(sys.argv[1], eyes, case, s) for s in range(lo, hi)], chunksize=5), 0)
                out[f'{eyes}, {case}'] = dict(zip(('any', 'held', 'end', 'dropped'), r.round(1).tolist()))
                print(f'{eyes:7s}{case:38s}', out[f'{eyes}, {case}'], flush=True)
    if '--out' in sys.argv:
        Path(sys.argv[sys.argv.index('--out') + 1]).write_text(json.dumps({'body': Path(sys.argv[1]).name, 'seeds': sys.argv[2], 'scores': out}, indent=1))
