"""Learn where the hammer sits in the closed hand, from finger angles alone and from finger angles plus touch.

Development seeds only. The labels are the simulator's true hammer pose while the hand holds it, so this step is
privileged; the fitted numbers in feel.json are all the body keeps. It prints the error on seeds it did not fit.
"""
import json
import os
import sys
from multiprocessing import Pool
from types import SimpleNamespace

os.environ['OPENBLAS_NUM_THREADS'] = '1'
sys.path[:0] = ['../kit', '.']
import numpy as np  # noqa: E402
from body import Body  # noqa: E402
from run import Loop, plain  # noqa: E402
from scipy.spatial.transform import Rotation as R  # noqa: E402
from worlds import make  # noqa: E402


def episode(seed):
    world, body, loop, rows = make('hammer_nail', 'camera', True), Body(), Loop(), []
    obs, done = world.reset(seed), False
    body.reset(obs, SimpleNamespace(dt=.02, limit=1000, task='hammer_nail'))
    m, d = world.sim()
    h = m.body('hammer_body').id
    while not done:
        loop.tick(plain(body.sense(obs)), body.propose)
        bet = loop.pending.get('hand')
        if bet and bet['act'][0] in ('lift', 'aim', 'strike') and world.t % 5 == 0:
            turn = (body.r.inv() * R.from_quat(d.xquat[h], scalar_first=True)).as_rotvec()
            rows.append(np.r_[seed, obs['R']['fingers'], [np.log1p(obs['touch']['R' + f]) for f in ('ff', 'mf', 'rf', 'th', 'palm')],
                              body.r.inv().apply(d.xpos[h] - body.p), turn])
        obs, done, _ = world.step(body.move(obs, bet))
    return rows


if __name__ == '__main__':
    with Pool() as pool:
        data = np.array([r for rows in pool.map(episode, range(1000, 1200)) for r in rows])
    seed, y, out = data[:, 0], data[:, -6:], {}
    train = seed < 1150
    for name, cols in (('fingers', slice(1, 17)), ('touch', slice(1, 22))):
        x = data[:, cols]
        mean, std = x[train].mean(0), x[train].std(0) + 1e-3
        z = np.c_[np.ones(len(x)), (x - mean) / std]
        w = np.linalg.solve(z[train].T @ z[train] + 1. * np.eye(z.shape[1]), z[train].T @ y[train])
        miss = z @ w
        angle = np.degrees((R.from_rotvec(miss[~train, 3:]).inv() * R.from_rotvec(y[~train, 3:])).magnitude())
        far = 1000 * np.linalg.norm(miss[~train, :3] - y[~train, :3], axis=1)
        print(f'{name:8} held-out: {np.median(angle):.1f} deg median, {np.quantile(angle, .95):.1f} deg p95; {np.median(far):.1f} mm median, {np.quantile(far, .95):.1f} mm p95')
        out[name] = {'mean': mean.tolist(), 'std': std.tolist(), 'weights': w.tolist()}
    rest = np.degrees((R.from_rotvec(y[train, 3:].mean(0)).inv() * R.from_rotvec(y[~train, 3:])).magnitude())
    print(f'constant held-out: {np.median(rest):.1f} deg median, {np.quantile(rest, .95):.1f} deg p95; rows {len(data)}')
    json.dump(out, open('feel.json', 'w'))
