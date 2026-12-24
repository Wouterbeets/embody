"""Fits feel.json: how far the tongs are open, from the 16 finger joint angles, the commanded squeeze and the thumb-to-finger distance.

  python fit_feel.py        plays body.py on development seeds 5000 to 5059, camera tier

The labels are the simulator's true opening on those seeds. The body never sees them, only the fitted numbers.
"""
import importlib.util
import json
import sys
from multiprocessing import get_context
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'kit'))
import numpy as np  # noqa: E402
from run import Loop, load, plain  # noqa: E402
from worlds import make  # noqa: E402


def play(seed):
    w = make('pinch_tongs', eyes='camera', blur=float([.5, 1, 2][seed % 3]))
    obs, body, loop, rows, done = w.reset(seed), load(HERE / 'body.py')(), Loop(), [], False
    body.reset(obs, SimpleNamespace(dt=w.dt, limit=w.limit, task=w.task))
    m, d = w.sim()
    at = m.joint('joint_0').qposadr[0]
    while not done:
        loop.tick(plain(body.sense(obs)), body.propose)
        obs, done, _ = w.step(body.move(obs, loop.pending.get('hand')))
        if body.force > 0 and w.t % 4 == 0:
            rows.append(np.r_[seed, body.up > .1, d.qpos[at], body.force, obs['R']['fingers']])
    return rows


if __name__ == '__main__':
    spec = importlib.util.spec_from_file_location('hand', HERE / 'body.py')
    hand = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hand)
    with get_context('spawn').Pool() as pool:
        R = np.array(sum(pool.map(play, range(5000, 5060)), []))
    q = R[:, 4:]
    gap = np.array([np.linalg.norm(hand.tip('mf', x[4:8]) - hand.tip('th', x[12:])) for x in q])
    X, out = np.c_[q, R[:, 3], gap, gap ** 2, np.ones(len(q))], {}
    for name, up in (('air', 1), ('table', 0)):
        here, late = R[:, 1] == up, R[:, 0] >= 5040
        c = np.linalg.lstsq(X[here & ~late], R[here & ~late, 2], rcond=None)[0]
        print(name, 'median error on 20 seeds kept aside, rad:', np.median(np.abs(X[here & late] @ c - R[here & late, 2])).round(4))
        out[name] = np.linalg.lstsq(X[here], R[here, 2], rcond=None)[0].round(5).tolist()
    (HERE / 'feel.json').write_text(json.dumps(out))
