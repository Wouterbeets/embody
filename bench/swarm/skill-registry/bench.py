"""Try a downloaded skill on the bench before it may touch the robot: `python bench.py FOLDER NAME`, run in a jail without network.

The skill drives an imagined body for half a second, from a standing or a lying pose. It passes if it always answers with 29 finite
joint targets inside the joint limits, and in time."""
import json
import sys
import time
from pathlib import Path

import numpy as np

from lean import TICK, Body, load

here, name = Path(sys.argv[1]), sys.argv[2]
b = Body(0)
b.start = b.r.pos[0, :2].copy()
if json.loads(sys.argv[3])["up"] is False:
    b.d.qpos[2], b.d.qpos[3:7] = 0.2, [0.7071, 0, -0.7071, 0]
    b.look()
sk, spent = load(here, name).Skill(here, b), []
sk.begin()
for _ in range(25):
    t0 = time.perf_counter()
    q = np.asarray(sk.act(), float)
    spent.append(time.perf_counter() - t0)
    if q.size != 29 or not np.isfinite(q).all():
        sys.exit(f"bench: answered {q.shape} values, finite: {bool(np.isfinite(q).all())}")
    q = q.reshape(1, 29)
    if (q < b.r.lo - 1e-6).any() or (q > b.r.hi + 1e-6).any():
        sys.exit("bench: asks for joint angles outside the limits")
    b.step(q)
    sk.after()
if np.median(spent) > TICK:
    sys.exit(f"bench: needs {1e3 * np.median(spent):.0f} ms per decision, the body allows {1e3 * TICK:.0f}")
print("ok")
