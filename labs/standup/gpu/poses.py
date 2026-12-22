"""Separate GPU practice/validation starts and bilateral roll priors from the CPU rig."""
import argparse
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import floor
import trials

FAMILIES = ('left', 'right', 'prone')


def start(pair):
    family, seed = pair
    r = floor.rig
    s, _, _ = floor.spawn(r, family, seed)
    return r.data.qpos[:50].copy(), r.data.qvel[:49].copy(), s['motors']['q'], r.strength, r.model.geom_friction[r.floor[0], 0]


def export(root, jobs):
    floor.setup(root)
    r = floor.rig
    lib, robot = trials.lib, trials.robot
    seeds = [lib['prone_poses'], [lib['side_collapse'], lib['prone_poses'][1]]]
    for key in ('ball_shove', 'tuck_roll', 'fast_side_shove', 'heel_scoot', 'wall_kick', 'kip_pivot'):
        seeds.append(lib[key][0][:2])
    seeds.extend([[robot.mirror_pose(q) for q in pair] for pair in seeds.copy()])
    pairs = [(family, 11000000+1000*i+j) for i, family in enumerate(FAMILIES) for j in range(128)]
    with mp.get_context('fork').Pool(jobs) as pool:
        rows = pool.map(start, pairs)
    pos, vel, q, strength, friction = map(np.asarray, zip(*rows, strict=True))
    np.savez(root / 'poses.npz', pos=pos, vel=vel, poses=np.repeat(q[:, None], 3, axis=1),
             strength=strength, friction=friction, families=FAMILIES, seeds=np.asarray(seeds),
             ready=lib['supine_ready'], qa=r.qa, va=r.va, act=r.act, limits=r.limit,
             lower=r.qmin, upper=r.qmax, kp=np.minimum(robot.kp_roll, r.kp_cap),
             kd=np.minimum(robot.kd_roll, r.kd_cap), k3=np.full(len(rows), 200))
    print(len(rows), 'physical starts;', len(seeds), 'motion priors', flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('-j', type=int, default=3)
    a = p.parse_args()
    export(a.root, a.j)
