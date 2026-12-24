"""Harder than the bench: camera-tier errors multiplied, and which finger really pressed the shutter.

  python stress.py body.py --noise 1,2,4 --seeds 100:116            noise multiplies the bias and jitter; delay and rate stay
  python stress.py body.py --noise 1 --shove .5                     N s of shove in a random direction on the camera after it is lifted
"""
import argparse
import os
import sys
from collections import Counter
from multiprocessing import get_context
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'kit'))
from run import Loop, load, plain  # noqa: E402
from worlds import Eyes, make, mujoco, np  # noqa: E402
from scipy.spatial.transform import Rotation  # noqa: E402


def blur(world, noise, seed):
    """The kit's camera tier with its bias and jitter multiplied. Returns the first observation."""
    rng, bias = np.random.default_rng([seed, 78]), {}

    def noisy(name, pose):
        if name not in bias:
            bias[name] = rng.normal(0, .003, 3) * noise, rng.normal(0, np.radians(2) / 3 ** .5, 3) * noise
        turn = Rotation.from_rotvec(bias[name][1] + rng.normal(0, np.radians(.5) / 3 ** .5, 3) * noise)
        quat = (turn * Rotation.from_quat(pose[1], scalar_first=True)).as_quat(scalar_first=True)
        return pose[0] + bias[name][0] + rng.normal(0, .001, 3) * noise, quat
    world.eyes = Eyes('camera', world.dt, seed)
    world.eyes.noisy = noisy
    return world.look(world.env.observation())


def play(job):
    path, noise, touch, shove, seed = job
    world = make('bimanual_photograph', 'camera' if noise else 'exact', touch)
    obs = world.reset(seed)
    m, d = world.sim()
    if noise:
        obs = blur(world, noise, seed)
    body, loop, missed = load(path)(), Loop(), []
    body.reset(obs, SimpleNamespace(dt=world.dt, limit=world.limit, task=world.task))
    cam, cap = m.body('link_19').id, m.geom('camera_body_top_cap').id
    rest, kick, done, win = d.xpos[cam][2], None, False, False
    way = np.random.default_rng([seed, 5]).normal(size=3)
    while not done:
        state = plain(body.sense(obs))
        tick = loop.tick(state, body.propose)
        if tick['wake']:
            missed.append((tick['result'] or {}).get('id', 'empty'))
        if shove and kick is None and d.xpos[cam][2] > rest + .12:
            kick = world.t
        d.xfrc_applied[cam, :3] = way / np.linalg.norm(way) * shove / .1 if kick is not None and world.t < kick + 5 else 0
        obs, done, win = world.step(body.move(obs, loop.pending.get('body')))
    by = {m.body(m.geom_bodyid[c.geom2 if c.geom1 == cap else c.geom1]).name
          for c in d.contact[:d.ncon] if cap in (c.geom1, c.geom2)}
    return win, world.t, sorted(by), missed, world.info


def main():
    a = argparse.ArgumentParser()
    a.add_argument('body')
    a.add_argument('--noise', default='1,2,4')
    a.add_argument('--shove', type=float, default=0)
    a.add_argument('--touch', default='both', choices=['off', 'on', 'both'])
    a.add_argument('--seeds', default='100:116')
    a.add_argument('--jobs', type=int, default=os.cpu_count())
    a.add_argument('-v', action='store_true')
    a = a.parse_args()
    lo, hi = map(int, a.seeds.split(':'))
    keys = [(float(n), t) for n in a.noise.split(',') for t in (False, True) if a.touch in ('both', ('off', 'on')[t])]
    jobs = [(a.body, n, t, a.shove, s) for n, t in keys for s in range(lo, hi)]
    with get_context('spawn').Pool(a.jobs) as pool:
        rows = pool.map(play, jobs, chunksize=1)
    for i, (n, t) in enumerate(keys):
        part = rows[i * (hi - lo):(i + 1) * (hi - lo)]
        won = [r for r in part if r[0]]
        print(f'noise x{n:g} touch {"on " if t else "off"} shove {a.shove:g}: {len(won)}/{len(part)}',
              'median steps', np.median([r[1] for r in won] or [0]), 'pressed by', dict(Counter(b for r in won for b in r[2])))
        if a.v:
            for s, r in enumerate(part):
                if not r[0] or r[3]:
                    print('   seed', lo + s, 'won' if r[0] else 'LOST', r[1], r[3][:8],
                          {k: round(float(v), 2) for k, v in r[4].items() if k in ('radial_dist', 'region_height_dist', 'view_angle_deg')})


if __name__ == '__main__':
    main()
