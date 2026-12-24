#!/usr/bin/env python3
"""One command: run.py --hh HARNESS_DIR --seeds 501 502 --out results/x.json [--arms ..] [--wall] [--delay S] [--bet B] ...
Appends one record per cell to --out. Wall-clock cells take /tmp/rt.lock; lockstep cells run at nice 5."""
import argparse, json, os, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = "/home/user/venv/bin/python"
E = "/home/user/embody"


def scan_log(path, seeds_state):
    """Wakes by reason, kept/missed, and false wakes (wakes outside the first undecodable packet)."""
    out = dict(wake_reasons={}, wake_ticks=[], promoted=[], rejected=0, log_mb=round(path.stat().st_size / 1e6, 1), bets=0, steps=0, gap_steps=0)
    last = None
    for line in path.open():
        e = json.loads(line)
        if e["name"] in ("embody.step", "embody.wake"):
            p = e["payload"]
            t = p["state"].get("t")
            out["steps"] += 1
            out["bets"] += p.get("bet") is not None
            out["gap_steps"] += last is not None and t != last + 1
            last = t
            if p.get("wake"):
                k = p["wake"]
                out["wake_reasons"][k] = out["wake_reasons"].get(k, 0) + 1
        elif e["name"] == "body.promoted":
            out["promoted"].append({**e["payload"], "before_t": last})
        elif e["name"] == "body.rejected":
            out["rejected"] += 1
    return out


def cell(a, seed, arm):
    rd = Path(a.rundir) / f"{Path(a.hh).name}-{a.tag}-{arm}-{seed}-{'lock' if not a.wall else 'wall'}"
    shutil.rmtree(rd, ignore_errors=True)
    shutil.copytree(HERE / (a.body or "body"), rd / "body", ignore=shutil.ignore_patterns("__pycache__"))
    mind = arm != "evo_only"
    (rd / "body/config.json").write_text(json.dumps({"use_evo": arm != "llm_only", "bet": a.bet, "resume": a.resume,
                                                     "undecodable": a.undecodable if mind else "zero"}) + "\n")
    env = {"SEED": seed, "SECONDS": a.seconds, "LOCKSTEP": int(not a.wall), "SEQ": int(a.seq), "EMBODY": E}
    cmd = [PY, "-m", "hh", "run", str(HERE / "world.py"), "--world-python", PY, "--world-ro", f"{E}:{E}", "--dir", str(rd), "--json",
           "--timeout", str(a.timeout)]
    for k, v in env.items():
        cmd += ["--world-env", f"{k}={v}"]
    if a.max_wakes:
        cmd += ["--max-wakes", str(a.max_wakes)]
    cmd += a.hh_arg
    if mind:
        cmd += ["--", *([PY, *a.mind.split()] if a.mind else [PY, str(HERE / "minds/scripted.py"), str(a.delay)])]
    cmd = ["flock", "/tmp/rt.lock", *(["chrt", "-r", "10"] if a.rt else []), *cmd] if a.wall else ["nice", "-n", "5", *cmd]
    t0 = time.time()
    p = subprocess.run(cmd, env={**os.environ, "PYTHONPATH": a.hh}, capture_output=True, text=True, cwd=HERE)
    (rd / "stderr.txt").write_text(p.stderr)
    r = {"hh": Path(a.hh).name, "tag": a.tag, "seed": seed, "arm": arm, "wall": a.wall, "delay": a.delay, "bet": a.bet, "undecodable": a.undecodable,
         "resume": a.resume, "hh_args": a.hh_arg, "mind": "relay" if a.mind else "scripted", "sched_rr": a.wall and a.rt, "load": os.getloadavg()[0], "host_s": round(time.time() - t0, 1)}
    got = [l for l in p.stderr.splitlines() if l.startswith("HHOUT ")]
    if not got:
        r["error"] = p.stderr[-1500:]
        print(json.dumps(r), flush=True)
        return r
    w = json.loads(got[-1][6:])
    r["win"] = [[x["up"], x["valid"]] for x in w.pop("windows")]
    r.update(w)
    try:
        s = json.loads(p.stdout)
        r.update({k: v for k, v in s.items() if k not in ("run_dir",)})
    except ValueError:
        r["hh_error"] = p.stderr[-1500:]
    r.update(scan_log(rd / "state/events.jsonl", None))
    print(f"{r['hh']} {a.tag} s{seed} {arm:10s} up={r['uptime_pct']} pre={r['pre_fw_uptime_pct']} post={r['post_fw_uptime_pct']} falls={r['falls']} "
          f"tilt={r['mean_upright_tilt_rad']} heat={r['max_thermal_load']} fresh={r['fresh_pct']} valid={r['valid_pct']} lat={r['lat_p50']}/{r['lat_p99']} "
          f"repair={r['repair_tick']} wakes={r.get('wakes')} {r['wake_reasons']} kept/missed={r.get('kept')}/{r.get('missed')} drop={r['dropped_frames']} log={r['log_mb']}MB host={r['host_s']}s", flush=True)
    if not a.keep:
        (rd / "state/events.jsonl").unlink()
    return r


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--hh", default="/home/user/hypothesis-harness")
    p.add_argument("--seeds", type=int, nargs="+", default=[501, 502])
    p.add_argument("--arms", nargs="+", default=["llm_only", "evo_only", "dual_stack"])
    p.add_argument("--seconds", type=float, default=60)
    p.add_argument("--wall", action="store_true")
    p.add_argument("--no-rt", dest="rt", action="store_false", help="wall-clock cells normally run SCHED_RR (chrt -r 10): this 4-core host is shared")
    p.add_argument("--delay", type=float, default=0)
    p.add_argument("--bet", default="clock")
    p.add_argument("--undecodable", default="empty", choices=["empty", "limp"])
    p.add_argument("--resume", action="store_true")
    p.add_argument("--seq", action="store_true")
    p.add_argument("--mind")
    p.add_argument("--body")
    p.add_argument("--timeout", type=float, default=300)
    p.add_argument("--max-wakes", type=int, default=0)
    p.add_argument("--hh-arg", action="append", default=[], help="extra hh flag, e.g. --hh-arg=--async")
    p.add_argument("--tag", default="base")
    p.add_argument("--rundir", default="/tmp/g1hard_runs")
    p.add_argument("--keep", action="store_true")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    out = Path(a.out)
    for seed in a.seeds:
        for arm in a.arms:
            rec = cell(a, seed, arm)
            rows = json.loads(out.read_text()) if out.exists() else []
            out.write_text("[\n" + ",\n".join(json.dumps(x) for x in rows + [rec]) + "\n]\n")
