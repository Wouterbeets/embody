"""Round 2: the same encoder, but the ranking also uses what the robot sees where it is going.

    python look.py tune | score

Score of a card = likeness to the request + WEIGHT x likeness to the sight. Tuned on all 128 requests of round 1, scored on
requests2.json. The sights are given as sentences; no camera is involved."""
import json
import sys

import numpy as np

from picker import HERE, Meaning, cards, shortlist

SIGHT = {"ball": "I see a football on the grass in front of a goal.", "track": "I see a straight running lane with a finish line."}
PLACE = {"penalty-kick": "ball", "sprint": "track"}


class Look(Meaning):
    def __init__(self, index):
        super().__init__(index)
        self.sight = {p: self.cards @ v for p, v in zip(SIGHT, self.embed(list(SIGHT.values())))}

    def rank(self, text, place=None, weight=0.0, _seen={}):
        if text not in _seen:
            _seen[text] = self.cards @ self.embed([text])[0]
        s = _seen[text] + (weight * self.sight[place] if place else 0)
        return [(self.names[i], round(float(s[i]), 3)) for i in np.argsort(-s)]


def main():
    index = cards()
    k, first = Look(index), lambda r, rule: (shortlist(k.rank(r["text"], r["place"], rule[0]), index, rule[1:])[0] or ["none"])[0]
    old = [r for r in json.loads((HERE / "requests.json").read_text()) if r["right"] != "get-up"]
    for i, r in enumerate(old):
        r["place"] = PLACE.get(r["right"], ("ball", "track")[i % 2])
    if sys.argv[1] == "tune":
        best = None
        for w in (0, .1, .2, .3, .4, .5, .6, .8, 1.0):
            here = None
            for floor in np.arange(.1, 1.2, .02):
                for margin in (0, .02, .04, .06, .08, .1, .15, .2):
                    n = sum(first(r, (w, floor, margin)) == r["right"] for r in old)
                    if here is None or n > here[0]:
                        here = n, w, round(float(floor), 2), margin
            print(here, "of", len(old))
            best = here if best is None or here[0] > best[0] else best
        (HERE / "rule2.json").write_text(json.dumps(best[1:]) + "\n")
    else:
        new, rule = json.loads((HERE / "requests2.json").read_text()), json.loads((HERE / "rule2.json").read_text())
        blind, out = [0.0, *json.loads((HERE / "rule.json").read_text())["meaning"]], {}
        for name, u in (("request only, round 1's rule", blind), ("request and sight", rule)):
            x = out[name] = [dict(r, picked=first(r, u)) for r in new]
            wrong = [r for r in x if r["picked"] not in (r["right"], "none")]
            print(f"{name}: right {sum(r['picked'] == r['right'] for r in x)} of {len(x)}, unfit installs {len(wrong)}")
            for g in dict.fromkeys((r["right"], r["kind"]) for r in x):
                y = [r for r in x if (r["right"], r["kind"]) == g]
                print("   ", *g, sum(r["picked"] == r["right"] for r in y), "of", len(y), [(r["text"], r["picked"]) for r in y if r["picked"] != r["right"]])
        (HERE / "results/picks-round2.json").write_text(json.dumps(out, indent=0) + "\n")


if __name__ == "__main__":
    main()
