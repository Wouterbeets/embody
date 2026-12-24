"""Run the scored blocks of PLAN.md:  python score.py picks|outings|bets|shoved   (broken.py, disturb.py and cost.py do the others)"""
import json
import sys

from lean import HERE
from outing import many

ROWS = [r for r in json.loads((HERE / "requests.json").read_text()) if r["split"] == "test"]
PLACE = {"penalty-kick": "ball", "sprint": "track"}


def jobs(what):
    ask = [r for r in ROWS if r["right"] in PLACE]
    out, seed = [], 10000
    if what == "outings":
        for r, n in [(r, 5) for r in ask] + [(r, 1) for r in ROWS if r["right"] == "none"]:
            for _ in range(n):
                out += [(seed, dict(request=r["text"], place=PLACE.get(r["right"], "ball"), arm=a, tag=r["right"])) for a in ("lean", "full")]
                seed += 1
    if what == "bets":
        out = [(11000 + 2 * i + k, dict(request=r["text"], place=PLACE[r["right"]], arm="bets", tag=r["right"])) for i, r in enumerate(ask) for k in (0, 1)]
    if what == "shoved":
        out = [(12000 + i, dict(request="Can you score a goal for me?", arm=a, shove=True, tag="penalty-kick")) for i in range(30) for a in ("lean", "full")]
    return out


def show(rows):
    for arm in dict.fromkeys(r["arm"] for r in rows):
        for tag in dict.fromkeys(r["tag"] for r in rows):
            x = [r for r in rows if r["arm"] == arm and r["tag"] == tag]
            if not x:
                continue
            played = [r for r in x if r["tries"]]
            good = sum(tag in r["removed"] for r in x)
            print(f"{arm:5s} {tag:13s} asked-for thing done {sum(r['asked'] for r in x)} of {len(x)} | first try {sum(r['first_try'] and r['asked'] for r in x)}, played something {len(played)}"
                  f" | good skill taken out {good} | falls {sum(r['falls'] for r in x)} | on feet at the end {sum(r['up'] for r in x)} | waited on arrival {sum(r['waited_s'] for r in x) / len(x):.2f} s"
                  f" | on the floor {sum(r['lying_s'] for r in x) / len(x):.1f} s | installed {sum(len(r['installed']) for r in x)}")


if __name__ == "__main__":
    what = sys.argv[1]
    show(many(jobs(what), HERE / f"results/{what}.jsonl"))
