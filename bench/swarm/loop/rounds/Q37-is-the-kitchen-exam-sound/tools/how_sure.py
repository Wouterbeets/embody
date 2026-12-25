#!/usr/bin/env python3
"""How often does the loop's rule crown a body that is no better, and how much better must one be to win?

    how_sure.py PAIRS.json [HISTORIES]      PAIRS.json: [[family, first play, second play], ...], a play being [seconds held or null, falls, invalid]

Each scene gets its own chance of being held, from the Beta distribution with the family's share of held trials and its share of pairs that
came out differently. Seconds and guards are drawn from the family's own plays. The verdict is loop.decide(), as the judge runs it, for the
exam (30 trials a family) and for the replay of a winner on fresh trials. A better body rescues a share of the trials it would have missed.
"""
import json
import random
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

LOOP = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(LOOP), str(LOOP / "kit/kitchen")]
import loop
import play

SPEC = json.loads((LOOP / "kit/kitchen/track.json").read_text())
N = SPEC["trials_per_family"]
loop.FLIPS = 2000       # ten times fewer than the judge: p moves by 0.005 at 0.05


def learn(pairs):
    fams = {}
    for f in SPEC["families"]:
        mine = [(a, b) for g, a, b in pairs if g == f]
        plays = [p for ab in mine for p in ab]
        mean = min(max(sum(p[0] is not None for p in plays) / len(plays), .03), .97)
        flip = (sum((a[0] is None) != (b[0] is None) for a, b in mine) + .5) / (len(mine) + 1)       # never quite zero
        share = min(max(flip / (2 * mean * (1 - mean)), .02), .98)
        k = share / (1 - share)
        fams[f] = {"a": mean * k, "b": (1 - mean) * k, "held": [p for p in plays if p[0] is not None] or [[60., 0, 0]],
                   "missed": [p for p in plays if p[0] is None] or [[None, 0, 0]], "pairs": len(mine), "mean": mean, "flip": flip}
    return fams


def one_play(r, fam, p, extra, f, s):
    held = r.random() < p or r.random() < extra
    at, falls, invalid = r.choice(fam["held" if held else "missed"])
    return {"family": f, "seed": s, "score": play.score_of(at, play.CAP_S), "guards": {"falls": falls, "invalid": invalid}}


def round_of(r, fams, extra, n):
    a, b = [], []
    for f, fam in fams.items():
        for s in range(n):
            p = r.betavariate(fam["a"], fam["b"])
            a.append(one_play(r, fam, p, 0., f, s))
            b.append(one_play(r, fam, p, extra[f], f, s))
    return a, b


def history(job):
    fams, extra, k, seed = job
    r = random.Random(seed)
    exam = loop.decide(SPEC, *round_of(r, fams, extra, N), k, seed)
    if not exam["promote"]:
        return 0, 0, exam["gain"], [w.split()[0] for w in exam["against"]]
    n = max(N, -(-loop.REPLAY // len(fams)))
    again = loop.decide(SPEC, *round_of(r, fams, extra, n), None, seed)
    return 1, int(again["promote"]), exam["gain"], []


if __name__ == "__main__":
    fams, H = learn(json.loads(Path(sys.argv[1]).read_text())), int(sys.argv[2]) if len(sys.argv) > 2 else 400
    for f, x in fams.items():
        print(f"{f:18} {x['pairs']:3} pairs, held {x['mean']:.2f}, came out differently {x['flip']:.2f}")
    print(f"\n{'candidate':34}{'exam':>5}{'true gain':>11}{'wins exam':>11}{'and replay':>11}   refused most by")
    room = {f: 1 - x["mean"] for f, x in fams.items()}
    weak = sorted(room, key=room.get)[-2:]
    jobs = [("no better", 0., "all", k) for k in (1, 2, 5)]
    jobs += [("rescues misses everywhere", s, "all", 1) for s in (.1, .2, .3, .4, .5)] + [(f"rescues misses in {' and '.join(w[:12] for w in weak)}", s, "weak", 1) for s in (.2, .3, .4, .5, .7)]
    with ProcessPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 1) as ex:
        for name, share, where, k in jobs:
            extra = {f: share if where == "all" or f in weak else 0. for f in fams}
            got = list(ex.map(history, [(fams, extra, k, 7 * i + k) for i in range(H)], chunksize=20))
            why = defaultdict(int)
            for *_, w in got:
                for x in set(w):
                    why[x] += 1
            top = ", ".join(f"{x} {v / H:.0%}" for x, v in sorted(why.items(), key=lambda t: -t[1])[:3])
            print(f"{name[:26] + (f' {share:.0%}' if share else ''):34}{k:5}{sum(g[2] for g in got) / H:+11.3f}{sum(g[0] for g in got) / H:11.1%}{sum(g[1] for g in got) / H:11.1%}   {top}", flush=True)
