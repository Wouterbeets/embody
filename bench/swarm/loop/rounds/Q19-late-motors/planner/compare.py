"""The planner with and without the part, on the same trials: compare.py [PER_FAMILY] [BODY.json]

without: predicts over a fixed guess (5 ms old, 5 ms motors). with: predicts over what it measures. told: is given the true delay, the most a
perfect ear could bring. Works on a scratch copy of Q22's tools; the folders of the round stay as they are.
"""
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import add  # noqa: E402

ROUNDS = HERE.parents[1]
scratch = Path(tempfile.mkdtemp()) / "rounds/scratch/tools"
shutil.copytree(ROUNDS / "Q22-tune-the-thinker/tools", scratch, ignore=shutil.ignore_patterns("__pycache__"))
(scratch.parents[2] / "kit").symlink_to(ROUNDS.parent / "kit")
add.add(scratch)
c = (scratch / "fast.c").read_text()
assert c.count("o[9] = b.slip;") == 1
(scratch / "fast.c").write_text(c.replace("o[9] = b.slip;", "o[9] = b.ear.age * 2 + b.ear.tau;"))             # the trace shows what it believes
f = (scratch / "fast.py").read_text()
(scratch / "fast.py").write_text(f.replace('str(LOOP.parents[1] / "robo")', repr(str(ROUNDS.parents[2] / "robo"))))
sys.path.insert(0, str(scratch))
import fast  # noqa: E402

n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
base = fast.load(sys.argv[2] if len(sys.argv) > 2 else ROUNDS / "Q22-tune-the-thinker/found/untuned.json")
trials = [(f, 770000 + 1000 * i + s) for i, f in enumerate(fast.FAMILIES) for s in range(n)]
bodies = []
for m in (0, 1, 2):
    bodies.append(base.copy())
    bodies[-1][fast.NAMES.index("MEASURE")] = m
print(f"{len(trials)} trials each; score, falls per trial, family score/falls. difference: mean over trials and its standard error")
for name, d in (("no delay", (0., 0)), ("drawn, 4 to 16 ms", None), ("10 + 10 ms", (10., 5))):
    r, tr = fast.run(np.array(bodies), trials, 1, trace=True, delays=d)
    print(f"\n{name}")
    for who, x in zip(("without", "with", "told"), r):
        print(f"  {who:8s}{fast.table(x, trials)}")
    gain = r[1][:, 0] - r[0][:, 0]
    true = np.array([m + 2 * k for m, k in ([d] * len(trials) if d else [fast.late.draw(*t) for t in trials])])
    off = [np.abs(tr[1][:, s * 10, 9] - true) for s in (2, 5, 39)]
    print(f"  difference {gain.mean():+.3f} ± {gain.std() / len(gain) ** .5:.3f}; error of the measured delay after 2, 5, 39 s: " + ", ".join(f"{o.mean():.2f} (worst {o.max():.2f})" for o in off) + " ms", flush=True)
