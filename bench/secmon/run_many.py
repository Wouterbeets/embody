#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BENCH = Path(__file__).resolve().parent
ARMS = ("naked", "embody")


def latest_result(results: Path, arm: str, since: float) -> dict | None:
    best = None
    for d in results.glob(f"*-{arm}-*"):
        r = d / "results.json"
        if r.exists() and r.stat().st_mtime >= since and (best is None or r.stat().st_mtime > best.stat().st_mtime):
            best = r
    if best is None:
        return None
    rep = json.loads(best.read_text())
    rep["dir"] = best.parent.name
    return rep


def ensure_token(min_s: float) -> None:
    import os
    cred = Path.home() / ".claude" / ".credentials.json"
    left = lambda: json.loads(cred.read_text())["claudeAiOauth"]["expiresAt"] / 1000 - time.time()
    if left() >= min_s:
        return
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "HC_"))}
    subprocess.run(["claude", "-p", "--model", "claude-haiku-5-5", "--setting-sources", "project,local", "reply with: ok"],
                   env=env, cwd="/tmp", stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    print(f"[batch] refreshed host token, {left() / 3600:.1f}h left", flush=True)


def tally(rows: list[dict], metrics: list[str]) -> str:
    lines = []
    for arm in ARMS:
        parts = []
        for m in metrics:
            vals = [r[arm][m] for r in rows if r.get(arm) and isinstance(r[arm].get(m), (int, float))]
            if vals:
                sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
                parts.append(f"{m} mean={statistics.mean(vals):.2f} sd={sd:.2f} (n={len(vals)})")
        if parts:
            lines.append(f"{arm:7s} " + "  ".join(parts))
    wins = sum(1 for r in rows if r.get("naked") and r.get("embody") and r["embody"]["score"] > r["naked"]["score"])
    pairs = sum(1 for r in rows if r.get("naked") and r.get("embody"))
    lines.append(f"embody beats naked in {wins}/{pairs} pairs")
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description="Run naked/embody pairs back to back with rotating seeds.")
    p.add_argument("--pairs", type=int, default=10)
    p.add_argument("--seed-base", type=int, default=1000)
    p.add_argument("--max-total-usd", type=float, default=200.0, help="stop starting new pairs once spend reaches this")
    p.add_argument("--runner", default=str(BENCH / "run_live.py"), help="bench runner, e.g. ../robo/run_live.py")
    p.add_argument("--metrics", default="score,f1", help="results.json keys to tally (robo: score,uptime_pct,falls)")
    p.add_argument("--token-margin-s", type=float, default=5400.0, help="refresh the host OAuth token if it has less than this left")
    p.add_argument("--out", default="", help="batch jsonl (default results/batch-<stamp>.jsonl); reuse to resume")
    a, live_args = p.parse_known_args()

    runner = Path(a.runner).resolve()
    results = runner.parent / "results"
    metrics = [m for m in a.metrics.split(",") if m]
    out = Path(a.out) if a.out else results / f"batch-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for l in out.read_text().splitlines()] if out.exists() else []
    done_seeds = {r["seed"] for r in rows}
    spent = sum((r.get(arm) or {}).get("cost_usd", 0.0) for r in rows for arm in ARMS)
    print(f"[batch] {out} ({len(rows)} pairs already, ${spent:.2f} spent)", flush=True)

    for i in range(a.pairs):
        seed = a.seed_base + i
        if seed in done_seeds:
            continue
        if spent >= a.max_total_usd:
            print(f"[batch] stopping: spent ${spent:.2f} >= ${a.max_total_usd:.2f}", flush=True)
            break
        ensure_token(a.token_margin_s)
        since = time.time()
        procs = []
        for arm in ARMS:
            procs.append(subprocess.Popen([sys.executable, str(runner), "--arm", arm, "--seed", str(seed), *live_args]))
            time.sleep(2)
        for pr in procs:
            pr.wait()
        row = {"seed": seed, "finished": datetime.now(timezone.utc).isoformat()}
        for arm in ARMS:
            rep = latest_result(results, arm, since)
            if rep:
                row[arm] = {"dir": rep["dir"], **{m: rep.get(m) for m in metrics},
                            "first_connect_s": rep.get("first_connect_s"),
                            "cost_usd": rep.get("usage", {}).get("cost_usd", 0.0),
                            "llm_calls": rep.get("usage", {}).get("calls")}
                spent += row[arm]["cost_usd"]
        if not any(arm in row for arm in ARMS):
            print(f"[batch] seed {seed} produced no results; stopping (see the newest results/*/sandbox.log)", flush=True)
            break
        rows.append(row)
        with out.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(f"[batch] seed {seed} done, ${spent:.2f} spent\n{tally(rows, metrics)}", flush=True)

    print(f"[batch] final\n{tally(rows, metrics)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
