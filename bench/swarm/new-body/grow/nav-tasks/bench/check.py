#!/usr/bin/env python3
"""One command for every skill: its own one-minute test, then its saved failures in the scoring runner.

    python check.py                     all skills        python check.py drawer faucet     only these
    python check.py --tests             only the one-minute tests                --runs     only the visits

cases.json: {"drawer": {"test": "command, exit code 0 is a pass", "cases": [[layout, seed, "OpenDrawer,CloseDrawer", cap_s], ...], "known": [[layout, seed]]}}
A case passes when every task is held without a fall. `known` cases may fail: they are run and shown, and do not turn the check red.
Rooms 6, 12, 18 ... 60 are refused. Two visits at a time (16 GB). EMBODY_KIT and SIM_PYTHON say where the runner lives.
"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT, PY = os.environ.get("EMBODY_KIT", str(HERE / "kitchen")), os.environ.get("SIM_PYTHON", "/home/user/sim/venv/bin/python")
BODY, OUT = os.environ.get("BODY", str(HERE / "body")), Path(os.environ.get("OUT", "/tmp/check"))
ENV = {**os.environ, "MUJOCO_GL": "egl", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}


def visit(job):
    skill, (layout, seed, tasks, cap), known = job
    if layout % 6 == 0:
        return skill, layout, seed, known, None, "closed room"
    out = OUT / f"{skill}-{layout}-{seed}"
    subprocess.run(["rm", "-rf", str(out)])
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(f"{out}.log", "w") as log:
        subprocess.run([PY, f"{KIT}/visit_senses.py", "--body", BODY, "--layout", str(layout), "--seed", str(seed), "--tasks", tasks, "--cap-s", str(cap), "--senses", "lidar",
                        "--out", str(out)], stdout=log, stderr=log, env=ENV)
    try:
        r = json.loads((out / "receipt.json").read_text())
    except (OSError, ValueError):
        return skill, layout, seed, known, None, f"no receipt, see {out}.log"
    why = " ".join(f"{t} {h['took_s']} s" for t, h in r["holds"].items())
    if r["stuck_on"]:
        misses = [json.loads(l)["payload"] for l in open(out / "state/events.jsonl") if '"work.miss"' in l]
        why += f" | stuck on {r['stuck_on']}: " + "; ".join(f"{m['phase']}: {m['why']}" for m in misses[-3:])
    return skill, layout, seed, known, r["held"] == len(r["tasks"]) and not r["falls"], why + (f" | {r['falls']} falls" if r["falls"] else "")


if __name__ == "__main__":
    names, table = [a for a in sys.argv[1:] if a[0] != "-"], json.loads((HERE / "cases.json").read_text())
    table, bad, t0 = {k: v for k, v in table.items() if not names or k in names}, 0, time.time()
    if "--runs" not in sys.argv:
        for skill, c in table.items():
            if c.get("test"):
                r = subprocess.run(c["test"], shell=True, cwd=HERE, env={**ENV, "BODY": BODY}, capture_output=True, text=True)
                bad += r.returncode != 0
                print("ok  " if r.returncode == 0 else "FAIL", f"{skill:8} test", ((r.stdout + r.stderr).strip().splitlines() or [""])[-1][:160], flush=True)
    if "--tests" not in sys.argv:
        jobs = [(k, case, case[:2] in c.get("known", [])) for k, c in table.items() for case in c["cases"]]
        with ThreadPoolExecutor(2) as pool:
            for skill, layout, seed, known, ok, why in pool.map(visit, jobs):
                bad += ok is not True and not known
                print("ok  " if ok else "known" if known else "FAIL", f"{skill:8} room {layout} seed {seed}", why, flush=True)
    print(f"{bad} new failures, {time.time() - t0:.0f} s")
    sys.exit(bad > 0)
