#!/usr/bin/env python3
"""Rare disasters against the whole rule: exam, then replay. reigns.py STATE_DIR [REIGNS]     (needs numpy)

A candidate is a little better in every trial (`steady`) and loses everything in a share q of them. A reign is 20 exams of such
candidates, each with its own fresh trials and, if it wins, a replay. Noise is either that of a near-copy (sd 0.005) or drawn from
paired trials in the shared records, centred per family. Guards are left out, so a real exam is at least this strict.

Replays compared: none; 150 trials as now; 300; 150 plus a second sign-flip test at 0.05; and 150 plus a count: no more than one trial
beyond the champion's in which more than half the champion's score is lost.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import loop  # noqa: E402

STATE, N = Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 2000
EXAMS, FLIPS = 20, 90_000                       # alpha of exam 20 is 0.00024: 21 hits
rng = np.random.default_rng(11)
SIGNS = {}


def p_values(d):
    """Sign-flip p for each row, all rows against one set of flips."""
    n = d.shape[1]
    if n not in SIGNS:
        SIGNS[n] = rng.integers(0, 2, (FLIPS, n), dtype=np.int8).astype(np.float32) * 2 - 1
    d, out = d.astype(np.float32), []
    for part in np.array_split(d, max(1, len(d) // 200)):
        out.append(((SIGNS[n] @ part.T) >= part.sum(1) - 1e-5).sum(0) + 1)
    return np.concatenate(out) / (FLIPS + 1)


def means_ok(d, spec):
    return (d.mean((1, 2)) >= spec["min_gain"]) & (d.mean(2).min(1) >= -spec["family_loss"])


def pairs_until_certain(d, spec, champion):
    """How many pairs, played in random order, until no result of the rest can change the verdict."""
    d = d.ravel()[rng.permutation(d.size)]
    left = d.size - np.arange(1, d.size + 1)
    need, so_far = spec["min_gain"] * d.size, np.cumsum(d)
    lost = so_far + left * (1 - champion) < need            # even perfect scores from here on aren't enough
    return int(np.argmax(lost)) + 1 if lost.any() else d.size


REPLAYS = ("none", "150", "300", "150 + test", "150 + count")


def reign(spec, make, champion):
    """First exam at which each of N champions falls, per kind of replay; 0 for never. And the pairs an early stop would need."""
    F, n = len(spec["families"]), spec["trials_per_family"]
    fell, used = {r: np.zeros(N, int) for r in REPLAYS}, []
    for k in range(1, EXAMS + 1):
        d = make((N, F, n))
        won = np.flatnonzero(means_ok(d, spec))
        if len(won):
            won = won[p_values(d[won].reshape(len(won), -1)) <= loop.exam_alpha(k)]
        if not len(won):
            continue
        more = make((len(won), F, 2 * (150 // F)))
        half = more[:, :, :150 // F]
        ok = means_ok(half, spec)
        disasters = (half < -champion / 2).sum((1, 2)) - (half > champion / 2).sum((1, 2))
        passed = {"none": np.ones(len(won), bool), "150": ok, "300": means_ok(more, spec), "150 + count": ok & (disasters <= 1),
                  "150 + test": ok & (p_values(half.reshape(len(won), -1)) <= .05)}
        for r in REPLAYS:
            new = won[passed[r]]
            fell[r][new[fell[r][new] == 0]] = k
        used += [pairs_until_certain(x, spec, champion) for x in half[~ok][:50]]
    return fell, used


def scores(path):
    got = json.loads(Path(path).read_text())
    return {(t["family"], t["seed"]): t["score"] for t in (got["trials"] if isinstance(got, dict) else got)}


def noise(track, a, b, families):
    """Paired differences of two records on the same trials, centred per family."""
    a, b = (scores(next(iter(sorted(STATE.glob(f"{track}/{x}"))))) for x in (a, b))
    both = sorted(set(a) & set(b))
    pool = [np.array([b[k] - a[k] for k in both if k[0] == f]) for f in families]
    return np.stack([x - x.mean() for x in pool]), float(np.mean([a[k] for k in both]))


def main():
    only = sys.argv[3] if len(sys.argv) > 3 else ""
    for track, a, b in (("g1-floor", "practice/*-114245-*/practice.json", "practice/*-123154-*/practice.json"),
                        ("robo12-v2", "exams/001/champion.json", "exams/001/candidate.json")):
        if only not in track:
            continue
        spec = json.loads((STATE / track / "track.json").read_text())
        pool, champion = noise(track, a, b, spec["families"])
        print(f"\n{track}: champion {champion:.3f}, {pool.size} measured pairs with sd {pool.std():.3f}, minimum gain {spec['min_gain']}")
        print(f"{'noise':9}{'steady':>8}{'disaster':>9}{'net':>8} | crown within 1 / 5 / 20 exams, in % of {N} reigns: " + " | ".join(REPLAYS) + " | pairs until a failed replay is certain")
        for kind in ("near-copy", "measured"):
            for steady, q in [(m * spec["min_gain"], q) for q in (.005, .01, .02, .05) for m in (1.5, 3)] + [(m * spec["min_gain"], 0) for m in (0, 1, 1.5, 2, 3, 5)]:
                def make(shape):
                    base = rng.normal(0, .005, shape) if kind == "near-copy" else \
                        np.stack([rng.choice(row, (shape[0], shape[2])) for row in pool], 1)
                    return np.where(rng.random(shape) < q, -champion, base + steady).clip(-1, 1 if kind == "measured" else 1 - champion)
                fell, used = reign(spec, make, champion)
                cells = (" / ".join(f"{100 * np.mean((fell[r] > 0) & (fell[r] <= e)):3.0f}" for e in (1, 5, 20)) for r in REPLAYS)
                print(f"{kind:9}{steady:8.3f}{q:9.1%}{steady * (1 - q) - champion * q:+8.3f} | " + " | ".join(cells) + (f" | {np.mean(used):.0f}" if used else " | -"), flush=True)


if __name__ == "__main__":
    main()
