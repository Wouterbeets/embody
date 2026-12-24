"""Lay the fast loop beside a practice run of the real kit: check.py PRACTICE.json BODY.json|champion [trials per family]"""
import json
import sys
import time

import fast
import look

want = {(t["family"], t["seed"]): t for t in json.load(open(sys.argv[1]))["trials"]}
trials = [t for t in fast.standard(int(sys.argv[3]) if len(sys.argv) > 3 else 20) if t in want]
start = time.time()
got = fast.run(look.load(sys.argv[2]), trials)[0]
print(f"{len(trials)} trials, {len(trials) / (time.time() - start) * 60:.0f} per minute")
exact = 0
for t, r in zip(trials, got):
    w = want[t]
    same = abs(r[fast.SCORE] - w["score"]) < 2e-4 and r[fast.FALLS] == w["guards"]["falls"]
    exact += same
    if not same:
        print(f"{t[0]:13s} {t[1]}  kit {w['score']:.4f}/{w['guards']['falls']:.0f}  fast {r[fast.SCORE]:.4f}/{r[fast.FALLS]:.0f}")
print(f"{exact} of {len(trials)} trials equal to 2e-4 with the same falls")
print("fast", fast.table(got, trials))
print("kit  mean", sum(want[t]["score"] for t in trials) / len(trials), "falls", sum(want[t]["guards"]["falls"] for t in trials) / len(trials))
