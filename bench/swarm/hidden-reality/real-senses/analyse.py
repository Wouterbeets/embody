"""Tables and the pass rule from the runs in a folder.   analyse.py RUNS KIND"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np

RIVALS = ("randomised, longer", "direct 10", "pick 10")


def load(folder, kind):
    runs = {}
    for f in sorted(Path(folder).glob(f"{kind}-*/*.json")):
        r = json.loads(f.read_text())
        runs.setdefault(r["seed"], {})[r["method"]] = r
    return runs


def sign_flip(d):
    """Exact one-sided p: how often random signs give a mean at least this large."""
    d = np.asarray(d)
    m = np.array([np.dot(s, d) for s in itertools.product((1, -1), repeat=len(d))])
    return float((m >= d.sum() - 1e-12).mean())


def main(folder, kind):
    runs = load(folder, kind)
    order = [s for s in runs if {"none", "calibrate", "direct", "pick", "ceiling"} <= set(runs[s])]
    score, fell = {}, {}
    for s in order:
        for r in runs[s].values():
            for n, e in r["exam"].items():
                score.setdefault(n, {})[s], fell.setdefault(n, {})[s] = np.mean(e["score"]), np.mean(e["fell"])
    print(f"{len(order)} complete realities\n\n| Body | Score | Falls |" + "".join(f" {i + 1} |" for i in range(len(order))) + "\n|---|---:|---:|" + "---:|" * len(order))
    full = {n: np.array([v[s] for s in order]) for n, v in score.items() if len(v) == len(order)}
    drop = {n: np.array([fell[n][s] for s in order]) for n in full}
    for n, v in full.items():
        print(f"| {n} | {v.mean():.3f} | {100 * drop[n].mean():.0f}% |" + "".join(f" {x:.2f} |" for x in v))
    ok = True
    for t in (10, 3, 30):
        print(f"\nAt {t} tries, calibrate minus:")
        for rival in (RIVALS[0], f"direct {t}", f"pick {t}"):
            d, f = full[f"calibrate {t}"] - full[rival], drop[f"calibrate {t}"].mean() - drop[rival].mean()
            good = d.mean() >= .03 and sign_flip(d) < .05 and f <= .02
            ok &= good or t != 10
            print(f"  {rival:20s} {d.mean():+.3f} (se {d.std(ddof=1) / len(d) ** .5:.3f}, p {sign_flip(d):.4f}, better in {(d > 0).sum()} of {len(d)}), falls {100 * f:+.0f} points  {'ok' if good else 'not met'}")
        gap = full["ceiling"].mean() - full[RIVALS[0]].mean()
        print(f"  share of the gap to the ceiling closed: {(full[f'calibrate {t}'].mean() - full[RIVALS[0]].mean()) / gap:.0%} of {gap:.3f}")
    print("\nPASS RULE AT 10 TRIES:", "passed" if ok else "not passed")
    print("\nFalls while learning, mean per reality in the first 3, 10, 30 tries:")
    for m in ("calibrate", "windows", "direct", "pick"):
        if all(m in runs[s] for s in order):
            print(f"  {m:10s}", [round(float(np.mean([sum(i <= t for i in runs[s][m]['falls_while_learning']) for s in order])), 1) for t in (3, 10, 30)])
    print("\nBets, before each batch: predicted score and falls against what the robot sensed")
    for b in range(4):
        rows = [runs[s]["calibrate"]["notes"][b] for s in order]
        print(f"  up to try {rows[0]['tries']:2d}: score {np.mean([r['bet_score'] for r in rows]):.2f} -> {np.mean([r['got_score'] for r in rows]):.2f} (mean miss "
              f"{np.mean([abs(r['bet_score'] - r['got_score']) for r in rows]):.2f}), falls {np.mean([r['bet_falls'] for r in rows]):.2f} -> {np.mean([r['got_falls'] for r in rows]):.2f}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
