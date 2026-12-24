#!/usr/bin/env python3
"""Paired contrasts between evaluated arms, and why bets missed (calibration seeds). diagnose.py TREES"""
import json
import sys
from collections import Counter

import run_bench as rb
from evaluate import boot
from run_bench import HERE

L = lambda n: {r["seed"]: r["U"] for r in json.load(open(HERE / "results" / f"{n}.json"))["runs"]}
P = lambda f, a: {r["seed"]: r["score"]["25"]["U"] for r in json.load(open(f"/home/user/sci/bench/causality_ablation/{f}.json"))["runs"] if r["arm"] == a}
out = {}


def pair(name, x, y):
    d = [x[s] - y[s] for s in range(30)]
    out[name] = [round(sum(d) / 30, 1), *boot(d), sum(v > 0 for v in d), sum(v < 0 for v in d), sum(v == 0 for v in d)]
    print(f"{name:52}", out[name])


fade, full, ep = L("async+contains+fade"), L("full"), L("async+contains_epoch")
pair("fade harness - unmodified (visit-epoch)", fade, L("base_visit-epoch"))
pair("fade - lifetime (per job, async)", fade, L("async+contains_lifetime"))
pair("fade - epoch ids (per job, async)", fade, ep)
pair("rearm - no rearm (fade)", fade, L("async+contains+fade_no-rearm"))
pair("contains (per job - next receipt, async+fade)", fade, L("async+fade_nextreceipt"))
pair("async (fade per job - fade visit)", fade, L("fade_visit"))
pair("async (full - same, one pending)", full, L("contains+fade+probe_one_pending"))
pair("probe (full - fade)", full, fade)
pair("epoch ids - lifetime (base visit)", L("base_visit-epoch"), L("base_visit-lifetime"))
pair("fade - embody C primary", fade, P("results", "C"))
pair("fade - embody C settle", fade, P("results_posthoc_settle", "C"))
pair("fade - A extended grid (post-hoc A)", fade, P("results_posthoc_extended", "A"))
pair("full - A extended grid (post-hoc A)", full, P("results_posthoc_extended", "A"))


def why(tree, reflex, params):
    n = Counter()
    for seed in range(1000, 1010):
        steps, keep = [], rb.ledger
        rb.ledger = lambda st, sc: (steps.extend(st), keep(st, sc))[1]
        rb.run({"hh": f"{sys.argv[1]}/{tree}", "reflex": reflex, "params": params, "seed": seed, "fast": True})
        rb.ledger = keep
        js, open_ = {j["job"]: j for j in rb.sim.jobs(seed, rb.sim.schedule(seed))}, {}
        for t, s in enumerate(steps):
            js_t = js[f"j{t}"]
            r = s["result"]
            if tree == "base":  # one pending bet per format
                if r:
                    j = js[open_.get(js_t["format"])]
                    n["kept" if r["kept"] else "missed: receipt lost" if j["dropped_receipt"] else
                      "missed: job was wrong" if j["u_fast"] >= j["acc_fast"] else "missed: accepted, but late or jumped over"] += 1
                if s["bet"]:
                    open_[js_t["format"]] = f"j{t}"
                n["dropped jobs"] += s["bet"] is None
            else:
                for r in s["results"] or [r]:
                    if r:
                        j = js[r["expect"]["receipts"][0]["job"]]
                        n["kept" if r["kept"] else "missed: receipt lost" if j["dropped_receipt"] else "missed: job was wrong"] += 1
                b = s["bet"]
                if b and b["id"] != "safe" and js_t["dropped_receipt"]:
                    n["receipt lost, void (unscored)"] += 1
    print(tree, reflex, params, dict(n))
    out[f"why {tree}/{reflex}"] = dict(n)


why("base", "blocking", {"safe": .6, "within": 3})
why("async-contains-fade", "perjob", json.load(open(HERE / "frozen.json"))["defaults"]["perjob"])
(HERE / "results" / "contrasts.json").write_text(json.dumps(out, indent=1))
