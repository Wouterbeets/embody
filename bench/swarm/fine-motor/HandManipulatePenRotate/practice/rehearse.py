"""Rehearse every move in skills.npz from many starts and remember where each start led:  python rehearse.py TIMES"""
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import practise
from sim import Sim, axis

FILE = Path(__file__).parents[1] / 'skills.npz'


def job(a):
    keys, i, n = a
    practise.S = practise.S or Sim('HandManipulatePenRotate-v1')
    s, acts, out = practise.S, practise.acts(keys.astype(float).ravel()).astype('f4'), []
    for k in range(n):
        s.reset(np.random.default_rng([i, k, 7]))
        start = s.pos
        for t in range(100):
            s.step(acts[t])
        out.append(np.r_[start, axis(s.quat) if s.pos[2] > .05 else [0, 0, 0]])
    return out


if __name__ == '__main__':
    z = dict(np.load(FILE))
    n = int(sys.argv[1])
    with Pool(4) as p:
        r = np.array(p.map(job, [(k, i, n) for i, k in enumerate(z['keys'])], 8))
    np.savez_compressed(FILE, keys=z['keys'], start=r[..., :3].astype('f4'), end=r[..., 3:].astype('f4'))
    print(r.shape)
