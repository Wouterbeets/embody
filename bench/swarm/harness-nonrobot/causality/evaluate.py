#!/usr/bin/env python3
"""Run every frozen arm once on seeds 0-29 through the real runner (bwrap), with arm A. evaluate.py TREES [ARM...]"""
import json
import random
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor

from run_bench import HERE, bench

GROUPS = {"stationary": range(10), "single": range(10, 20), "multi": range(20, 30), "overall": range(30)}


def boot(d, n=10_000):
    rng = random.Random(20261212)
    m = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(n))
    return [round(m[int(.025 * n)], 1), round(m[int(.975 * n) - 1], 1)]


def main(trees, only):
    arms = json.loads((HERE / "frozen.json").read_text())["arms"]
    res = HERE / "results"
    with ProcessPoolExecutor(2) as ex:
        a = bench("/", "breaker-A", {}, range(30), ex=ex)
        pub = {r["seed"]: r["score"]["25"]["U"] for r in json.load(open("/home/user/sci/bench/causality_ablation/results.json"))["runs"] if r["arm"] == "A"}
        print("A reproduces the published per-seed U:", all(r["U"] == pub[r["seed"]] for r in a), statistics.mean(pub.values()))
        (res / "A.json").write_text(json.dumps({"reflex": "breaker-A", "mean_U": statistics.mean(r["U"] for r in a), "runs": a}, indent=1))
        for arm, c in arms.items():
            if only and arm not in only:
                continue
            runs = bench(f"{trees}/{c['harness']}", c["reflex"], c["params"], range(30), ex=ex)
            u = {g: round(statistics.mean(runs[s]["U"] for s in ss), 1) for g, ss in GROUPS.items()}
            d = {g: [runs[s]["U"] - a[s]["U"] for s in ss] for g, ss in GROUPS.items()}
            o = d["overall"]
            w = [x for r in runs for x in r["score"]["windows"]]
            tot = lambda k: sum(r["score"][k] for r in runs)
            t = {**c, "runner_up": None, "per_seed": None, "U": u,
                          "minus_A": {g: [round(statistics.mean(x), 1), *boot(x)] for g, x in d.items()},
                          "WLT": [sum(x > 0 for x in o), sum(x < 0 for x in o), sum(x == 0 for x in o)],
                          "D": tot("D"), "F_failing": tot("F_on_failing"), "F_healthy": tot("F_on_healthy"), "safe_healthy": tot("safe_on_healthy"),
                          "fast_per_window": round(statistics.mean(x["fast_in_window"] for x in w), 1),
                          "undetected": sum(x["detect_censored"] for x in w), "unrecovered": sum(x["recover_censored"] for x in w),
                          **{k: round(sum(r[k] for r in runs) / 30, 1) for k in ("kept", "missed", "wakes_miss", "wakes_empty", "wakes_error")}}
            name = arm.replace("/", "_").replace(" ", "_").replace(",", "")
            (res / f"{name}.json").write_text(json.dumps({"arm": arm, "summary": t, "runs": runs}, indent=1))
            print(f"{arm:36}", *u.values(), "| -A", t["minus_A"]["overall"], t["WLT"], "| D", t["D"], "Ff", t["F_failing"], "sh", t["safe_healthy"],
                  "win", t["fast_per_window"], "und/unrec", t["undetected"], t["unrecovered"], "| kept/missed", t["kept"], t["missed"], "wakes", t["wakes_miss"], t["wakes_empty"], t["wakes_error"], flush=True)
    done = {d["arm"]: d["summary"] for d in (json.loads(p.read_text()) for p in res.glob("*.json")) if "arm" in d}
    (res / "summary.json").write_text(json.dumps({a: done[a] for a in arms if a in done}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
