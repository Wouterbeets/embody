#!/usr/bin/env python3
"""Do two bodies give the same commands? The first one walks, the second sees the same messages and is only compared.

    same.py BODY OTHER CASE SEED        prints the largest difference of any command, and the trial's falls
"""
import importlib
import json
import sys

import faults


def load(folder):
    for k in [k for k, m in sys.modules.items() if (getattr(m, "__file__", None) or "").startswith(faults.str_here)]:
        del sys.modules[k]
    sys.path.insert(0, folder)
    c = importlib.import_module("controller").Controller()
    del sys.modules["controller"]
    sys.path.remove(folder)
    return c


class Two:
    """Stands in for the cage and hands every message to both."""
    cage, worst, at, n = "none", 0., None, 0

    def __init__(self, folder):
        self.a, self.b, self.note = load(sys.argv[1]), load(sys.argv[2]), None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def act(self, s):
        copy = json.loads(json.dumps(s))
        u, v = self.a.act(s), self.b.act(copy)
        d = max(abs(p - q) for p, q in zip(u, v)) if u and v else float(u != v)
        if d > Two.worst:
            Two.worst, Two.at = d, Two.n
        Two.n += 1
        return u


if __name__ == "__main__":
    faults.str_here = str(faults.HERE)
    faults.play.Body = Two
    r = faults.run(sys.argv[1], sys.argv[3], int(sys.argv[4]))
    print(sys.argv[3], sys.argv[4], f"largest difference {Two.worst:.2g} at tick {Two.at}, {Two.n} ticks, score {r['score']}, falls {r['guards']['falls']}")
