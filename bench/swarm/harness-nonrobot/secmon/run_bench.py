#!/usr/bin/env python3
"""Run secmon against any hh checkout.
  run_bench.py --hh ../hh-mod --reflex stage1 --mind evidence --seeds 1001-1012 --out results/x.json
Reflex names: stage1..stage4 (what the reflex can read at t=0) plus options from reflexes/propose.py joined by ":",
e.g. stage1:once, stage4:none, stage4:noreissue, stage1:lagsafe
"""
import argparse, concurrent.futures as cf, json, os, re, shutil, statistics as st, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "world"))
import secmon_core as core

STAGE = {
    1: {"xff": False, "srcs": ["ssh", "http"], "cred": False, "hijack": False, "watch_sla": True},
    2: {"xff": True, "srcs": ["ssh", "http"], "cred": False, "hijack": False, "watch_sla": True},
    3: {"xff": True, "srcs": ["ssh", "http", "auth", "db"], "cred": True, "hijack": True, "watch_sla": True},
    4: {"xff": True, "srcs": ["ssh", "http", "auth", "db"], "cred": True, "hijack": True, "watch_sla": False},
}


def q(v, p):
    v = sorted(v)
    return v[int(p * (len(v) - 1))] if v else None


def one(a, seed):
    name, *opts = a.reflex.split(":")
    unknown = next((o for o in opts if o in ("empty", "once", "ignore", "crash")), "")
    quiet = next((o for o in opts if o in ("beat", "none", "naive", "compete", "competewant", "lagsafe")), "")
    d = Path(tempfile.mkdtemp(prefix="secmon_"))
    (d / "body").mkdir()
    src = (HERE / "reflexes/propose.py").read_text()
    src = re.sub(r"^CAPS = .*$", lambda _: "CAPS = " + repr(STAGE[int(name[-1])]), src, count=1, flags=re.M)
    src = re.sub(r'^UNKNOWN = "\w+"', f'UNKNOWN = "{unknown or "empty"}"', src, count=1, flags=re.M)
    src = re.sub(r'^QUIET = "\w+"', f'QUIET = "{quiet or "beat"}"', src, count=1, flags=re.M)
    if "alarm" in opts:  # for harnesses with `alarm`: every miss wakes; others ignore the key
        src = re.sub(r"^ALARM = .*$", "ALARM = True", src, count=1, flags=re.M)
    if "noreissue" in opts:
        src = src.replace("REISSUE = True", "REISSUE = False", 1)
    (d / "body/propose.py").write_text(src)
    env = {"SM_SEED": seed, "SM_STEPS": a.steps, "SM_RATE": a.rate, "SM_SCHEDULE": a.schedule, "SM_GAP": a.gap, "SM_SLA": a.sla}
    cmd = [sys.executable, str(Path(a.hh).resolve() / "bin/hh"), "run", str(HERE / "world/secmon.py"), "--dir", str(d), "--json"]
    cmd += [] if a.bwrap else ["--no-sandbox"]
    cmd += [x for k, v in env.items() for x in ("--world-env", f"{k}={v}")] + a.hh_arg + ["--"]
    if a.mind != "none":
        cmd += [sys.executable, str(HERE / "mind.py"), "--policy", a.mind.split("-")[0], "--delay", str(a.delay)]
        cmd += ["--no-ledger"] if a.mind.endswith("-noledger") else []
    r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        hh = json.loads(r.stdout)
        lines = r.stderr.splitlines()
        res = next(json.loads(l) for l in lines if l.startswith('{"seed"'))
        lat = next(json.loads(l[7:]) for l in lines if l.startswith("SM_LAT "))
    except (ValueError, StopIteration):
        raise RuntimeError(f"seed {seed}: hh failed\n{r.stdout[-500:]}\n{r.stderr[-2000:]}")
    wakes, promo = [], []
    for l in (d / "state/events.jsonl").open():
        e = json.loads(l)
        if e["name"] == "embody.wake":
            wakes.append([e["payload"]["state"]["t"], e["payload"]["wake"]])
        elif e["name"] == "body.promoted":
            promo.append(e["payload"]["dur_s"])
    wt = {w[0] for w in wakes}
    N = a.steps
    eps = [[w for w in wakes if i * N <= w[0] < (i + 1) * N] for i in range(4)]
    out = {"seed": seed, "score": res["score"], "f1": res["f1"], "recall": res["recall"], "precision": res["precision"],
           "attacks": res["attacks"], "neutralized": res["neutralized"], "vip_blocks": res["vip_blocks"], "sla_misses": res["sla_misses"],
           "ep_score": [e["score"] for e in res["epochs"].values()], "ep_f1": [e["f1"] for e in res["epochs"].values()],
           "ep_sla_misses": [e["sla_misses"] for e in res["epochs"].values()],
           "wake_events": len(wakes), "wakes_by_epoch": [len(e) for e in eps],
           "first_wake_lag": [e[0][0] - i * N if e else None for i, e in enumerate(eps)],
           "first_wake_reason": [e[0][1] if e else None for e in eps],
           "wakes": wakes if len(wakes) <= 60 else wakes[:60], "mind_calls": hh["wakes"], "promotions": hh["promotions"],
           "rejections": hh["rejections"], "kept": hh["kept"], "missed": hh["missed"],
           "lat_p50": q([x for i, x in enumerate(lat) if i not in wt], .5), "lat_p99": q([x for i, x in enumerate(lat) if i not in wt], .99),
           "ep4_lat_p50": q(lat[3 * N:], .5), "ep4_lat_p99": q(lat[3 * N:], .99),
           "wake_tick_ms": round(st.median([lat[t] for t in wt if t < len(lat)]) / 1e3, 1) if wt and a.mind != "none" else None,
           "lat_by_quarter": [q(lat[i * len(lat) // 4:(i + 1) * len(lat) // 4], .5) for i in range(4)],
           "log_mb": round((d / "state/events.jsonl").stat().st_size / 1e6, 2)}
    shutil.rmtree(d, ignore_errors=True)
    return out


def builtin(name, seed, a):
    """The world's own reference policies, in-process (no IPC), same world settings as the hh arm."""
    real = core.SecmonWorld
    core.SecmonWorld = lambda **k: real(**k, schedule=a.schedule, campaign_gap_s=a.gap, sla_tight_ms=a.sla)
    try:
        r = core.run_builtin(name, seed, a.steps, 4)
    finally:
        core.SecmonWorld = real
    return {"seed": seed, "score": r["score"], "f1": r["f1"], "neutralized": r["neutralized"], "attacks": r["attacks"],
            "ep_score": [e["score"] for e in r["epochs"].values()], "sla_misses": r["sla_misses"], "lat_p50": r["p50_us"]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--hh", default=str(HERE.parent / "hh-mod"))
    p.add_argument("--reflex", default="stage1")
    p.add_argument("--mind", default="evidence", help="none | evidence | eager | evidence-noledger")
    p.add_argument("--builtin", default="", help="noop | epoch1_naive | oracle: run the reference instead of hh")
    p.add_argument("--seeds", default="1-4")
    p.add_argument("--sla", type=float, default=0.5)
    p.add_argument("--steps", type=int, default=800)
    p.add_argument("--rate", type=float, default=0)
    p.add_argument("--schedule", default="uniform")
    p.add_argument("--gap", type=float, default=180.0)
    p.add_argument("--delay", type=float, default=0)
    p.add_argument("--bwrap", action="store_true")
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--hh-arg", action="append", default=[])
    p.add_argument("--out")
    a = p.parse_args()
    seeds = [s for part in a.seeds.split(",") for s in (range(int(part.split("-")[0]), int(part.split("-")[-1]) + 1))]
    if a.builtin:
        rows = [builtin(a.builtin, s, a) for s in seeds]
    else:
        with cf.ThreadPoolExecutor(a.jobs) as ex:
            rows = list(ex.map(lambda s: one(a, s), seeds))
    keys = ["score", "f1", "neutralized", "attacks", "sla_misses", "wake_events", "mind_calls", "promotions", "lat_p50", "lat_p99", "ep4_lat_p50", "ep4_lat_p99"]
    mean = {k: round(st.mean(r[k] for r in rows), 3) for k in keys if k in rows[0]}
    out = {"config": {**vars(a), "loadavg": os.getloadavg()}, "mean": mean, "rows": rows}
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(a.builtin or f"{a.reflex} mind={a.mind}", json.dumps(mean))
    return out


if __name__ == "__main__":
    main()
