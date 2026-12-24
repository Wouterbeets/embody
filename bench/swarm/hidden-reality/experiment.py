"""Every method on one hidden reality, then an examiner's score for every body.

    experiment.py KIND SEED OUT [METHODS]        KIND: dev or final. Finished methods are read back from OUT, so a stopped run goes on.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

import learn
import reality
from sim import Pool, make_trial
from train import practise, score

HERE = Path(__file__).resolve().parent
EXAM, CEILING_GENERATIONS = 48, 32
METHODS = ("none", "calibrate", "direct", "pick", "ceiling")


def main(kind, seed, out, methods=METHODS):
    out = Path(out) / f"{kind}-{seed}"
    out.mkdir(parents=True, exist_ok=True)
    start = np.load(HERE / "bodies" / "start.npz")               # made before any reality was met
    pool, w = Pool(), reality.world(kind, seed)                  # w is the examiner's: only `ceiling` may practise in it
    for method in methods:
        f, t0 = out / f"{method}.json", time.time()
        if f.exists():
            continue
        x0, notes = start["randomised"], None
        if method == "none":
            bodies = {"untouched": np.zeros_like(x0), "randomised": x0, "randomised, longer": start["longer"]}
        elif method == "ceiling":
            bodies = {"ceiling": practise(pool, x0, lambda r: w, CEILING_GENERATIONS, seed)}
        else:
            real = reality.Reality(kind, seed, learn.CHECK[-1])
            got, notes = {"calibrate": lambda: learn.calibrated(pool, real, x0, seed),
                          "windows": lambda: learn.calibrated(pool, real, x0, seed, whole=False), "direct": lambda: learn.direct(real, x0, seed),
                          "pick": lambda: learn.pick(real, start["library"], seed)}[method]()
            real.close()
            bodies = {f"{method} {n}": x for n, x in got.items()}
        a = score(pool, list(bodies.values()), [w] * EXAM, [make_trial(f"exam:{kind}:{seed}:{i}") for i in range(EXAM)])
        falls = real.falls if method in ("calibrate", "windows", "direct", "pick") else None
        f.write_text(json.dumps(dict(kind=kind, seed=seed, method=method, seconds=round(time.time() - t0), falls_while_learning=falls, notes=notes, exam={
            n: dict(score=a[i, :, 0].round(4).tolist(), fell=a[i, :, 1].astype(int).tolist()) for i, n in enumerate(bodies)})))
        np.savez(out / f"{method}.npz", **{n.replace(" ", "_"): x for n, x in bodies.items()})
        print(kind, seed, method, {n: (round(float(a[i, :, 0].mean()), 3), round(float(a[i, :, 1].mean()), 2)) for i, n in enumerate(bodies)},
              "falls while learning", falls, f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4].split(",") if len(sys.argv) > 4 else METHODS)
