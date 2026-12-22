import numpy as np

FAILURES = ('weak_leg', 'backpack', 'delay', 'sticky_knee', 'tilt')
RANGES = {'weak_leg': (.65, .9), 'backpack': (2., 8.), 'delay': (2, 9), 'sticky_knee': (5., 25.),
          'tilt': (np.radians(1), np.radians(5))}


def handicap(seed):
    rng = np.random.default_rng([seed, 77])
    return {'friction': float(rng.uniform(.4, 1.6)), 'strength': float(rng.uniform(.76, 1.)),
            'pose': float(rng.uniform(0., .16)), 'shove': float(rng.uniform(-77., 77.))}


def units(h):
    return np.array([(h['friction'] - 1) / .17, (h['strength'] - .97) / .03, h['pose'] / .045, h['shove'] / 22])


def exam(i):
    name = FAILURES[i % 5]
    return name, float(np.random.default_rng([i, 78]).uniform(*RANGES[name]))
