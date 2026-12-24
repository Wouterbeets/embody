"""Starting bodies on 24 development realities, 16 walks each."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import learn, reality
from sim import Pool, make_trial
from train import score
z, pool = np.load(Path(learn.__file__).parent / "bodies" / "start.npz"), Pool()
xs = [np.zeros(116), z["randomised"], z["longer"]]
tot = []
for k in range(24):
    a = score(pool, xs, [reality.world("dev", k)] * 16, [make_trial(f"x{i}") for i in range(16)]).mean(1)
    tot.append(a)
    print(k, reality.draw("dev", k)["quirks"], "score", a[:, 0].round(2), "falls", a[:, 1].round(2), flush=True)
print("mean", np.mean(tot, 0).round(3))
