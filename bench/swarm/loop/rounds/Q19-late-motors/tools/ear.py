"""How well a body measures its own delay: ear.py BODY.json [PER_FAMILY]. Error against the drawn delay, at the end of a trial and after 1, 2 and 4 seconds."""
import sys

import numpy as np

import fast
import look

trials = [(f, 760000 + 1000 * i + s) for i, f in enumerate(fast.FAMILIES) for s in range(int(sys.argv[2]) if len(sys.argv) > 2 else 10)]
true = np.array([m + 2 * k for m, k in (fast.late.draw(*t) for t in trials)])
r, tr = fast.run(look.load(sys.argv[1]), trials, 1, trace=True)
for name, x in [(f"{s} s", tr[0][:, s * 10, 9]) for s in (1, 2, 4)] + [("end", r[0][:, fast.LAG])]:
    print(f"{name:4s} mean error {np.mean(x - true):+.2f} ms, mean absolute {np.abs(x - true).mean():.2f}, worst {np.abs(x - true).max():.2f}, correlation {np.corrcoef(x, true)[0, 1]:.3f}")
