#!/usr/bin/env python3
"""Run bench evo_slot or field against any hypothesis-harness checkout.

  run_bench.py --hh PATH --bench field --reflex ctx --seeds 17 18 --out x.json
All minds are SCRIPTED. Omitting --seeds uses the development seeds.
"""
import argparse, json, os, shutil, statistics, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCI = Path(os.environ.get("SCI_BENCH", "/home/user/sci/bench"))
DEV = {"evo_slot": [7, 8, 9], "field": list(range(1, 17))}
W3 = 3  # the published wake cap
# name: (world mode, propose body, mind argv or None, max wakes)
REFLEXES = {
    "evo_slot": {
        "off": ("raw", "off(s)", None, 0),
        "alarm_fixed": ("raw", "alarm(s, False)", ["cold"], W3),
        "alarm_cold": ("raw", "alarm(s)", ["cold"], W3),
        "alarm_snapshot": ("raw", "alarm(s)", ["snapshot"], W3),
        "naive_cold": ("flat2", "naive(s)", ["cold"], W3),
        "naive_snapshot": ("flat2", "naive(s)", ["snapshot"], W3),
        "naive_count": ("flat2", "naive(s)", None, 0),
        "bet_cold": ("flat2", "bet(s)", ["cold"], W3),
        "bet_snapshot": ("flat2", "bet(s)", ["snapshot"], W3),
        "pred_cold": ("raw2", "pred(s)", ["cold"], W3),
        "pred_snapshot": ("raw2", "pred(s)", ["snapshot"], W3),
        # the same bets in the {"min": x} spelling of hypothesis-harness PR 1
        "range_cold": ("raw2", "pred(s, at_least=lambda x: {'min': x})", ["cold"], W3),
        "range_snapshot": ("raw2", "pred(s, at_least=lambda x: {'min': x})", ["snapshot"], W3),
        "bet_wrong1": ("flat2", "bet(s)", ["wrong1"], W3),
        "bet_broken1": ("flat2", "bet(s)", ["broken1"], W3),
    },
    "field": {
        "const": ("composite", "const(s)", None, 0),
        "rules": ("composite", "rules(s)", None, 0),
        "ctx": ("composite", "ctx(s)", None, 0),
        "ctx_epoch": ("composite", "ctx(s, 100, 50)", None, 0),
        "audit": ("split", "audit(s)", None, 0),
        "audit_epoch": ("split", "audit(s, 60, 50)", None, 0),
        "private": ("composite", "private(s)", None, 0),
        "trust_mind": ("trust", "trust(s, **CFG)", [], 0),
        "trust_mind_alarm": ("trust", "trust(s, alarm=True, **CFG)", [], 0),  # `alarm`: every miss of the trust bet wakes
        "rules_fade": ("composite", "rules(s, fade=0.95)", None, 0),
        "ctx_fade": ("composite", "ctx(s, fade=0.6)", None, 0),
        "audit_fade": ("split", "audit(s, fade=0.95)", None, 0),
        "side": ("composite", "side(s)", None, 0),
        "side_fade": ("composite", "side(s, fade=0.95)", None, 0),
    },
}


def body(root, bench, expr):
    root.mkdir(parents=True)
    mod = {"evo_slot": "evo_reflex", "field": "field_reflex"}[bench]
    shutil.copy(HERE / "reflexes" / bench / f"{mod}.py", root)
    head = f"from {mod} import *\n"
    if bench == "evo_slot":
        shutil.copy(SCI / "evo_slot/control.py", root)
        (root / "policy.json").write_text(json.dumps(
            {"from": 0, "caps": [5, 5, 5], "routes": ["east"] * 3, "wakes": 0}))
    if "CFG" in expr:
        (root / "config.json").write_text(json.dumps({"who": 0}))
        head += ("import json, os\nCFG = json.load(open(os.path.join("
                 "os.path.dirname(os.path.abspath(__file__)), 'config.json')))\n")
    (root / "propose.py").write_text(f"{head}\n\ndef propose(s):\n    return {expr}\n")


def trial(hh, bench, name, seed, extra=()):
    mode, expr, mind, cap = REFLEXES[bench][name]
    with tempfile.TemporaryDirectory(prefix="hhrun_") as tmp:
        run = Path(tmp) / "run"
        body(run / "body", bench, expr)
        world = {"evo_slot": "evo_world.py", "field": "field_world.py"}[bench]
        cmd = [sys.executable, "-m", "hh", "run", str(HERE / "worlds" / world), "--dir", str(run),
               "--world-ro", f"{SCI / bench}:/ref", "--world-env", f"SEED={seed}",
               "--world-env", f"MODE={mode}", "--json", "--max-wakes", str(cap), *extra]
        if mind is not None:
            script = {"evo_slot": "evo_mind.py", "field": "field_mind.py"}[bench]
            cmd += ["--", "python3", str(HERE / "minds" / script), *mind]
        t0 = time.time()
        p = subprocess.run(cmd, capture_output=True, text=True, cwd=tmp, timeout=460,
                           env=dict(os.environ, PYTHONPATH=str(hh)))
        lines = [l for l in p.stderr.splitlines() if l.startswith("RESULT ")]
        if p.returncode or not lines:
            raise RuntimeError(f"{name} {seed}: rc={p.returncode}\n{p.stderr[-2500:]}")
        got, hhs = json.loads(lines[-1][7:]), json.loads(p.stdout[p.stdout.index("{"):])
        events = [json.loads(l) for l in open(run / "state/events.jsonl")]
        log = []
        for path in sorted((run / "history").glob("wake_*.json")):
            w = json.loads(path.read_text())
            log.append({"reason": w["reason"], "t": w["state"].get("t", w["step"] - 1),
                        "bet": (w["result"] or {}).get("id"), "error": w.get("error")})
        gates = [e["payload"].get("reason", "ok") for e in events
                 if e["name"] in ("body.promoted", "body.rejected")]
        row = dict(bench=bench, reflex=name, seed=seed, seconds=round(time.time() - t0, 1),
                   would_wake=sum(e["name"] == "embody.wake" for e in events),
                   wakes=log, gates=gates, kept=hhs["kept"], missed=hhs["missed"],
                   null_acts=got["null_acts"])
        if len(hhs["scores"]) < 12:
            row["scores"] = hhs["scores"]
        if bench == "field":
            rows = got["rows"]
            if len(rows) != 800:
                raise RuntimeError(f"short run {len(rows)}")
            def score(col):
                b = [[3 * bool(r[0] and not r[col]) + bool(not r[0] and r[col]) for r in rows[i:i + 100]]
                     for i in range(0, 800, 100)]
                return dict(loss=sum(map(sum, b)), blocks=list(map(sum, b)),
                            misses=sum(bool(r[0] and not r[col]) for r in rows),
                            false_alarms=sum(bool(not r[0] and r[col]) for r in rows))
            row.update(score(1), previous_left=score(2)["loss"], adaptive=score(4)["loss"])
        else:
            win = got.pop("windows")
            west = next((i for i, w in enumerate(win) if "west" in w[2]), None)
            row.update(overall=got["overall"], phases=got["phases"],
                       tuned=sum(w[0] > 0 for w in win), repair=None if west is None else west - 360)
            asked = min([w["t"] for w in log if w["t"] >= 360], default=None)
            if west is not None and (asked is None or west < asked + 6):
                raise RuntimeError("deployment delay violated")
        return row


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hh", type=Path, required=True)
    ap.add_argument("--bench", choices=REFLEXES, required=True)
    ap.add_argument("--reflex", nargs="+", default=None)
    ap.add_argument("--seeds", type=int, nargs="+")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--hh-arg", action="append", default=[], help="extra flag for `hh run`")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    names = a.reflex or [{"evo_slot": "bet_snapshot", "field": "audit_epoch"}[a.bench]]
    hh, seeds = a.hh.resolve(), a.seeds or DEV[a.bench]
    head = subprocess.run(["git", "-C", str(hh), "describe", "--always", "--all"],
                          capture_output=True, text=True).stdout.strip()
    jobs = [(n, s) for n in names for s in seeds]
    with ThreadPoolExecutor(a.jobs) as pool:
        def safe(j):
            try:
                return trial(hh, a.bench, *j, extra=a.hh_arg)
            except Exception as err:
                return dict(bench=a.bench, reflex=j[0], seed=j[1], failed=str(err))
        runs = list(pool.map(safe, jobs))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(dict(hh=str(hh), rev=head, minds="scripted", runs=runs), indent=1) + "\n")
    for n in names:
        rs = [r for r in runs if r["reflex"] == n]
        bad = [r for r in rs if "failed" in r]
        ok = [r for r in rs if "failed" not in r]
        for r in bad[:2]:
            print("FAILED", n, r["seed"], r["failed"][-600:])
        if not ok:
            continue
        m = lambda f: statistics.mean(f(r) for r in ok)
        if a.bench == "field":
            print(f"{n:12s} n={len(ok)} loss {m(lambda r: r['loss']):.2f} blocks "
                  f"{[round(m(lambda r: r['blocks'][i]), 1) for i in range(8)]} wake-events "
                  f"{m(lambda r: r['would_wake']):.1f} minds {m(lambda r: len(r['wakes'])):.1f} "
                  f"adaptive {m(lambda r: r['adaptive']):.2f} prev-left {m(lambda r: r['previous_left']):.2f} "
                  f"s/run {m(lambda r: r['seconds']):.1f}")
        else:
            print(f"{n:14s} overall {m(lambda r: r['overall']['score']):.4f} phases "
                  f"{[round(m(lambda r: r['phases'][i]['score']), 4) for i in range(4)]} per-seed "
                  f"{[round(r['overall']['score'], 4) for r in ok]} repair {[r['repair'] for r in ok]} wakes "
                  f"{[[(w['t'], w['reason'], w['bet']) for w in r['wakes']] for r in ok]} would "
                  f"{[r['would_wake'] for r in ok]} null {[len(r['null_acts']) for r in ok]} "
                  f"gates {[r['gates'] for r in ok]} s {m(lambda r: r['seconds']):.0f}")


if __name__ == "__main__":
    main()
