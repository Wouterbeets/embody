#!/usr/bin/env python3
"""Work through a list of trials, a few at a time, writing one file per finished trial so that nothing is lost when the machine stops.

    survey.py JOBS.jsonl OUT_DIR [--workers 3]      a job: {"id", "body", "task", "kitchen", "scene", "cap_s"}, and "watch": true for tools/watch.py

A job whose result file exists is skipped, so running the same command again resumes. Several of these can share one folder: a job is
claimed first, so after a crash delete OUT_DIR/.claim-*. Lines added to JOBS while it runs are picked up.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "candidate/kitchen"))
import play  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("jobs")
ap.add_argument("out")
ap.add_argument("--workers", type=int, default=3)
a = ap.parse_args()
OUT, WATCH = Path(a.out), Path(__file__).resolve().with_name("watch.py")
OUT.mkdir(parents=True, exist_ok=True)
lock, taken = threading.Lock(), set()


def next_job():
    with lock:
        for line in Path(a.jobs).read_text().splitlines():
            if line.strip():
                j = json.loads(line)
                if j["id"] not in taken and not (OUT / f"{j['id']}.json").exists():
                    taken.add(j["id"])
                    try:
                        (OUT / f".claim-{j['id']}").touch(exist_ok=False)
                    except FileExistsError:
                        continue
                    return j


def work():
    while j := next_job():
        t0 = time.time()
        tmp = Path(tempfile.mkdtemp(prefix=f"survey-{j['id']}-"))
        visit = tmp / "visit"
        visit.mkdir()
        try:
            rec = play.visit(play.ready(j["body"], tmp), j["task"], j["kitchen"], j["scene"], visit, j["cap_s"],
                             WATCH if j.get("watch") else play.RUNNER)
            got = play.result(rec, j["task"], j["cap_s"]) if rec else {"no_scene": (visit / "world.log").read_text()[-600:]}
        except (SystemExit, Exception) as err:
            rec, got = None, {"machine_error": repr(err)}
        got = dict(j, body=Path(j["body"]).name, **{k: v for k, v in got.items() if k not in ("kitchen", "scene")},
                   total_s=round(time.time() - t0, 1), receipt=rec and {k: v for k, v in rec.items() if k != "body"})
        subprocess.run(["tar", "czf", str(OUT / f"{j['id']}.tgz"), "-C", str(visit), "--exclude=./view", "--exclude=./private/geoms-*", "."])
        part = OUT / f".{j['id']}.part"
        part.write_text(json.dumps(got, indent=1) + "\n")
        part.rename(OUT / f"{j['id']}.json")
        print(json.dumps({k: got.get(k) for k in ("id", "score", "held_s", "guards", "sim_s", "real_s", "load_s", "total_s", "reason", "body_error", "no_scene", "machine_error")}), flush=True)
        shutil.rmtree(tmp, ignore_errors=True)


ts = [threading.Thread(target=work) for _ in range(a.workers)]
for t in ts:
    t.start()
    time.sleep(3)
for t in ts:
    t.join()
