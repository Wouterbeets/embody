"""What every method starts from, made without any reality: randomised practice, the same for longer, and a library of 8 bodies.

    prepare.py [GENERATIONS] [START.npy]
"""
import sys
from pathlib import Path

import numpy as np

import beliefs
from sim import Pool
from train import SIGMA, practise

HERE = Path(__file__).resolve().parent


def main(generations=100, x=None):
    pool, x = Pool(), np.zeros(len(SIGMA)) if x is None else x
    some = lambda r: beliefs.world(beliefs.guess(r))
    randomised = practise(pool, x, some, generations, 500, pairs=32, say=10)
    longer = practise(pool, randomised, some, 32, 501, say=8)   # the practice that calibration and the ceiling get on top
    library = []
    for i in range(8):
        w = beliefs.world(beliefs.guess(np.random.default_rng([3, i])))
        library.append(practise(pool, randomised, lambda r: w, 8, 510 + i, say=8))
        (HERE / "bodies").mkdir(exist_ok=True)
        np.savez(HERE / "bodies" / "start.npz", randomised=randomised, longer=longer, library=np.array(library))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100, np.load(sys.argv[2]) if len(sys.argv) > 2 else None)
