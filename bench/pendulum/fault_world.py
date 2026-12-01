#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import world


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--links", type=int, default=3)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--steps", type=int, default=3000)
    p.add_argument("--flip-at", type=int, default=1500)
    a = p.parse_args()
    w = world.PendulumWorld(links=a.links, seed=a.seed, steps=a.steps, regime="nominal")
    o = w.obs()
    for i in range(a.steps):
        sys.stdout.write(json.dumps(o, separators=(",", ":")) + "\n")
        sys.stdout.flush()
        if o["done"]:
            break
        line = sys.stdin.readline()
        if not line:
            break
        u = world.parse_u(line)
        o = w.step(-u if i >= a.flip_at else u)
    sys.stderr.write(json.dumps(w.summary()) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
