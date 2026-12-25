"""Record the robot 0.1 to 0.5 s after its jumps land, and at full speed in the 100 m: starts for the skill that catches it (pace.py)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "kit")]
import numpy as np

import field
import sprint
from ppo import Policy


def main(count=64, steps=500):
    rows = []
    for cls, net in (("StandLong", "standing.npz"), ("RunLong", "running.npz"), ("High", "high.npz")):
        if not (HERE / net).exists():
            continue
        e, pi = getattr(field, cls)(count, 5), Policy(HERE / net)
        if cls == "StandLong":
            type(e).CROUCHED = 0
        for _ in range(steps):
            e.step(pi(e.obs()))
            _, done, _ = e.reward()
            flat = e.fallen()
            for i in range(count):
                if e.landed[i] and 5 <= e.since[i] <= 25 and e.since[i] % 5 == 0 and not flat[i] and e.qpos[i, 2] > 0.5:
                    rows.append((e.qpos[i].copy(), e.qvel[i].copy(), e.last[i].copy(), e.phase[i], e.rate[i]))
                if done[i] or e.t[i] >= e.HORIZON:
                    e.reset(i)
        print(cls, len(rows), flush=True)
    sprint.Train.HARDEN, sprint.Train.SPEED = 0, 1.5
    e, pi = sprint.Train(count, 6), Policy(HERE / "dash.npz")
    for t in range(500):
        e.step(pi(e.obs()))
        for i in range(count):
            if e.fallen()[i]:
                e.reset(i)
            elif t % 20 == i % 20 and e.qvel[i, 0] > 6:
                rows.append((e.qpos[i].copy(), e.qvel[i].copy(), e.last[i].copy(), e.phase[i], e.rate[i]))
    print("dash", len(rows), flush=True)
    np.savez_compressed(HERE / "landings.npz", **{k: np.array([r[j] for r in rows], np.float32) for j, k in enumerate(("qpos", "qvel", "last", "phase", "rate"))})


if __name__ == "__main__":
    main()
