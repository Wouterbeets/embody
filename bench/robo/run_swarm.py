#!/usr/bin/env python3
"""Launch a 10-robot self give/learn capability swarm with fuzzed fault & firmware schedules."""
from __future__ import annotations

import argparse
import json
import os
import random
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROBO = Path(__file__).resolve().parent
PY = sys.executable


def build_fuzzed_schedule(n: int, duration_min: float, fuzz_seed: int) -> list[dict]:
    """Fuzz fault-gap and firmware v2/v3 rollout times across the N peers so early canaries
    hit schema updates & faults first and can inoculate the rest of the swarm via self give/learn."""
    rng = random.Random(fuzz_seed)
    dur_s = duration_min * 60.0
    # Stagger firmware v2.0 across [18% .. 62%] of run, and v3.1 across [45% .. 88%] of run,
    # then add random jitter and shuffle which peer index gets which slot.
    slots = []
    for i in range(n):
        frac = i / max(1, n - 1)
        fw2 = round(dur_s * (0.18 + 0.44 * frac) + rng.uniform(-35.0, 35.0), 1)
        fw2 = max(180.0, min(dur_s * 0.68, fw2))
        fw3 = round(max(fw2 + 240.0, dur_s * (0.45 + 0.42 * frac) + rng.uniform(-40.0, 40.0)), 1)
        fw3 = min(dur_s * 0.90, fw3)
        fault_gap = round(rng.uniform(65.0, 210.0), 1)
        slots.append({"fault_gap_s": fault_gap, "firmware_at_s": [fw2, fw3]})
    rng.shuffle(slots)
    plan = []
    for idx, sl in enumerate(slots, start=1):
        plan.append({
            "peer_id": f"robo-{idx:02d}",
            "seed": idx,
            "fault_gap_s": sl["fault_gap_s"],
            "firmware_at_s": sl["firmware_at_s"],
        })
    return plan


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--harness", default="claude")
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--models", default="", help="comma-separated models assigned to the peers in turn, e.g. claude-sonnet-5-5,claude-haiku-5-5")
    ap.add_argument("--bedrock", action="store_true", help="every peer's mind on Bedrock")
    ap.add_argument("--no-exchange", action="store_true", help="the same peers and schedules with no /exchange and no relay: the control for learning from each other")
    ap.add_argument("--duration-min", type=float, default=30.0)
    ap.add_argument("--wake-every-s", type=float, default=180.0)
    ap.add_argument("--budget-per-robot", type=float, default=6.0)
    ap.add_argument("--craft", default="swarm")
    ap.add_argument("--fuzz-seed", type=int, default=42)
    ap.add_argument("--tag", default="swarm10")
    args = ap.parse_args()
    models = [m for m in args.models.split(",") if m] or [args.model]
    if args.models:
        args.model = "mixed"

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    swarm_id = f"{stamp}-{args.tag}-{args.model.replace('/', '_')}"
    swarm_dir = ROBO / "results" / swarm_id
    exchange_dir = swarm_dir / "exchange"
    exchange_dir.mkdir(parents=True, exist_ok=True)

    plan = build_fuzzed_schedule(args.n, args.duration_min, args.fuzz_seed)
    meta = {
        "swarm_id": swarm_id,
        "started_utc": stamp,
        "n": args.n,
        "harness": args.harness,
        "model": args.model,
        "duration_min": args.duration_min,
        "wake_every_s": args.wake_every_s,
        "budget_per_robot": args.budget_per_robot,
        "craft": args.craft,
        "fuzz_seed": args.fuzz_seed,
        "exchange_dir": str(exchange_dir),
        "plan": plan,
    }
    (swarm_dir / "plan.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"[swarm] {swarm_id} -> {swarm_dir}", flush=True)
    for row in plan:
        print(f"  {row['peer_id']} seed={row['seed']:2d} fault_gap={row['fault_gap_s']:5.1f}s fw2={row['firmware_at_s'][0]:5.0f}s fw3={row['firmware_at_s'][1]:5.0f}s", flush=True)

    relay = None
    relay_log = open(swarm_dir / "relay.stdout.log", "w")
    if not args.no_exchange:
        relay = subprocess.Popen(
            [
                PY, str(ROBO / "swarm_relay.py"),
                "--exchange-dir", str(exchange_dir),
                "--results-dir", str(ROBO / "results"),
                "--tag-prefix", f"{args.tag}-{stamp}",
                "--log", str(swarm_dir / "relay.jsonl"),
            ],
            stdout=relay_log, stderr=subprocess.STDOUT, start_new_session=True,
        )

    procs: list[tuple[dict, subprocess.Popen, any]] = []
    try:
        for n, row in enumerate(plan):
            pid = row["peer_id"]
            row["model"] = models[n % len(models)]
            env = dict(os.environ, ROBO_TAG=f"{args.tag}-{stamp}-{pid}")
            cmd = [
                PY, str(ROBO / "run_live.py"),
                "--arm", "embody",
                "--harness", args.harness,
                "--model", row["model"],
                "--start", "stand",
                "--seed", str(row["seed"]),
                "--duration-min", str(args.duration_min),
                "--fault-gap-s", str(row["fault_gap_s"]),
                "--firmware-at-s", str(row["firmware_at_s"][0]), str(row["firmware_at_s"][1]),
                "--wake-every-s", str(args.wake_every_s),
                "--warm-mind",
                "--craft", args.craft,
                "--llm-budget-usd", str(args.budget_per_robot),
            ]
            if args.bedrock:
                cmd += ["--bedrock"]
            if not args.no_exchange:
                cmd += ["--exchange-dir", str(exchange_dir), "--peer-id", pid, "--swarm-size", str(args.n)]
            lf = open(swarm_dir / f"{pid}.stdout.log", "w")
            p = subprocess.Popen(cmd, cwd=str(ROBO), env=env, stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
            procs.append((row, p, lf))
            time.sleep(0.75)

        print(f"[swarm] all {len(procs)} robots launched + relay running", flush=True)
        for row, p, lf in procs:
            rc = p.wait()
            lf.close()
            print(f"[swarm] {row['peer_id']} exited rc={rc}", flush=True)
    finally:
        if relay is not None:
            try:
                os.killpg(relay.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        relay_log.close()

    # Aggregate results
    rows = []
    for row in plan:
        pid = row["peer_id"]
        matches = sorted((ROBO / "results").glob(f"*{args.tag}-{stamp}-{pid}*"))
        res = None
        if matches and (matches[-1] / "results.json").is_file():
            res = json.loads((matches[-1] / "results.json").read_text())
        rows.append({"peer": row, "dir": str(matches[-1]) if matches else "", "result": res})
    relay_events = []
    rjp = swarm_dir / "relay.jsonl"
    if rjp.is_file():
        relay_events = [json.loads(ln) for ln in rjp.read_text().splitlines() if ln.strip()]
    summary = {
        "swarm_id": swarm_id,
        "exchange_accounts": sorted([e.name for e in exchange_dir.iterdir() if not e.name.startswith(".")]),
        "relay_deliveries": len(relay_events),
        "robots": rows,
    }
    (swarm_dir / "swarm_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    tot_prog = sum((r["result"] or {}).get("progress_m") or 0.0 for r in rows)
    tot_wp = sum((r["result"] or {}).get("waypoints") or 0 for r in rows)
    tot_cost = sum(((r["result"] or {}).get("usage") or {}).get("cost_usd") or 0.0 for r in rows)
    print(f"[swarm] DONE: total_progress={tot_prog:.2f}m total_wp={tot_wp} accounts={len(summary['exchange_accounts'])} deliveries={len(relay_events)} total_cost=${tot_cost:.2f}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
