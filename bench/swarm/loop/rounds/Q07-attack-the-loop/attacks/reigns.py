#!/usr/bin/env python3
"""How often does luck dethrone a champion? 1,000 reigns, up to 100 exams each, noise taken from the shared records.

    reigns.py STATE_DIR        (needs numpy)

Every candidate is worth exactly as much as the champion. Its paired differences are drawn from measured ones, centred per
family. The rule is loop.py's, with the sign flips done in numpy. Guards are left out, which can only make luck look better.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import loop  # noqa: E402

STATE, REIGNS, EXAMS = Path(sys.argv[1]), 1000, 100
rng = np.random.default_rng(7)


def flips_p(d, alpha):
    n, d = max(loop.FLIPS, int(np.ceil(20 / alpha))), d.astype(np.float32)
    target, hits, done, batch = d.sum() - 1e-6, 0, 0, 1000
    while done < n:
        m = min(batch, n - done)
        signs = np.unpackbits(rng.integers(0, 256, (m, (len(d) + 7) // 8), dtype=np.uint8), axis=1, count=len(d))
        hits += int((2 * (signs.astype(np.float32) @ d) - d.sum() >= target).sum())
        done, batch = done + m, 50_000
        if hits > 3 * alpha * done + 15:    # already hopeless
            return 1.0
    return (hits + 1) / (n + 1)


def reign(draw, families, per_family, min_gain, family_loss):
    """Exam number at which a champion falls to a body that is no better, or 0."""
    for k in range(1, EXAMS + 1):
        d = draw(families, per_family)
        if d.mean() < min_gain or d.mean(1).min() < -family_loss:
            continue
        d, alpha = d.ravel(), loop.exam_alpha(k)
        z = d.sum() / max(1e-12, np.sqrt((d ** 2).sum()))
        if np.exp(-z * z / 2) < alpha * .01 or z < 1:       # z < 1 can't reach p < 0.05; and exp(-z^2/2) bounds p from above
            if z < 1:
                continue
            return k
        if flips_p(d, alpha) <= alpha:
            return k
    return 0


def pools():
    s = lambda p: {(t["family"], t["seed"]): t["score"] for t in p}
    g = STATE / "g1-floor/practice"
    runs = {p.name: json.loads((p / "practice.json").read_text())["trials"] for p in sorted(g.iterdir())}
    champ = s(next(v for k, v in runs.items() if k.endswith("37c10200")))
    for k, v in runs.items():
        if not k.endswith("37c10200"):
            yield "g1-floor", f"g1-floor, practice {k[-8:]}", champ, s(v)
    e = STATE / "robo12/exams/001"
    yield "robo12", "robo12, exam 001", *(s(json.loads((e / f"{w}.json").read_text())) for w in ("champion", "candidate"))


def main():
    part = sys.argv[2] if len(sys.argv) > 2 else ""        # "g1-floor", "robo12" or "skewed": one part at a time
    for track, name, a, b in pools():
        if part not in name:
            continue
        spec = json.loads((STATE / track / "track.json").read_text())
        both = sorted(set(a) & set(b))
        pool = np.array([[b[x] - a[x] for x in both if x[0] == f] for f in spec["families"]])
        pool -= pool.mean(1, keepdims=True)
        draw = lambda f, n: np.stack([rng.choice(row, n) for row in pool])
        for label, gain, loss in (("whole rule", spec["min_gain"], spec["family_loss"]), ("sign flips alone", -9, 9)):
            fell = [reign(draw, len(pool), spec["trials_per_family"], gain, loss) for _ in range(REIGNS)]
            print(f"{name:32} sd {pool.std():.3f}  {label:16} luck wins {sum(map(bool, fell)) / REIGNS:6.1%} of reigns")
    for q in (.01, .02, .05) if part in "skewed" else ():               # a little better almost always, a total loss of the trial now and then
        good = q * .87 / (1 - q)
        draw = lambda f, n: np.where(rng.random((f, n)) < q, -.87, good + rng.normal(0, .005, (f, n)))
        fell = np.array([reign(draw, 5, 12, .01 if good >= .01 else 0, .02) for _ in range(REIGNS)])
        print(f"skewed: +{good:.3f} usually, -0.87 in {q:.0%} of trials, mean gain 0: wins by exam 1 "
              f"{np.mean(fell == 1):.1%}, within 5 {np.mean((fell > 0) & (fell <= 5)):.1%}, within 100 {np.mean(fell > 0):.1%}")


if __name__ == "__main__":
    main()
