#!/usr/bin/env python3
"""robo reference controllers under hh (NOT the published 20/60/120-minute live-model setting).
  run.py --hh /home/user/hypothesis-harness --seeds 1 2 3 --out results/v0_lockstep.json
  run.py --hh none ...   parity control: no harness, all adapters pre-installed
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = Path("/home/user/embody/bench/robo")


def trial(a, bins, seed, ctrl):
    run = Path(tempfile.mkdtemp(prefix=f"robo_{seed}_{ctrl}_", dir=a.runs))
    body = run / "body"
    shutil.copytree(HERE / "body", body, ignore=shutil.ignore_patterns("__pycache__"))
    for b in bins.iterdir():
        shutil.copy2(b, body)
    (body / "ctrl.py").write_text(f"CTRL = {ctrl!r}\n")
    wenv = {"SEED": seed, "SECONDS_SIM": a.seconds, "FAULT_GAP_S": a.fault_gap_s, "LOCKSTEP": int(not a.wall),
            "FIRMWARE_AT_S": ",".join(map(str, a.firmware_at_s))}
    t0 = time.time()
    if str(a.hh) == "none":
        sys.path.insert(0, str(HERE))
        import mind
        p = body / "adapter.py"
        p.write_text(p.read_text().replace("    return None\n", (mind.V2 + mind.V3).lstrip("\n") + "    return None\n"))
        cmd = [sys.executable, str(HERE / "direct.py"), str(body), str(HERE / "world.py")]
        env = {**os.environ, **{k: str(v) for k, v in wenv.items()}}
    else:
        m = [sys.executable, a.mind] if a.mind else [sys.executable, str(HERE / "mind.py"), str(a.delay)]
        cmd = [sys.executable, "-m", "hh", "run", str(HERE / "world.py"), "--world-python", sys.executable,
               "--world-ro", "/home/user/embody:/home/user/embody", *[x for k, v in wenv.items() for x in ("--world-env", f"{k}={v}")],
               "--dir", str(run), "--max-wakes", str(a.max_wakes), "--timeout", str(a.timeout), "--json", *a.hh_arg, "--", *m]
        env = {**os.environ, "PYTHONPATH": str(a.hh)}
    print("+", run, file=sys.stderr, flush=True)
    p = subprocess.run(cmd, env=env, capture_output=True, text=True)
    m = re.search(r"^.*?RESULT (\{.*\})$", p.stderr, re.M)
    if not m:
        raise SystemExit(f"no result: {p.stdout[-500:]}\n{p.stderr[-3000:]}")
    row = json.loads(m[1])
    row.update(ctrl=ctrl, harness=str(a.hh), hh=json.loads(p.stdout) if p.stdout.strip() else None, cmd_wall_s=round(time.time() - t0, 1),
               hh_log=[l[:200] for l in p.stderr.splitlines() if l.startswith("[hh]")][-12:])
    ev = run / "state/events.jsonl"
    row["log_mb"] = round(ev.stat().st_size / 1e6, 1) if ev.exists() else None
    row["ticks_per_s"] = round(row["ticks"] / row["adapter"]["real_wall_s"])
    if not a.keep:
        shutil.rmtree(run, ignore_errors=True)
    print(seed, ctrl, "up", row["uptime_pct"], "falls", row["falls"], "prog", row["progress_m"], "wp", row["waypoints"], "WD", row["watchdog_trips"],
          "fresh", row["fresh_cmd_pct"], "hh", row["hh"] and {k: row["hh"].get(k) for k in ("wakes", "promotions", "kept", "missed")}, row["log_mb"], row["adapter"], flush=True)
    return row


p = argparse.ArgumentParser()
p.add_argument("--hh", type=Path, required=True)
p.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
p.add_argument("--ctrl", nargs="+", default=["stand", "ref_walk", "ref_ctrl"])
p.add_argument("--seconds", type=int, default=600)
p.add_argument("--fault-gap-s", type=float, default=240)
p.add_argument("--firmware-at-s", type=float, nargs="*", default=[200, 400])
p.add_argument("--wall", action="store_true")
p.add_argument("--delay", type=float, default=0)
p.add_argument("--mind")
p.add_argument("--max-wakes", type=int, default=0)
p.add_argument("--timeout", type=float, default=300)
p.add_argument("--hh-arg", action="append", default=[])
p.add_argument("--runs", default="/tmp")
p.add_argument("--keep", action="store_true")
p.add_argument("--out", type=Path, required=True)
a = p.parse_args()
bins = Path(tempfile.mkdtemp())
for c in ("ref_walk", "ref_ctrl"):
    subprocess.run(["cc", "-O2", "-w", BENCH / f"baselines/{c}.c", "-lm", "-o", bins / c], check=True)
rows = []
for s in a.seeds:
    for c in a.ctrl:
        rows.append(trial(a, bins, s, c))
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps({"harness": str(a.hh), "mode": "wall" if a.wall else "lockstep", "runs": rows}, indent=1) + "\n")
