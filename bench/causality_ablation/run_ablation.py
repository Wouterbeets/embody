#!/usr/bin/env python3
import argparse
import hashlib
import itertools
import json
import random
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import arms
import referee
import sim

HERE = Path(__file__).resolve().parent
REPORT = HERE.parent / "CAUSALITY_ABLATION_RESULTS.md"
CAL_SEEDS = list(range(1000, 1010))
EVAL_SEEDS = list(range(30))
GROUPS = {"stationary (0-9)": range(0, 10), "single shift+recovery (10-19)": range(10, 20),
          "multi shift+missing (20-29)": range(20, 30), "overall (0-29)": range(0, 30)}
FAIL_WEIGHTS = (10, 25, 50, 100)
BOOT = 10_000

CB_FIXED = {"backoff": 2.0, "max_cooldown": 400, "canaries": 1, "canary_timeout": 8, "min_samples": 3, "prior": 0.02}
EMBODY_FIXED = {"fast_want": 0.9}
GRIDS = {
    "primary": (
        {"alpha": (0.1, 0.2, 0.35, 0.5), "theta": (0.1, 0.2, 0.3, 0.45), "cooldown": (15, 40, 100, 200)},
        {"surprise": (3, 5, 8, 12), "rearm_after": (8, 16, 32, 64), "strikes": (0, 5), "safe_want": (0.2, 0.45), "at": (7,)},
    ),
    "extended": (
        {"alpha": (0.2, 0.35, 0.5, 0.7), "theta": (0.3, 0.45, 0.6, 0.75), "cooldown": (50, 100, 200, 400)},
        {"surprise": (4, 6, 8, 10, 12, 16), "rearm_after": (32, 64, 128, 256, 512), "at": (7, 9), "strikes": (0,), "safe_want": (0.2,)},
    ),
    # After the ablation: the primary grid on a build where a re-armed reflex probes once
    # (probe, bets still at 7), and with bets that settle when the receipt arrives (settle: by 7).
    "probe": (
        {"alpha": (0.1, 0.2, 0.35, 0.5), "theta": (0.1, 0.2, 0.3, 0.45), "cooldown": (15, 40, 100, 200)},
        {"surprise": (3, 5, 8, 12), "rearm_after": (8, 16, 32, 64), "strikes": (0, 5), "safe_want": (0.2, 0.45), "at": (7,)},
    ),
    "settle": (
        {"alpha": (0.1, 0.2, 0.35, 0.5), "theta": (0.1, 0.2, 0.3, 0.45), "cooldown": (15, 40, 100, 200)},
        {"surprise": (3, 5, 8, 12), "rearm_after": (8, 16, 32, 64), "strikes": (0, 5), "safe_want": (0.2, 0.45), "at": (7,), "mode": ("by",)},
    ),
}
CB_GRID, EMBODY_GRID = GRIDS["primary"]

ARMS = [
    ("A0", "conventional-no-cb", "always fast, no monitor (diagnostic)"),
    ("A", "conventional-cb", "standalone per-format EWMA breaker + cooldown + half-open canary"),
    ("B", "embody-observe-only", "embody, fast_X + safe reflexes with receipt bets, --bet-policy=observe-only"),
    ("C", "embody-enforce", "embody, same reflexes and limits, --bet-policy=enforce"),
    ("B+CB", "embody-observe-only+cb", "embody observe-only, reflexes gated by A's frozen breaker (diagnostic)"),
    ("C+CB", "embody-enforce+cb", "embody enforce, reflexes gated by A's frozen breaker (diagnostic)"),
]
PAIRS = [("C", "B", "primary: bet enforcement alone"), ("C", "A", "primary: embody bets vs tuned breaker"),
         ("B", "A", "primary: embody without enforcement vs tuned breaker"),
         ("C+CB", "B+CB", "diagnostic: bets on top of the breaker"), ("C+CB", "A", "diagnostic: breaker+bets vs breaker"),
         ("C+CB", "C", "diagnostic: adding the breaker to bets"),
         ("B", "A0", "parity check: should be exactly 0"), ("B+CB", "A", "parity check: should be exactly 0")]


def grid(g):
    keys = list(g)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(g[k] for k in keys))]


def cfg_id(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:12]


def pct(xs, q):
    if not xs:
        return None
    s = sorted(xs)
    return s[min(len(s) - 1, int(round(q / 100 * (len(s) - 1))))]


def job(spec):
    seed, arm, work = spec["seed"], spec["arm"], Path(spec["work"])
    t0 = time.time()
    if spec["kind"] == "python":
        r = arms.run_python_arm(seed, spec["mode"], spec.get("cb", {}), work)
    else:
        r = arms.run_embody_arm(seed, spec["policy"], Path(spec["home"]), spec["cfg"], work)
    private = json.load(open(r["private"]))
    out = {"seed": seed, "arm": arm, "condition": sim.condition(seed), "wall_s": round(time.time() - t0, 3),
           "score": {w: referee.score(private, w) for w in FAIL_WEIGHTS} if spec.get("full") else {25: referee.score(private, 25)}}
    if spec.get("full"):
        lat = r["step_us"]
        out["latency_us"] = {"p50": pct(lat, 50), "p95": pct(lat, 95), "p99": pct(lat, 99), "max": max(lat), "n": len(lat)}
        out["lat_raw"] = lat
        out["mind_invocations"] = r.get("mind_invocations", 0)
        out["trips"] = r.get("trips")
        for k in ("events", "ledger"):
            if k in r:
                out[k] = r[k]
        if "withdrawals" in r:
            out["withdrawals_post_cutoff"] = sum(1 for w in r["withdrawals"] if w["step"] > private["warmup"])
            out["withdrawals"] = r["withdrawals"]
    return out


def run_all(specs, workers):
    with ProcessPoolExecutor(workers) as ex:
        return list(ex.map(job, specs))


def calibrate(work, workers):
    a_cfgs = [{**c, **CB_FIXED} for c in grid(CB_GRID)]
    e_cfgs = [{**c, **EMBODY_FIXED} for c in grid(EMBODY_GRID)]
    specs = []
    for c in a_cfgs:
        for s in CAL_SEEDS:
            specs.append({"seed": s, "arm": "A:" + cfg_id(c), "kind": "python", "mode": "cb", "cb": c,
                          "work": str(work / "cal" / "A" / cfg_id(c) / str(s))})
    for c in e_cfgs:
        home = arms.build_template(work / "templates" / ("bare-" + cfg_id(c)), "bare", c, None)
        for s in CAL_SEEDS:
            specs.append({"seed": s, "arm": "C:" + cfg_id(c), "kind": "embody", "policy": "enforce", "cfg": c,
                          "home": str(home), "work": str(work / "cal" / "C" / cfg_id(c) / str(s))})
    t0 = time.time()
    res = run_all(specs, workers)
    print(f"calibration: {len(specs)} runs in {time.time() - t0:.1f}s", flush=True)
    by = {}
    for r in res:
        by.setdefault(r["arm"], []).append(r["score"][25]["U"])
    table = {"A": [], "C": []}
    for kind, cfgs in (("A", a_cfgs), ("C", e_cfgs)):
        for c in cfgs:
            us = by[f"{kind}:{cfg_id(c)}"]
            table[kind].append({"cfg": c, "mean_U": statistics.mean(us), "per_seed": us})
        table[kind].sort(key=lambda r: -r["mean_U"])
    return table


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def freeze(cal, work):
    a_best, c_best = cal["A"][0]["cfg"], cal["C"][0]["cfg"]
    artifacts = {str(p.relative_to(HERE.parent.parent)): sha(p) for p in
                 [arms.EMBODY, HERE / "sim.py", HERE / "referee.py", HERE / "cb.py", HERE / "arms.py",
                  HERE / "run_ablation.py", *sorted((HERE / "reflexes").glob("*.py"))]}
    frozen = {"frozen_at": datetime.now(timezone.utc).isoformat(), "cb": a_best, "embody": c_best,
              "calibration_seeds": CAL_SEEDS, "sha256": artifacts}
    (work / "frozen.json").write_text(json.dumps(frozen, indent=1))
    return frozen


def evaluate(frozen, work, workers):
    cb, ec = frozen["cb"], frozen["embody"]
    bare = arms.build_template(work / "templates" / ("eval-bare-" + cfg_id(ec)), "bare", ec, None)
    gated = arms.build_template(work / "templates" / ("eval-cb-" + cfg_id({**ec, **cb})), "cb", ec, cb)
    specs = []
    for s in EVAL_SEEDS:
        base = {"seed": s, "full": True}
        specs += [
            {**base, "arm": "A0", "kind": "python", "mode": "always-fast", "work": str(work / "eval" / "A0" / str(s))},
            {**base, "arm": "A", "kind": "python", "mode": "cb", "cb": cb, "work": str(work / "eval" / "A" / str(s))},
            {**base, "arm": "B", "kind": "embody", "policy": "observe-only", "cfg": ec, "home": str(bare), "work": str(work / "eval" / "B" / str(s))},
            {**base, "arm": "C", "kind": "embody", "policy": "enforce", "cfg": ec, "home": str(bare), "work": str(work / "eval" / "C" / str(s))},
            {**base, "arm": "B+CB", "kind": "embody", "policy": "observe-only", "cfg": ec, "home": str(gated), "work": str(work / "eval" / "BCB" / str(s))},
            {**base, "arm": "C+CB", "kind": "embody", "policy": "enforce", "cfg": ec, "home": str(gated), "work": str(work / "eval" / "CCB" / str(s))},
        ]
    t0 = time.time()
    res = run_all(specs, workers)
    print(f"evaluation: {len(specs)} runs, {sum(r['score'][25]['n'] for r in res)} scored blind jobs "
          f"({len(specs) * sim.N_JOBS} simulated) in {time.time() - t0:.1f}s", flush=True)
    return res


def bootstrap(diffs, rng):
    n = len(diffs)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOT))
    return means[int(0.025 * BOOT)], means[int(0.975 * BOOT) - 1]


def analyse(res):
    U = {}
    for r in res:
        for w, s in r["score"].items():
            U[(r["arm"], r["seed"], int(w))] = s["U"]
    rng = random.Random(20261212)
    arm_names = [a for a, _, _ in ARMS]
    summary = {}
    for g, seeds in GROUPS.items():
        summary[g] = {}
        for w in FAIL_WEIGHTS:
            row = {a: statistics.mean(U[(a, s, w)] for s in seeds) for a in arm_names}
            row["ref_always_safe"] = statistics.mean(by(res, "A0", s)["score"][w]["ref_always_safe"] for s in seeds)
            row["ref_oracle"] = statistics.mean(by(res, "A0", s)["score"][w]["ref_oracle"] for s in seeds)
            summary[g][w] = row
    diffs = {}
    for g, seeds in GROUPS.items():
        diffs[g] = {}
        for w in FAIL_WEIGHTS:
            diffs[g][w] = {}
            for x, y, _ in PAIRS:
                d = [U[(x, s, w)] - U[(y, s, w)] for s in seeds]
                lo, hi = bootstrap(d, rng) if any(d) else (0.0, 0.0)
                diffs[g][w][f"{x}-{y}"] = {"mean": statistics.mean(d), "ci95": [lo, hi],
                                           "wins": sum(v > 0 for v in d), "losses": sum(v < 0 for v in d),
                                           "ties": sum(v == 0 for v in d)}
    secondary = {}
    for a in arm_names:
        rs = [r for r in res if r["arm"] == a]
        lat = [x for r in rs for x in r["lat_raw"]]
        wins = [w for r in rs for w in r["score"][25]["windows"]]
        det = [w["jobs_to_detect"] for w in wins if not w["detect_censored"]]
        rec = [w["jobs_to_recover"] for w in wins if not w["recover_censored"]]
        stat = [r for r in rs if r["condition"] == "stationary"]
        secondary[a] = {
            "F_total": sum(r["score"][25]["F"] for r in rs),
            "F_on_failing": sum(r["score"][25]["F_on_failing"] for r in rs),
            "F_on_healthy": sum(r["score"][25]["F_on_healthy"] for r in rs),
            "safe_total": sum(r["score"][25]["safe"] for r in rs),
            "safe_on_healthy": sum(r["score"][25]["safe_on_healthy"] for r in rs),
            "false_fallbacks_stationary": sum(r["score"][25]["safe"] for r in stat),
            "stationary_seeds_with_any_fallback": sum(1 for r in stat if r["score"][25]["safe"] > 0),
            "D_total": sum(r["score"][25]["D"] for r in rs),
            "windows": len(wins),
            "jobs_to_detect_mean": statistics.mean(det) if det else None,
            "jobs_to_detect_median": statistics.median(det) if det else None,
            "detect_censored": sum(w["detect_censored"] for w in wins),
            "fast_in_failing_window_mean": statistics.mean(w["fast_in_window"] for w in wins) if wins else None,
            "jobs_to_recover_mean": statistics.mean(rec) if rec else None,
            "jobs_to_recover_median": statistics.median(rec) if rec else None,
            "recover_censored": sum(w["recover_censored"] for w in wins),
            "step_us_p50": pct(lat, 50), "step_us_p95": pct(lat, 95), "step_us_p99": pct(lat, 99),
            "mind_invocations": sum(r.get("mind_invocations") or 0 for r in rs),
            "surprise_withdrawals_post_cutoff": sum(r.get("withdrawals_post_cutoff") or 0 for r in rs),
            "rearms": sum((r.get("events") or {}).get("rearmed", 0) for r in rs),
            "breaker_trips": sum(r.get("trips") or 0 for r in rs) if a == "A" else None,
            "shadow_or_live_bets": ledger_totals(rs),
        }
    return {"summary": summary, "diffs": diffs, "secondary": secondary}


def ledger_totals(rs):
    tot = {"kept": 0, "missed": 0, "void": 0}
    seen = False
    for r in rs:
        for name, s in (r.get("ledger") or {}).items():
            if name.startswith("fast_"):
                seen = True
                for k in tot:
                    tot[k] += s.get(k) or 0
    return tot if seen else None


def by(res, arm, seed):
    return next(r for r in res if r["arm"] == arm and r["seed"] == seed)


def fmt(x, nd=1):
    if x is None:
        return "–"
    if isinstance(x, float):
        return f"{x:,.{nd}f}"
    return f"{x:,}"


def ci(d):
    return f"{d['mean']:+,.1f} [{d['ci95'][0]:+,.1f}, {d['ci95'][1]:+,.1f}] ({d['wins']}/{d['losses']}/{d['ties']})"


def verdict(d):
    lo, hi = d["ci95"]
    if lo > 0:
        return "first arm better (CI excludes 0)"
    if hi < 0:
        return "second arm better (CI excludes 0)"
    return "no detectable difference (CI spans 0)"


def tables(an, frozen, cal, res, meta):
    out = []
    S, D, X = an["summary"], an["diffs"], an["secondary"]
    names = [a for a, _, _ in ARMS]
    out.append("## Primary utility U = 10·C − 25·F − 5·D − A (mean per campaign, 800 blind jobs)\n")
    out.append("| condition | " + " | ".join(names) + " | always-safe (ref) | oracle (ref) |")
    out.append("|---|" + "---:|" * (len(names) + 2))
    for g in GROUPS:
        row = S[g][25]
        out.append(f"| {g} | " + " | ".join(fmt(row[a]) for a in names) + f" | {fmt(row['ref_always_safe'])} | {fmt(row['ref_oracle'])} |")
    out.append("\nReferences are counterfactuals the private referee computes on the same jobs with the same random draws: always-safe routes every job to `safe`; the oracle sees the hidden regime and routes `fast` only where its true failure rate is under the break-even 3/35. Neither is an arm.\n")
    out.append("## Paired differences, 95% bootstrap CI (10,000 resamples over campaign seeds), wins/losses/ties\n")
    for g in GROUPS:
        out.append(f"### {g}\n")
        out.append("| pair | what it tests | mean ΔU [95% CI] (W/L/T) | verdict |")
        out.append("|---|---|---:|---|")
        for x, y, what in PAIRS:
            d = D[g][25][f"{x}-{y}"]
            out.append(f"| {x} − {y} | {what} | {ci(d)} | {verdict(d)} |")
        out.append("")
    out.append("## Failure-penalty sensitivity (overall, seeds 0-29; arms frozen at the F=25 tuning)\n")
    out.append("| F weight | " + " | ".join(names) + " | C − B | C − A | B − A |")
    out.append("|---:|" + "---:|" * (len(names) + 3))
    for w in FAIL_WEIGHTS:
        row = S["overall (0-29)"][w]
        dd = D["overall (0-29)"][w]
        out.append(f"| −{w} | " + " | ".join(fmt(row[a]) for a in names) + " | " +
                   " | ".join(ci(dd[p]) for p in ("C-B", "C-A", "B-A")) + " |")
    out.append("\n## Secondary metrics (all 30 seeds, blind window)\n")
    keys = [("F_total", "silent errors F"), ("F_on_failing", "  of which in a failing regime"),
            ("F_on_healthy", "  of which healthy-regime 2% noise"), ("safe_total", "safe-path invocations"),
            ("safe_on_healthy", "  of which on a healthy format"), ("false_fallbacks_stationary", "false fallbacks, stationary seeds"),
            ("stationary_seeds_with_any_fallback", "stationary seeds with ≥1 fallback (of 10)"), ("D_total", "dropped jobs D"),
            ("jobs_to_detect_mean", "jobs to detect a shift (mean)"), ("jobs_to_detect_median", "jobs to detect a shift (median)"),
            ("detect_censored", "shifts never detected (of windows)"), ("fast_in_failing_window_mean", "fast routes inside a failing window (mean)"),
            ("jobs_to_recover_mean", "jobs to requalify after recovery (mean)"), ("jobs_to_recover_median", "jobs to requalify after recovery (median)"),
            ("recover_censored", "recoveries never requalified"), ("step_us_p50", "step latency p50 (µs)"),
            ("step_us_p95", "step latency p95 (µs)"), ("step_us_p99", "step latency p99 (µs)"),
            ("mind_invocations", "mind invocations (mind log lines)"), ("surprise_withdrawals_post_cutoff", "surprise withdrawals after the cutoff (would wake an attached mind)"),
            ("rearms", "rearms (embody half-open)"), ("breaker_trips", "breaker trips (A)")]
    out.append("| metric | " + " | ".join(names) + " |")
    out.append("|---|" + "---:|" * len(names))
    for k, label in keys:
        out.append(f"| {label} | " + " | ".join(fmt(X[a][k]) for a in names) + " |")
    out.append("| fast-reflex bets kept / missed / void (ledger) | " + " | ".join(
        "–" if X[a]["shadow_or_live_bets"] is None else "{kept:,} / {missed:,} / {void:,}".format(**X[a]["shadow_or_live_bets"]) for a in names) + " |")
    out.append(f"\nWindows: {X['A']['windows']} failing windows in total (10 single-shift + 20 multi-shift). "
               "Detection = jobs of the failing format inside its window routed before the first `safe` route. "
               f"Requalification = jobs of that format after recovery before the first run of {referee.RUN_TO_RECOVER} consecutive `fast` routes. "
               "Latency: A0/A time only the controller's decision in-process; embody arms report embody's own `step_us` (senses, reflex IPC to resident Python, choice, bets), so the two are not the same measurement.\n")
    out.append(f"## Calibration (seeds 1000-1009 only; {len(cal['A'])} breaker and {len(cal['C'])} embody configurations)\n")
    out.append("| arm | best configuration | mean U on calibration | 2nd best | median config |")
    out.append("|---|---|---:|---:|---:|")
    for k, label in (("A", "A conventional-cb"), ("C", "C embody-enforce")):
        t = cal[k]
        keep = CB_GRID if k == "A" else EMBODY_GRID
        out.append(f"| {label} | `{json.dumps({p: t[0]['cfg'][p] for p in keep})}` | {fmt(t[0]['mean_U'])} | {fmt(t[1]['mean_U'])} | {fmt(t[len(t) // 2]['mean_U'])} |")
    out.append(f"\nFixed (not tuned): breaker {json.dumps(CB_FIXED)}; embody {json.dumps(EMBODY_FIXED)}, `hold_margin` 0.1. "
               "B uses C's frozen limits.json and reflexes with only `bet_policy` changed; B+CB/C+CB compose the two frozen configurations without further tuning.\n")
    out.append("## Frozen artifacts (SHA-256, recorded before evaluation)\n")
    out.append(f"Frozen at {frozen['frozen_at']}.\n")
    out.append("| artifact | sha256 |")
    out.append("|---|---|")
    for k, v in frozen["sha256"].items():
        out.append(f"| `{k}` | `{v}` |")
    out.append(f"\nRun: {meta}\n")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/causality_ablation")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--grid", choices=sorted(GRIDS), default="primary")
    args = ap.parse_args()
    global CB_GRID, EMBODY_GRID
    CB_GRID, EMBODY_GRID = GRIDS[args.grid]
    work = Path(args.work) / args.grid
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    cal = calibrate(work, args.workers)
    (work / "calibration.json").write_text(json.dumps(cal, indent=1))
    frozen = freeze(cal, work)
    print("frozen:", json.dumps({"cb": frozen["cb"], "embody": frozen["embody"]}), flush=True)
    res = evaluate(frozen, work, args.workers)
    an = analyse(res)
    meta = (f"{len(res)} evaluation runs ({len(EVAL_SEEDS)} seeds × {len(ARMS)} arms, {len(res) * sim.N_JOBS:,} simulated jobs), "
            f"{len(CAL_SEEDS) * (len(cal['A']) + len(cal['C']))} calibration runs ({args.grid} grid), {time.time() - t0:.0f}s wall, {args.workers} workers, "
            f"embody {frozen['sha256']['embody'][:12]}")
    raw = [{k: v for k, v in r.items() if k != "lat_raw"} for r in res]
    name = "results.json" if args.grid == "primary" else f"results_posthoc_{args.grid}.json"
    (HERE / name).write_text(json.dumps({"meta": meta, "frozen": frozen, "arms": ARMS, "pairs": PAIRS,
                                                   "calibration_top5": {k: v[:5] for k, v in cal.items()},
                                                   "analysis": an, "runs": raw}, indent=1))
    (work / "tables.md").write_text(tables(an, frozen, cal, res, meta))
    print_summary(an)
    print(f"\nwrote {HERE / name} and {work / 'tables.md'}")


def print_summary(an):
    S, D = an["summary"], an["diffs"]
    names = [a for a, _, _ in ARMS]
    print("\nmean U per campaign (F=25)")
    print(f"{'condition':34s}" + "".join(f"{a:>9s}" for a in names) + f"{'safe':>9s}{'oracle':>9s}")
    for g in GROUPS:
        r = S[g][25]
        print(f"{g:34s}" + "".join(f"{r[a]:9.0f}" for a in names) + f"{r['ref_always_safe']:9.0f}{r['ref_oracle']:9.0f}")
    print("\npaired ΔU, overall (0-29), 95% bootstrap CI, W/L/T")
    for x, y, what in PAIRS:
        d = D["overall (0-29)"][25][f"{x}-{y}"]
        print(f"  {x+' − '+y:14s} {ci(d):42s} {verdict(d)}")


if __name__ == "__main__":
    sys.exit(main())
