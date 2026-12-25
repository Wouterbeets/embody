"""Try changes one beside the other on the same trials: sweep.py SEARCH.json N NAME=VALUE,... ...   ("-" is the walker as it is; N trials per family)"""
import sys

import numpy as np

import fast


def rows(base, specs):
    P = np.tile(base, (len(specs), 1))
    for p, spec in zip(P, specs):
        for kv in spec.split(",") if spec != "-" else ():
            k, v = kv.split("=")
            p[fast.NAMES.index(k)] = float(v)
    return P


if __name__ == "__main__":
    n, specs = int(sys.argv[2]), sys.argv[3:]
    trials = [(f, 620000 + 100 * j + i) for j, f in enumerate(fast.FAMILIES) for i in range(n)]
    r = fast.run(rows(fast.load(sys.argv[1]), specs), trials, mode=7)
    for spec, x in zip(specs, r):
        d = x[:, 0] - r[0][:, 0]
        print(f"{spec}\n   {d.mean():+.3f} ± {d.std() / len(d) ** .5:.3f}  {fast.table(x, trials)}")
