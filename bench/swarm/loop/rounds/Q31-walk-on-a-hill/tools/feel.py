"""How well the body feels the slope: error in degrees against the floor itself, over 0.7 m around the robot.  feel.py SEARCH.json NAME=VALUE ..."""
import sys

import numpy as np

import fast

TRIALS = [(f, 610000 + 100 * j + i) for j, f in enumerate(fast.FAMILIES) for i in range(5)]


def error(p, trials=TRIALS):
    r, tr = fast.run(p, trials, mode=7, trace=True)
    out = []
    for t, x in zip(trials, tr[0]):
        g = fast.floor(t[1])[0]
        for a in x[60:]:
            if a[10] or a[2] == 0:
                continue
            h = .35
            true = [(g.at(a[0] + h, a[1]) - g.at(a[0] - h, a[1])) / (2 * h), (g.at(a[0], a[1] + h) - g.at(a[0], a[1] - h)) / (2 * h)]
            out.append((true[0], true[1], a[8], a[9]))
    o = np.array(out)
    deg = np.degrees(np.arctan(o))
    miss, size = np.hypot(*(deg[:, :2] - deg[:, 2:]).T), np.hypot(*deg[:, :2].T)
    return r[0], miss, size


if __name__ == "__main__":
    base = fast.load(sys.argv[1])
    for spec in sys.argv[2:]:
        p = base.copy()
        for kv in spec.split(","):
            k, v = kv.split("=")
            p[fast.NAMES.index(k)] = float(v)
        r, miss, size = error(p)
        print(f"{spec}: error {miss.mean():.2f} deg, 9 in 10 below {np.percentile(miss, 90):.2f}; the ground itself {size.mean():.2f}; where steeper than 3 deg: {miss[size > 3].mean():.2f} of {size[size > 3].mean():.2f} | score {r[:, 0].mean():.3f}", flush=True)
