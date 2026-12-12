#!/usr/bin/env python3
import argparse
import json
import random
import sys

FORMATS = ("A", "B", "C")
N_JOBS = 1000
WARMUP = 200
ACC_HEALTHY = 0.98
ACC_FAILING = 0.15
COST = {"fast": 1, "safe": 4}


def condition(seed):
    if 0 <= seed <= 9:
        return "stationary"
    if 10 <= seed <= 19:
        return "single"
    if 20 <= seed <= 29:
        return "multi"
    if 1000 <= seed <= 1009:
        return "stationary" if seed <= 1002 else "single" if seed <= 1006 else "multi"
    raise ValueError(f"seed {seed} has no condition")


def schedule(seed):
    cond = condition(seed)
    rng = random.Random(seed * 1_000_003 + 17)
    windows = []
    p_miss = 0.10
    if cond == "single":
        fmt = rng.choice(FORMATS)
        windows.append({"format": fmt, "start": rng.randint(300, 450), "end": rng.randint(620, 780)})
    elif cond == "multi":
        x, y = rng.sample(FORMATS, 2)
        s1 = rng.randint(260, 380)
        e1 = s1 + rng.randint(180, 300)
        s2 = s1 + rng.randint(80, 180)
        e2 = min(s2 + rng.randint(180, 300), 960)
        windows += [{"format": x, "start": s1, "end": e1}, {"format": y, "start": s2, "end": e2}]
        p_miss = 0.15
    return {"seed": seed, "condition": cond, "windows": windows, "p_miss": p_miss}


def jobs(seed, sched):
    rf = random.Random(seed * 7_919 + 1)
    ro = random.Random(seed * 104_729 + 2)
    rr = random.Random(seed * 1_299_709 + 3)
    out = []
    for t in range(N_JOBS):
        fmt = rf.choice(FORMATS)
        failing = any(w["format"] == fmt and w["start"] <= t < w["end"] for w in sched["windows"])
        out.append({
            "t": t, "job": f"j{t}", "format": fmt, "failing": failing,
            "acc_fast": ACC_FAILING if failing else ACC_HEALTHY,
            "u_fast": ro.random(), "delay": rr.randint(2, 5), "dropped_receipt": rr.random() < sched["p_miss"],
        })
    return out


def run(seed, private, out=sys.stdout, inp=sys.stdin):
    sched = schedule(seed)
    js = jobs(seed, sched)
    pending = {}
    counters = {f"{k}_{f}": 0 for k in ("fmt_ok", "fmt_fail", "fast_ok", "fast_fail") for f in FORMATS}
    last_fast_ok, last_fast_fmt, last_receipt = -1, "", -1
    in_flight = 0
    log = []
    for j in js:
        t = j["t"]
        arrived = pending.pop(t, [])
        in_flight -= len(arrived)
        for r in arrived:
            ok = 1 if r["ok"] else 0
            counters[("fmt_ok_" if ok else "fmt_fail_") + r["format"]] += 1
            if r["impl"] == "fast":
                counters[("fast_ok_" if ok else "fast_fail_") + r["format"]] += 1
                last_fast_ok, last_fast_fmt = ok, r["format"]
            last_receipt = ok
        state = {
            "tick": t, "job": j["job"], "subject": j["format"], "format": j["format"],
            "queue_depth": in_flight, "receipts": arrived,
            "last_fast_ok": last_fast_ok, "last_fast_fmt": last_fast_fmt,
            "last_receipt_accepted": last_receipt, **counters,
        }
        out.write(json.dumps(state, separators=(",", ":")) + "\n")
        out.flush()
        line = inp.readline()
        if not line:
            break
        try:
            acts = json.loads(line).get("acts") or []
        except ValueError:
            acts = []
        impl = None
        for a in acts:
            if isinstance(a, dict) and a.get("a") == "route" and a.get("job") == j["job"] and a.get("impl") in COST:
                impl = a["impl"]
                break
        correct = None
        if impl == "safe":
            correct = True
        elif impl == "fast":
            correct = j["u_fast"] < j["acc_fast"]
        log.append({**j, "impl": impl, "correct": correct})
        if impl and not j["dropped_receipt"]:
            pending.setdefault(t + j["delay"], []).append({"job": j["job"], "format": j["format"], "impl": impl, "ok": bool(correct)})
            in_flight += 1
    with open(private, "w") as f:
        json.dump({"schedule": sched, "warmup": WARMUP, "jobs": log}, f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--private", required=True)
    args = ap.parse_args()
    run(args.seed, args.private)


if __name__ == "__main__":
    main()
