#!/usr/bin/env python3
"""Work through single-task trials, a few at a time, one result file per trial, so that a stopped machine loses little.

    run.py JOBS.jsonl OUT_DIR [--workers 3] [--stay] [--copy-to DIR]

A claim left behind by a killed run (OUT_DIR/live/ID.claim) must be removed by hand.
A job: {"id", "body", "task", "kitchen", "scene", "cap_s", "style"?, "mind"?, "box"?, "open"?}. "mind" is list or nolist, "box" the folder its letters go through, "open" (m) starts with the drawer partly open: see watch.py. The style decides the handles: practice kitchens in the style of Kitchen 38 have small round knobs.
Only Q13's practice kitchens and styles are allowed. Finished jobs are skipped; lines added to JOBS while it runs are picked up; OUT_DIR/stop ends it.
Every visit lives in OUT_DIR/live/ID while it runs, so a mind can read its log and answer through state/inbox.
"""
import argparse, json, os, shutil, subprocess, sys, threading, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Q13-kitchen-track/candidate/kitchen"))
import play  # noqa: E402
ap = argparse.ArgumentParser(); ap.add_argument("jobs"); ap.add_argument("out"); ap.add_argument("--workers", type=int, default=3)
ap.add_argument("--stay", action="store_true", help="wait for new lines instead of ending"); ap.add_argument("--copy-to", help="also put every result here")
a = ap.parse_args()
OUT = Path(a.out).resolve(); (OUT / "live").mkdir(parents=True, exist_ok=True)
lock, taken = threading.Lock(), set()


def next_job():
    with lock:
        if (OUT / "stop").exists():
            return None
        try:
            jobs = [json.loads(line) for line in Path(a.jobs).read_text().splitlines() if line.strip()]
        except (OSError, ValueError):       # a list that is just being written
            return None
        for j in jobs:
            if j["id"] not in taken and not (OUT / f"{j['id']}.json").exists():
                try:
                    (OUT / "live" / f"{j['id']}.claim").touch(exist_ok=False)       # several runners may share one list
                except FileExistsError:
                    continue
                assert {j["kitchen"], j.get("style", j["kitchen"])} <= set(play.PRACTICE), f"{j['id']}: not practice"
                taken.add(j["id"])
                return j


def work():
    while (j := next_job()) or a.stay and not (OUT / "stop").exists():
        if not j:
            time.sleep(5)
            continue
        tmp, t0 = OUT / "live" / j["id"], time.time()
        shutil.rmtree(tmp, ignore_errors=True); (tmp / "visit").mkdir(parents=True)
        visit = tmp / "visit"
        try:
            body = play.ready(j["body"], tmp)
            with open(visit / "world.log", "w") as log:
                subprocess.run([str(play.SIM / "venv/bin/python"), str(HERE / "watch.py"), "--body", str(body), "--layout", str(j["kitchen"]), "--style", str(j.get("style", j["kitchen"])),
                                "--seed", str(j["scene"]), "--tasks", j["task"], "--cap-s", str(j["cap_s"]), "--out", str(visit)],
                               stdout=log, stderr=log, env=dict(os.environ, MUJOCO_GL="egl", EMBODY=str(play.EMBODY), MIND=j.get("mind", ""), MINDBOX=j.get("box", ""), OPEN=str(j.get("open", ""))))
            f = visit / "receipt.json"
            rec = json.loads(f.read_text()) if f.exists() else None
            got = play.result(rec, j["task"], j["cap_s"]) if rec else {"no_scene": (visit / "world.log").read_text()[-600:]}
        except (SystemExit, Exception) as err:
            got = {"machine_error": repr(err)}
        got = {**j, "body": Path(j["body"]).name, **{k: v for k, v in got.items() if k not in ("kitchen", "scene")}, "total_s": round(time.time() - t0)}
        subprocess.run(["tar", "czf", str(OUT / f"{j['id']}.tgz"), "-C", str(visit), "--exclude=./view", "--exclude=./private/geoms-*", "--exclude=./private/contacts.tsv", "."])
        (OUT / f"{j['id']}.json").write_text(json.dumps(got, indent=1) + "\n")
        for ext in ("tgz", "json") if a.copy_to else ():
            shutil.copyfile(OUT / f"{j['id']}.{ext}", Path(a.copy_to) / f"{j['id']}.{ext}")
        print(json.dumps({k: got.get(k) for k in ("id", "held_s", "guards", "sim_s", "total_s", "reason", "no_scene", "machine_error")}), flush=True)
        shutil.rmtree(tmp, ignore_errors=True)
        (OUT / "live" / f"{j['id']}.claim").unlink(missing_ok=True)


ts = [threading.Thread(target=work) for _ in range(a.workers)]
for t in ts:
    t.start(); time.sleep(3)
for t in ts:
    t.join()
