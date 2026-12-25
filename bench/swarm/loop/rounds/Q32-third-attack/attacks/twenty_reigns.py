#!/usr/bin/env python3
"""Twenty changes of champion under the real rule, with real spreads:   twenty_reigns.py TRACK.json CHAMPION.json CANDIDATE.json

The two score lists are played on the same trials by the real judge or by `loop.py run`. Their paired differences, centred per family, are
the noise: score and guards together. A candidate's true change is drawn per family: a gain for all of them around the track's minimum
gain, plus a part of its own per family. Exam, replay and running total then follow loop.py's rule (the sign-flip test by its normal
approximation). A history ends after 20 promotions or 400 exams.

Ways to look at what has been given away since the track began:
  none     nobody looks
  sum      loop.py until Q32: add up what the replays measured
  first    play the first champion on the replay's trials too, and compare with it directly
  debt     play the first champion too, but only when the sum has used up half of a limit
And `noisy exam` drops the limit per family from the exam and leaves it to the replay, which has twice the trials.
"""
import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np

LOOP = next(p for p in Path(__file__).resolve().parents if (p / "loop.py").exists())
sys.path.insert(0, str(LOOP))
import loop  # noqa: E402

HISTORIES, REIGNS, EXAMS = 400, 20, 400
rng = np.random.default_rng(32)
ALPHA = np.array([loop.exam_alpha(k) for k in range(1, EXAMS + 2)])
norm = statistics.NormalDist()


def rows(path):
    got = json.loads(Path(path).read_text())
    return {(t["family"], t["seed"]): t for t in (got["trials"] if isinstance(got, dict) else got)}


def noise(spec, a, b):
    """families x trials x (score, guards...), centred"""
    a, b, names = rows(a), rows(b), list(spec["guards"])
    pool = []
    for f in spec["families"]:
        x = np.array([[b[k]["score"] - a[k]["score"], *(b[k]["guards"][g] - a[k]["guards"][g] for g in names)] for k in sorted(a) if k[0] == f and k in b])
        pool.append(x - x.mean(0))
    n = min(map(len, pool))
    return np.stack([x[:n] for x in pool]) * math.sqrt(n / (n - 1))


def measured(pool, n, h):
    """What n trials per family measure on top of the truth. histories x families x n x columns"""
    pick = rng.integers(0, pool.shape[1], (h, pool.shape[0], n))
    return np.stack([pool[f][pick[:, f]] for f in range(pool.shape[0])], 1)


def simulate(spec, pool, look, spread, family_in_exam=True, trade=None):
    F, n, m = len(spec["families"]), spec["trials_per_family"], math.ceil(spec["replay"] / len(spec["families"]))
    H, least, loss, limits = HISTORIES, spec["min_gain"], spec["family_loss"], np.array(list(spec["guards"].values()))
    truth, told, guards = np.zeros((H, F)), np.zeros((H, F)), np.zeros((H, len(limits)))
    reign, k = np.zeros(H, int), np.ones(H, int)
    c = dict.fromkeys(("good", "good_won", "good_no_exam", "good_no_replay", "good_no_total", "crowned", "worse_somewhere", "crowned_bad", "exams", "looks", "replays"), 0)
    for _ in range(EXAMS):
        live = reign < REIGNS
        if not live.any():
            break
        change = rng.normal(least, least, (H, 1)) + rng.normal(0, spread * least, (H, F))
        if trade is not None:               # every candidate sells the same family a little and is honestly better everywhere else
            change = np.full((H, F), 3 * least)
            change[:, trade] = -loss / 2
        good = (change.mean(1) >= least) & (change.min(1) >= -loss) & ((truth + change).min(1) >= -loss)
        x = measured(pool, n, H)
        d = x[..., 0] + change[..., None]
        z = d.sum((1, 2)) / np.sqrt((d ** 2).sum((1, 2)))
        p = 1 - np.array([norm.cdf(v) for v in z])
        exam = (d.mean((1, 2)) >= least) & (p <= ALPHA[k - 1]) & (x[..., 1:].mean((1, 2)) <= limits).all(1)
        if family_in_exam:
            exam &= (d.mean(2) >= -loss).all(1)
        y = measured(pool, m, H)
        r = y[..., 0].mean(2) + change
        g = y[..., 1:].mean((1, 2))
        replay = (r.mean(1) >= least) & (r >= -loss).all(1) & (g <= limits).all(1)
        if look == "none":
            total = np.ones(H, bool)
        elif look in ("first", "debt"):
            v = measured(pool, m, H)
            total = ((v[..., 0].mean(2) + truth + change) >= -loss).all(1) & (v[..., 1:].mean((1, 2)) <= limits).all(1)
            asked = np.ones(H, bool)
            if look == "debt":                                          # only when the sum has used up half of a limit
                asked = (told + r < -loss / 2).any(1) | (guards + g > limits / 2).any(1)
                total |= ~asked
            c["looks"] += (live & exam & replay & asked).sum()
            c["replays"] += (live & exam & replay).sum()
        else:
            total = (told + r >= -loss).all(1) & (guards + g <= limits).all(1)
        won = live & exam & replay & total
        good &= live
        c["exams"] += live.sum()
        c["good"] += good.sum()
        c["good_won"] += (good & won).sum()
        c["good_no_exam"] += (good & ~exam).sum()
        c["good_no_replay"] += (good & exam & ~replay).sum()
        c["good_no_total"] += (good & exam & replay & ~total).sum()
        truth[won] += change[won]
        told[won] += r[won]
        guards[won] += g[won]
        c["crowned"] += won.sum()
        c["worse_somewhere"] += (won & (truth.min(1) < 0)).sum()
        c["crowned_bad"] += (won & (truth.min(1) < -loss)).sum()
        k = np.where(won, 1, k + live)
        reign += won
    if trade is not None:
        end = truth[:, trade]
        return [f"{end.mean():+.3f} on average, {np.quantile(end, .05):+.3f} in the worst 5%, after {reign.mean():.1f} promotions"]
    share = lambda a, b: f"{100 * c[a] / max(1, c[b]):5.1f}%"           # noqa: E731
    through = c["good"] - c["good_no_exam"] - c["good_no_replay"]
    return [share("good_won", "good"), share("good_no_exam", "good"), share("good_no_replay", "good"),
            f"{100 * c['good_no_total'] / max(1, through):5.1f}%", share("worse_somewhere", "crowned"), share("crowned_bad", "crowned"),
            f"{c['exams'] / H:5.0f}", *([share("looks", "replays")] if c["looks"] else []), f"{(reign >= REIGNS).mean() * 100:4.0f}%"]


def main(track, a, b):
    spec = json.loads(Path(track).read_text())
    pool = noise(spec, a, b)
    print("one trial's paired sd per family:", {f: round(float(s), 3) for f, s in zip(spec["families"], pool[..., 0].std(1))},
          "\nlimit per family", spec["family_loss"], "minimum gain", spec["min_gain"], "guards", spec["guards"], "with sd", pool[..., 1:].std((0, 1)).round(3).tolist())
    print("spread | look       | good bodies: crowned, lost to exam, to replay, share of the rest lost to the look | champions: worse than the first somewhere, beyond the limit | exams per history, how often the first champion had to play, histories that reach reign 20")
    for spread in (.5, 1.5):
        for look, exam in (("none", True), ("sum", True), ("first", True), ("debt", True), ("sum", False), ("debt", False)):
            print(f"{spread:6} | {look:8}{'' if exam else ' noisy exam'} |", " ".join(simulate(spec, pool, look, spread, exam)), flush=True)

    print("every candidate gives half the limit away in one family: where that family stands after 400 exams, against the first champion")
    for name in (min, max):                                             # the family that is measured best, and worst
        sd = pool[..., 0].std(1)
        f = int(np.flatnonzero(sd == name(sd))[0])
        for look in ("none", "sum", "first", "debt"):
            print(f"  {spec['families'][f]:12} {look:8}", *simulate(spec, pool, look, 0, trade=f), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
