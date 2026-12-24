#!/usr/bin/env python3
"""One command: run.py --hh DIR --body body/s1_sysid [--seeds 1] [--duration 60] --out results/x.json
Mind = `cp` of a frozen body (the live mind's saved revision) on the first `empty` wake; use --mind relay for a live one."""
import argparse, json, os, shutil, subprocess, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; PY = "/home/user/venv/bin/python"
p = argparse.ArgumentParser()
p.add_argument("--hh", default="/home/user/hypothesis-harness"); p.add_argument("--seeds", default="1")
p.add_argument("--body", default="body/s1_sysid"); p.add_argument("--duration", type=float, default=60)
p.add_argument("--out", default="results/out.json"); p.add_argument("--mind", default="cp")
p.add_argument("--max-wakes", type=int, default=1); p.add_argument("--lockstep", default="1")
p.add_argument("--subjects", default="plan,skill"); p.add_argument("--bench", default=H.name); p.add_argument("--dir", default="/tmp/hhruns")
p.add_argument("--keep-log", action="store_true"); p.add_argument("--extra", default="")
a = p.parse_args(); rows = []
for seed in a.seeds.split(","):
    run = Path(a.dir) / f"{a.bench}_{Path(a.body).name}_{Path(a.hh).name}_s{seed}"; shutil.rmtree(run, ignore_errors=True)
    run.mkdir(parents=True)
    env = dict(BENCH=a.bench, SEED=seed, DURATION_S=a.duration, LOCKSTEP=a.lockstep, SUBJECTS=a.subjects)
    cmd = [PY, "-m", "hh", "run", str(H / "world.py"), "--world-python", PY, "--world-ro", "/home/user/embody:/home/user/embody",
           "--dir", str(run), "--json", "--max-wakes", str(a.max_wakes), "--timeout", "3000", *a.extra.split()]
    for k, v in env.items(): cmd += ["--world-env", f"{k}={v}"]
    if a.mind == "cp":
        script = run / "mind.py"   # a file, because hh stats every mind argument as a path (long ones crash it)
        files = {f.name: f.read_text() for f in (H / a.body).glob("*.py")}
        script.write_text("import sys\nsys.stdin.read()\nfor n, t in " + repr(files) + ".items(): open('/work/' + n, 'w').write(t)\n")
        mind = [PY, str(script)]
    else:
        mind = [PY, "/home/user/swarm/tools/relay_mind.py"]
    t = time.time()
    r = subprocess.run([*(["nice", "-n", "5"] if a.lockstep == "1" else []), *cmd, "--", *mind], env={**os.environ, "PYTHONPATH": a.hh, "PYTHONDONTWRITEBYTECODE": "1"},
                       capture_output=True, text=True)
    summ = [l for l in r.stderr.splitlines() if l.startswith("SUMMARY ")]
    try: hh = json.loads(r.stdout[r.stdout.index("{"):])
    except ValueError: hh = {"error": r.stderr[-3000:]}
    log = run / "state/events.jsonl"
    rows.append(dict(seed=int(seed), version=a.hh, body=a.body, mind=a.mind, wall_s=round(time.time() - t, 1), harness=hh,
                     bench=json.loads(summ[-1][8:]) if summ else None, log_bytes=log.stat().st_size if log.exists() else 0,
                     stderr_tail=[l[:400] for l in r.stderr.splitlines() if not l.startswith("SUMMARY ")][-6:]))
    b = rows[-1]["bench"] or {}
    err = run / "history/reflex.err"
    m = [l for l in err.read_text().splitlines() if l.startswith("MAP ")] if err.exists() else []
    if m: rows[-1]["recovered_map"] = json.loads(m[-1][4:])
    print(json.dumps({"seed": seed, "wall_s": rows[-1]["wall_s"], "log_MB": round(rows[-1]["log_bytes"] / 1e6, 1),
          "hh": {k: hh.get(k) for k in ("steps", "wakes", "kept", "missed", "promotions", "error")},
          "bench": {k: b.get(k) for k in ("ticks", "stage", "stages_done", "max_com_z", "max_stand_hold_s", "uptime_pct", "fresh_cmd_pct", "hh")}}), flush=True)
    if not a.keep_log and log.exists(): log.unlink()
Path(H / a.out).write_text(json.dumps(rows, indent=1))
