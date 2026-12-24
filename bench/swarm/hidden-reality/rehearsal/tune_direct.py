"""Best step size for `direct` on development realities 0 to 9: 30 tries each, then 32 walks. Tries here are played in-process."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import learn, reality
from sim import Pool, make_trial
from train import score, body
x0, pool = np.load(Path(learn.__file__).parent / "bodies" / "start.npz")["randomised"], Pool()


class Near:
    def __init__(self, k):
        self.w, self.k, self.n = reality.world("dev", k), k, 0

    def tries(self, nets):
        e = [make_trial(f"real:dev:{self.k}:{self.n + i}") for i in range(len(nets))]
        self.n += len(nets)
        return [(log, bool(r.fell)) for r, log in pool.map(lambda n, t: pool.trial(n.struct(), self.w, t, log=True), list(zip(nets, e)))]


ks = range(int(sys.argv[1]), int(sys.argv[2]))
for step, lr in [tuple(map(float, a.split(","))) for a in sys.argv[3:]]:
    rows = []
    for k in ks:
        out, _ = learn.direct(Near(k), x0, k, step, lr)
        a = score(pool, [x0] + list(out.values()), [reality.world("dev", k)] * 32, [make_trial(f"x{i}") for i in range(32)])
        rows.append(a[:, :, 0].mean(1))
    print(step, lr, "start, 3, 10, 30:", np.mean(rows, 0).round(3), flush=True)
