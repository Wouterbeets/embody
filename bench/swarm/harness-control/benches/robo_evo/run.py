#!/usr/bin/env python3
"""robo_evo under hh. Example:
  run.py --hh /home/user/hypothesis-harness --seeds 401 402 --out results/v0_lockstep.json
  run.py --hh ... --wall --delay 4.5 --seeds 401 --arms dual_stack --out ...
"""
import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = Path("/home/user/embody/bench")
ARMS = {"llm_only": (True, False), "evo_only": (False, True), "dual_stack": (True, True)}


def seed_body(body, arm, wake_on, walker, clock):
    shutil.rmtree(body, ignore_errors=True)
    shutil.copytree(HERE / "body", body, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(BENCH / "robo_evo/control.py", body)
    shutil.copy2(walker, body / "walker")
    enabled, learn = ARMS[arm]
    (body / "arm.py").write_text(f"LEARN = {learn}\nWAKE_ON_LOSS = {wake_on if enabled else None!r}\nCLOCK = {clock!r}\n")


def trial(a, walker, seed, arm):
    run = Path(tempfile.mkdtemp(prefix=f"robo_evo_{seed}_{arm}_", dir=a.runs))
    seed_body(run / "body", arm, a.wake_on, walker, a.clock)
    mind = [] if arm == "evo_only" else [sys.executable, a.mind or str(HERE / "mind.py")] + ([] if a.mind else [str(a.delay)])
    cmd = [sys.executable, "-m", "hh", "run", str(HERE / "world.py"), "--world-python", sys.executable,
           "--world-ro", "/home/user/embody:/home/user/embody", "--world-env", f"SEED={seed}",
           "--world-env", f"SECONDS_SIM={a.seconds}", "--world-env", f"LOCKSTEP={int(not a.wall)}", "--world-env", f"CONFLATE={int(a.conflate)}",
           "--dir", str(run), "--max-wakes", str(a.max_wakes), "--timeout", str(a.timeout), "--json", *a.hh_arg, "--", *mind]
    env = {**os.environ, "PYTHONPATH": str(a.hh)}
    if str(a.hh) == "none":  # parity control: no harness, mapping pre-installed (except evo_only)
        if arm != "evo_only":
            SCRIPT = eval(re.search(r"SCRIPT = (\{.*?\})", (HERE / "mind.py").read_text(), re.S)[1])
            f = run / "body/propose.py"
            f.write_text(f.read_text().replace("\nMAPPING = None\n", f"\nMAPPING = {SCRIPT!r}\n"))
        cmd = [sys.executable, str(HERE / "direct.py"), str(run / "body"), str(HERE / "world.py")]
        env = {**os.environ, "SEED": str(seed), "SECONDS_SIM": str(a.seconds), "LOCKSTEP": str(int(not a.wall))}
    if not a.quiet:
        print("+", run, file=sys.stderr, flush=True)
    t0, load0 = time.time(), os.getloadavg()[0]
    if a.wall:  # one real-time run at a time on this box
        lock = open("/tmp/rt.lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX)
        load0 = os.getloadavg()[0]
        t0 = time.time()
    p = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if a.wall:
        lock.close()
    m = re.search(r"^.*?RESULT (\{.*\})$", p.stderr, re.M)
    if not m:
        raise SystemExit(f"no result: {p.stdout[-500:]}\n{p.stderr[-3000:]}")
    row = json.loads(m[1])
    try:
        hh = json.loads(p.stdout)
    except ValueError:
        hh = {"raw": p.stdout[-500:]}
    ev = run / "state/events.jsonl"
    hh["log_mb"] = round(ev.stat().st_size / 1e6, 1) if ev.exists() else None
    minds = []
    if ev.exists():
        with ev.open() as f:
            for line in f:
                if '"name":"body.' in line[:200]:
                    minds.append({k: v for k, v in json.loads(line)["payload"].items()})
    hh["mind_events"] = minds[:20]
    hh["wake_packets"] = []
    for w in sorted((run / "history").glob("wake_*.json"))[:20]:
        d = json.loads(w.read_text())
        hh["wake_packets"].append({"reason": d.get("reason"), "tick": d["state"].get("tick"), "bytes": w.stat().st_size})
    row.update(arm=arm, conflate=a.conflate, wake_on=a.wake_on, mind="none" if arm == "evo_only" else (a.mind or f"scripted+{a.delay}s"),
               hh=hh, harness=str(a.hh), load1=[round(load0, 1), round(os.getloadavg()[0], 1)], cmd_wall_s=round(time.time() - t0, 1),
               hh_log=[l for l in p.stderr.splitlines() if l.startswith("[hh]")][-14:])
    row["hh_log"] = [l[:240] for l in row["hh_log"]]
    if not a.keep:
        shutil.rmtree(run, ignore_errors=True)
    print(seed, arm, "up", row["uptime_pct"], "falls", row["falls"], "x", round(row["max_x"], 1), "recov", row["recovered"],
          "repair", row["repair_tick"], "wakes", hh.get("wakes"), "kept/miss", hh.get("kept"), hh.get("missed"), row["adapter"], flush=True)
    return row


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--hh", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs="+", default=[401, 402])
    p.add_argument("--arms", nargs="+", choices=list(ARMS), default=list(ARMS))
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--wall", action="store_true", help="real 500 Hz instead of lockstep (takes /tmp/rt.lock per run)")
    p.add_argument("--conflate", action="store_true", help="world-side drain-to-latest workaround (see world.py)")
    p.add_argument("--delay", type=float, default=0, help="scripted mind thinking time, seconds")
    p.add_argument("--mind", help="mind script instead of mind.py (e.g. tools/relay_mind.py)")
    p.add_argument("--wake-on", choices=["empty", "error", "miss"], default="empty")
    p.add_argument("--clock", choices=["exact", "min"], default="exact", help="bet on the next tick, or on any later one")
    p.add_argument("--max-wakes", type=int, default=1, help="bench limit: mind_per_day=1; 0 = unlimited")
    p.add_argument("--timeout", type=float, default=30)
    p.add_argument("--hh-arg", action="append", default=[], help="extra hh run option (repeatable)")
    p.add_argument("--runs", default="/tmp")
    p.add_argument("--keep", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    walker = Path(tempfile.mkdtemp()) / "walker"
    subprocess.run(["cc", "-O2", BENCH / "robo/baselines/ref_walk.c", "-lm", "-o", walker], check=True)
    rows = []
    for seed in a.seeds:
        for arm in a.arms:
            rows.append(trial(a, walker, seed, arm))
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(json.dumps({"harness": str(a.hh), "mode": "wall" if a.wall else "lockstep", "runs": rows}, indent=1) + "\n")


if __name__ == "__main__":
    main()
