"""Run versions x worlds x seeds on a small pool; append rows to a JSONL file and skip rows already there.
Usage: sweep.py OUT VERSIONS WORLDS SEED_FROM SEED_TO [JOBS].  A version named X+live is tree X run with --live."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

here = Path(__file__).resolve().parent
out, versions, worlds, lo, hi = Path(sys.argv[1]), sys.argv[2].split(","), sys.argv[3].split(","), *map(int, sys.argv[4:6])
jobs = int(sys.argv[6]) if len(sys.argv) > 6 else 4
have = {(r["version"], r["world"], r["seed"]) for r in map(json.loads, out.read_text().splitlines())} if out.exists() else set()


def run(job):
    v, w, s = job
    tree, _, live = v.partition("+")
    cmd = [sys.executable, "-W", "ignore", str(here / "one.py"), str(here / os.environ.get("TREES", "trees") / tree), v, w, str(s)]
    res = subprocess.run(cmd + (["--live"] if live else []), capture_output=True, text=True)
    return res.stdout.splitlines()[-1] if res.stdout else json.dumps(
        {"version": v, "world": w, "seed": s, "score": 0.0, "crash": res.stderr[-300:]})


todo = [(v, w, s) for w in worlds for s in range(lo, hi) for v in versions if (v, w, s) not in have]
with ThreadPoolExecutor(jobs) as pool, out.open("a") as fh:
    for row in pool.map(run, todo):
        fh.write(row + "\n")
        fh.flush()
