"""Paired bootstrap summaries from results/*.json."""
import json, random, statistics as st, sys
from pathlib import Path
R = Path(__file__).parent / "results"
def load(f): return json.loads((R / f).read_text())["runs"]
def ci(d):
    rng = random.Random(1); n = len(d)
    b = sorted(sum(rng.choices(d, k=n)) / n for _ in range(10000))
    return f"{st.mean(d):+.2f} [{b[250]:+.2f}, {b[9749]:+.2f}] wins {sum(x < 0 for x in d)}/{n}"
pub = {(r["arm"], r["seed"]): r["loss"] for r in json.loads(Path("/home/user/sci/bench/field/fresh.json").read_text())["runs"]}
print("field, loss difference (negative = better); published arms paired by seed")
for f in ("base", "fade", "also", "fade-also"):
    runs = load(f"field_eval_{f}.json")
    for n in dict.fromkeys(r["reflex"] for r in runs):
        rs = [r for r in runs if r["reflex"] == n]
        assert all(r["adaptive"] == pub["adaptive", r["seed"]] and r["previous_left"] == pub["previous_left", r["seed"]] for r in rs)
        d = lambda a: [r["loss"] - pub[a, r["seed"]] for r in rs]
        print(f"{f:10s}{n:12s}{st.mean(r['loss'] for r in rs):7.2f} worst {max(r['loss'] for r in rs)} miss {st.mean(r['misses'] for r in rs):.1f} fa {st.mean(r['false_alarms'] for r in rs):.1f} | vs prev-left {ci(d('previous_left'))} | vs adaptive {ci(d('adaptive'))} | vs evolve {ci(d('evolve'))}")
x = {(r["reflex"], r["seed"]): r for r in load("evo_extra_unpublished_seeds.json")}
S = sorted({s for _, s in x})
d = lambda i, a, b: [100 * (b_["overall"]["score"] - a_["overall"]["score"] if i is None else b_["phases"][i]["score"] - a_["phases"][i]["score"])
     for s in S for a_, b_ in [(x[a, s], x[b, s])]]
for i in (None, 2, 3):
    print("evo_slot 401-430, points, cold swap minus snapshot (negative = cold better), phase", i, ci(d(i, "alarm_cold", "alarm_snapshot")).replace("+", "~").replace("~", "+"))
live = json.loads(Path("/home/user/sci/bench/evo_slot/live.json").read_text())["runs"]
for arm, n in (("evo_only", "off"), ("dual_stack", "alarm_snapshot"), ("dual_stack", "bet_snapshot")):
    same = [[p["misses"] for p in r["phases"]] == [p["misses"] for p in q["phases"]] for r in live if r["arm"] == arm
            for q in load("evo_eval_base.json") if q["reflex"] == n and q["seed"] == r["seed"]]
    print("exact per-phase miss counts vs published", arm, n, same)
