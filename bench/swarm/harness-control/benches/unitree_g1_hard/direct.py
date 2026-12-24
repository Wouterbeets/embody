#!/usr/bin/env python3
"""The same world and body in real time without the harness: what this machine allows at best.
direct.py --seeds 501 502 --delay 5 [--swap] [--child] [--lag MS] [--repeat N] --out FILE
--swap    forget the tuner's state when the repair lands, as a body swap does
--resume  with --swap: take the last trim back from the world's echo
--child   the body answers from its own process, one more pipe each way, as under the harness
--lag     extra milliseconds before every answer"""
import argparse, fcntl, json, os, select, shutil, subprocess, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
E = "/home/user/embody"
M = {"status": "telemetry.state", "rpy": "telemetry.imu.euler", "gyro": "telemetry.imu.omega", "vel": "telemetry.base.vxyz",
     "com_rel": "telemetry.base.com_offset", "q": "telemetry.actuators.pos", "dq": "telemetry.actuators.vel"}


def load(body):
    for m in ("propose", "control", "bets"): sys.modules.pop(m, None)
    sys.path.insert(0, str(body)); import propose; sys.path.pop(0)
    return propose


def child(body):
    p = load(body)
    for line in sys.stdin:
        r = json.loads(line)
        if "map" in r: p.MAPPING = r["map"]; continue
        print(json.dumps(p.propose(r)), flush=True)


def cell(a, seed):
    d = Path(tempfile.mkdtemp()) / "body"; shutil.copytree(HERE / "body", d)
    (d / "config.json").write_text(json.dumps({"use_evo": True, "bet": "min", "resume": a.resume, "undecodable": "empty"}))
    env = {**os.environ, "SEED": str(seed), "SECONDS": str(a.seconds), "LOCKSTEP": "0", "EMBODY": E, "PYTHONPATH": str(HERE)}
    w = subprocess.Popen([sys.executable, "-u", str(HERE / "world.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=d)
    fd, buf, blind, fixed = w.stdout.fileno(), b"", None, False
    if a.child:
        c = subprocess.Popen([sys.executable, "-u", __file__, "--body", str(d)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        ask = lambda s, raw: (c.stdin.write(raw + b"\n"), c.stdin.flush(), json.loads(c.stdout.readline()))[2]
    else:
        body = load(d); ask = lambda s, raw: body.propose(s)
    while True:
        chunk = os.read(fd, 1 << 20)
        if not chunk: break
        buf += chunk
        if b"\n" not in buf: continue
        *lines, buf = buf.split(b"\n"); s = json.loads(lines[-1])
        r = ask(s, lines[-1])
        now = time.monotonic()
        if not r and blind is None: blind = now
        if blind and not fixed and now - blind > a.delay:
            fixed = True
            if a.child: c.stdin.write(json.dumps({"map": M}).encode() + b"\n"); c.stdin.flush()
            elif a.swap: (d / "mapping.json").write_text(json.dumps(M)); body = load(d)
            else: body.MAPPING = M
            r = ask(s, lines[-1])
        if a.lag: 
            end = time.perf_counter() + a.lag / 1e3
            while time.perf_counter() < end: pass
        try: w.stdin.write((json.dumps(r["balance"]["act"] if r else None) + "\n").encode()); w.stdin.flush()
        except BrokenPipeError: break
    out = [l for l in w.stderr.read().decode().splitlines() if l.startswith("HHOUT ")]; w.wait()
    x = json.loads(out[-1][6:]); x.pop("windows"); x.update(seed=seed, delay=a.delay, swap=a.swap, resume=a.resume, child=a.child, lag=a.lag)
    if a.child: c.kill()
    print(f"s{seed} d{a.delay} swap={a.swap} resume={a.resume} child={a.child} lag={a.lag} up={x['uptime_pct']} pre={x['pre_fw_uptime_pct']} post={x['post_fw_uptime_pct']} falls={x['falls']} fresh={x['fresh_pct']} lat={x['lat_p50']}/{x['lat_p99']} missing={x.get('missing')}", flush=True)
    return x


p = argparse.ArgumentParser(); A = p.add_argument
A("--seeds", type=int, nargs="+", default=[501, 502]); A("--delay", type=float, default=5); A("--seconds", type=float, default=60); A("--lag", type=float, default=0)
A("--swap", action="store_true"); A("--resume", action="store_true"); A("--child", action="store_true"); A("--repeat", type=int, default=1); A("--out"); A("--body")
a = p.parse_args()
if a.body: child(a.body); raise SystemExit
rows = json.loads(Path(a.out).read_text()) if a.out and Path(a.out).exists() else []
for _ in range(a.repeat):
    for s in a.seeds: rows.append(cell(a, s))
    if a.out: Path(a.out).write_text(json.dumps(rows, indent=1))
