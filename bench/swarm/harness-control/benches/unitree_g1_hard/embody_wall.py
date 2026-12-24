#!/usr/bin/env python3
"""The bench's own run.py on embody's own runtime, with its scripted mapping handed over after DELAY seconds (env), dual_stack alone.
Needs EMBODY_BIN and SELF_BIN. embody_wall.py SEEDS.. --out FILE"""
import json, os, sys
from pathlib import Path
E = os.environ.get("EMBODY", "/home/user/embody")
sys.path.insert(0, f"{E}/bench/unitree_g1_hard")
import run
orig = run.mind_script
run.mind_script = lambda *a: orig(*a).replace("live = False\n", f"live = False\ntime.sleep({float(os.environ.get('DELAY', 5))})\n", 1)
if os.environ.get("WORLD") == "adapter":  # the world as the harness gets it: a short queue, whole lines dropped when it is full
    here = Path(__file__).resolve().parent
    run.world_wrapper = lambda seed, seconds, f: (f"#!/bin/sh\nSEED={seed} SECONDS={seconds} LOCKSTEP=0 EMBODY={E} exec {sys.executable} -u {here}/world.py 2>{f}.err\n")
    arm = run.run_arm
    def run_arm(seed, *a):
        import re
        real = Path.exists
        def exists(p, **k):
            if p.name == "world.json" and not real(p) and real(Path(f"{p}.err")):
                got = [l for l in Path(f"{p}.err").read_text().splitlines() if l.startswith("HHOUT ")]
                if got: p.write_text(got[-1][6:])
            return real(p, **k)
        Path.exists = exists
        try: return arm(seed, *a)
        finally: Path.exists = real
    run.run_arm = run_arm
out = sys.argv[-1]; rows = json.loads(Path(out).read_text()) if Path(out).exists() else []
for seed in map(int, sys.argv[1:-2]):
    r = run.run_arm(seed, "dual_stack", float(os.environ.get("SECONDS_SIM", 60)), False, "", ""); r.pop("windows", None); r["world"] = os.environ.get("WORLD", "original"); r["delay"] = os.environ.get("DELAY", "5"); rows.append(r)
    print(seed, "d", r["delay"], *(r.get(k) for k in ("uptime_pct", "pre_fw_uptime_pct", "post_fw_uptime_pct", "falls", "latency_ms", "late", "missing", "repair_tick", "lat_p50", "lat_p99", "fresh_pct", "dropped_frames")), flush=True)
    Path(out).write_text(json.dumps(rows, indent=1))
