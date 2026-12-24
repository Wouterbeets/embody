#!/usr/bin/env python3
"""Play single kitchen tasks with the frozen visit.py, two at a time, one result file per finished trial.

    trials.py JOBS.jsonl OUT_DIR [--workers 2]     a job: {"id", "body", "task", "kitchen"}, and optionally "cap_s"

A job whose result file exists is skipped, so the same command resumes after an interruption. The jobs file is read again
before each trial, so jobs can be added while it runs. Bodies are used as they are, compiled files included.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

EMBODY = Path(os.environ.get("EMBODY", "/home/user/embody"))
SIM = Path(os.environ.get("SIM", "/home/user/sim"))
VISIT = EMBODY / "bench/swarm/kitchens/setup/visit.py"
HELD_OUT = frozenset(range(6, 61, 6))
CHAIN = ("OpenDrawer", "CloseDrawer", "TurnOnSinkFaucet", "StartCoffeeMachine", "OpenMicrowave", "TurnOnMicrowave", "OpenCabinet",
         "PickPlaceCounterToSink")


def play(job, out):
    if job["kitchen"] in HELD_OUT:
        raise ValueError(f"kitchen {job['kitchen']} is held out")
    tmp = Path(tempfile.mkdtemp(prefix=f"{job['id']}-"))
    visit, t0 = tmp / "visit", time.time()
    visit.mkdir()
    cmd = [SIM / "venv/bin/python", VISIT, "--body", job["body"], "--layout", job["kitchen"], "--seed", 777 + 100 * CHAIN.index(job["task"]),
           "--tasks", job["task"], "--cap-s", job.get("cap_s", 90), "--out", visit, "--floor", "fixed"]
    with open(visit / "world.log", "w") as log:
        subprocess.run([str(c) for c in cmd], stdout=log, stderr=log, env=dict(os.environ, MUJOCO_GL="egl", EMBODY=str(EMBODY)))
    receipt = visit / "receipt.json"
    got = dict(job, body=Path(job["body"]).name, total_s=round(time.time() - t0, 1))
    if receipt.exists():
        got["receipt"] = {k: v for k, v in json.loads(receipt.read_text()).items() if k != "body"}
    else:
        got["no_scene"] = (visit / "world.log").read_text()[-800:]
    subprocess.run(["tar", "czf", str(out / f"{job['id']}.tgz"), "-C", str(visit), "--exclude=./view", "."], check=True)
    part = out / f".{job['id']}.part"
    part.write_text(json.dumps(got, indent=1) + "\n")
    part.rename(out / f"{job['id']}.json")
    shutil.rmtree(tmp, ignore_errors=True)
    r = got.get("receipt", {})
    print(job["id"], {k: r.get(k) for k in ("held", "falls", "invalid", "sim_s", "real_s", "reason")}, got.get("no_scene", ""), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jobs", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    lock, taken = threading.Lock(), set()

    def next_job():
        with lock:
            for line in a.jobs.read_text().splitlines():
                job = json.loads(line)
                if job["id"] not in taken and not (a.out / f"{job['id']}.json").exists():
                    taken.add(job["id"])
                    return job

    def work():
        while job := next_job():
            try:
                play(job, a.out)
            except Exception as err:
                print(job["id"], "failed:", repr(err), flush=True)

    threads = [threading.Thread(target=work) for _ in range(a.workers)]
    for t in threads:
        t.start()
        time.sleep(3)
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
