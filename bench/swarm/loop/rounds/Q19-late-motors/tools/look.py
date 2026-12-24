"""Several bodies in the fast loop: look.py JSON|champion ... [--per N] [--seed0 S] [--delays "2,1 8,4"] [--mode M]"""
import argparse
import json

import numpy as np

import fast


def load(name):
    p = fast.P0.tolist() if name == "champion" else json.load(open(name))["p"]
    return np.array(p + [0.] * (fast.NP - len(p)))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("bodies", nargs="+"), a.add_argument("--per", type=int, default=6), a.add_argument("--seed0", type=int, default=700000)
    a.add_argument("--delays", default=""), a.add_argument("--mode", type=int, default=0)
    a = a.parse_args()
    trials = [(f, a.seed0 + 1000 * i + s) for i, f in enumerate(fast.FAMILIES) for s in range(a.per)]
    for d in a.delays.split() or [None]:
        d = d and (float(d.split(",")[0]), int(d.split(",")[1]))
        for name, r in zip(a.bodies, fast.run([load(b) for b in a.bodies], trials, a.mode, delays=d)):
            print(f"{name.split('/')[-1]:18s} {'drawn' if d is None else f'{d[0]:g}+{2 * d[1]} ms':9s} {fast.table(r, trials)}", flush=True)
