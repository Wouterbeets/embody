import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "vendor"))

from life import EVAL_SEEDS, run_trial
import stand_core
from world import INIT_Q


def seeds_of(spec):
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def pd_hold(o):
    return [max(-1.0, min(1.0, 3.0 * (INIT_Q[i] - o["q"][i]) - 0.1 * o["dq"][i])) for i in range(12)]


REFS = {
    "zero_torque": (lambda s: np.zeros(12, np.float32), False),
    "scripted_stand_core_100hz": (stand_core.torques, True),
    "handwritten_pd_hold_init_100hz": (pd_hold, True),
}


def references(run, eval_s):
    p = run / "references.json"
    ref = json.loads(p.read_text()) if p.exists() else {}
    for name, (pol, raw) in REFS.items():
        if name not in ref:
            ref[name] = [run_trial(pol, sd, eval_s, raw=raw) for sd in EVAL_SEEDS]
    p.write_text(json.dumps(ref, indent=1))
    return ref


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tag", default="bench")
    p.add_argument("--arms", default="ABCD")
    p.add_argument("--seeds", default="1-8")
    p.add_argument("--budget-s", type=float, default=600.0)
    p.add_argument("--eval-s", type=float, default=20.0)
    p.add_argument("--jobs", type=int, default=20)
    p.add_argument("--set", action="append", default=[])
    p.add_argument("--run", default="")
    p.add_argument("--no-eval-mpc", action="store_true")
    a = p.parse_args()
    seeds = seeds_of(a.seeds)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run = Path(a.run) if a.run else HERE / "results" / f"{stamp}-{a.tag}"
    run.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONHASHSEED="0")
    plan = {"argv": sys.argv, "python": py, "seeds": seeds, "arms": a.arms, "budget_s": a.budget_s,
            "eval_s": a.eval_s, "eval_seeds": EVAL_SEEDS, "set": a.set, "started": stamp}
    (run / "plan.json").write_text(json.dumps(plan, indent=1))
    jobs = []
    for arm in sorted(a.arms, key=lambda x: x != "D"):
        for sd in seeds:
            out = run / f"{arm}-{sd:02d}"
            if (out / "life.json").exists():
                continue
            cmd = [py, "-B", str(HERE / "life.py"), "--arm", arm, "--seed", str(sd), "--budget-s", str(a.budget_s),
                   "--out", str(out), "--eval-s", str(a.eval_s)]
            if arm == "D":
                cmd += ["--swarm-dir", str(run / "swarm"), "--swarm-n", str(len(seeds))]
            if a.no_eval_mpc:
                cmd.append("--no-eval-mpc")
            for kv in a.set:
                cmd += ["--set", kv]
            jobs.append((arm, sd, out, cmd))
    t0 = time.time()
    live = []
    if any(j[0] == "D" for j in jobs) and a.jobs < len(seeds):
        raise SystemExit("--jobs must be >= swarm size so all swarm robots run concurrently")
    while jobs or live:
        while jobs and len(live) < a.jobs:
            arm, sd, out, cmd = jobs.pop(0)
            out.mkdir(parents=True, exist_ok=True)
            log = open(out / "stdout.log", "w")
            live.append((arm, sd, subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env), log))
        for item in list(live):
            arm, sd, pr, log = item
            if pr.poll() is not None:
                log.close()
                live.remove(item)
                print(f"[{time.time() - t0:7.1f}s] {arm}-{sd:02d} rc={pr.returncode}", flush=True)
        time.sleep(1.0)
    refs = references(run, a.eval_s)
    print(json.dumps({k: round(float(np.mean([x["feet_only_stand_s"] for x in v])), 3) for k, v in refs.items()}))
    print(f"run dir {run}  wall {time.time() - t0:.1f}s")
    subprocess.call([py, "-B", str(HERE / "aggregate.py"), str(run)], env=env)


if __name__ == "__main__":
    main()
