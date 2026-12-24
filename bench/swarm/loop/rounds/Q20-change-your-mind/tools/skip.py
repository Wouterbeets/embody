#!/usr/bin/env python3
"""The skipping way, worked out from single-task trials. skip.py FIRST_GLOB SECOND_GLOB
A visit leaves its task when the same motion has failed twice, does the other tasks, and comes back for a fresh start.
FIRST is one round of trials (is the task done before that moment, and when is it?); SECOND is another round of the same scenes and stands in for the fresh start."""
import glob, json, sys
from collections import Counter

from attempts import attempts


def load(pattern):
    out = {}
    for f in glob.glob(pattern):
        held = json.load(open(f))["held_s"]
        n, leave = Counter(), None
        for a in attempts(f[:-4] + "tgz")[1]:
            if not a["kept"]:
                n[a["id"]] += 1
                if n[a["id"]] == 2 and leave is None:
                    leave = a["end"] / 500
        out[f.split("/")[-1].split("-", 1)[1].rsplit("-", 1)[0]] = held, leave
    return out


a, b = load(sys.argv[1]), load(sys.argv[2])
both = sorted(a.keys() & b.keys())
first, back, saved = 0, 0, []
for k in both:
    held, leave = a[k]
    if held and (leave is None or held <= leave):
        first += 1
        print(k, "done before leaving")
        continue
    again = b[k][0]
    back += bool(again)
    if leave:
        saved.append(150 - leave)
    print(k, f"left at {leave or 150:.0f} s, second visit", f"held {again:.0f} s" if again else "stuck again")
print(f"{first} done before leaving, {back} on the second visit, of {len(both)}; leaving gives back {sum(saved) / max(1, len(saved)):.0f} of 150 s on average")
