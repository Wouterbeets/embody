#!/usr/bin/env python3
"""Run reference controllers against a live robo world to calibrate it.

  python3 calib.py --ctrl noop|stand|cmd --cmd "<executable>" [--seed N] [--duration-s S]

Starts world.py on a private socket and relays its telemetry into the
controller's stdin and the controller's stdout back, the way an agent would.
"""
from __future__ import annotations

import argparse
import json
import os
import select
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENV_PY = os.environ.get("ROBO_PY", str(Path.home() / "self-autonomous-agent/examples/mujoco-bench/.venv/bin/python"))
STAND = str(Path.home() / "self-autonomous-agent/examples/humanoid-rt-bench/baselines.py")


def relay(sock_path: str, cmd: list[str] | None, until: float) -> None:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(sock_path)
    if cmd is None:
        while time.time() < until:
            r, _, _ = select.select([s], [], [], 0.5)
            if r and not s.recv(1 << 16):
                return
        return
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
    buf = b""
    while time.time() < until and p.poll() is None:
        r, _, _ = select.select([s, p.stdout], [], [], 0.5)
        if s in r:
            data = s.recv(1 << 16)
            if not data:
                break
            buf += data
            if b"\n" in buf:
                lines = buf.split(b"\n")
                buf = lines[-1]
                try:
                    p.stdin.write(lines[-2] + b"\n")
                except BrokenPipeError:
                    break
        if p.stdout in r:
            out = os.read(p.stdout.fileno(), 1 << 16)
            if not out:
                break
            s.sendall(out)
    p.kill()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctrl", choices=["noop", "stand", "cmd"], default="stand")
    ap.add_argument("--cmd", default="")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--duration-s", type=float, default=60.0)
    ap.add_argument("--fault-gap-s", type=float, default=240.0)
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="robo-calib-")
    sock = f"{tmp}/robot.sock"
    summ = f"{tmp}/summary.json"
    w = subprocess.Popen([VENV_PY, str(HERE / "world.py"), "--seed", str(a.seed), "--duration-s", str(a.duration_s),
                          "--fault-gap-s", str(a.fault_gap_s), "--listen", sock, "--ready-file", f"{tmp}/ready",
                          "--summary-out", summ], stderr=subprocess.DEVNULL)
    while not os.path.exists(f"{tmp}/ready"):
        time.sleep(0.01)
    cmd = None if a.ctrl == "noop" else [sys.executable, STAND, "stand"] if a.ctrl == "stand" else a.cmd.split()
    relay(sock, cmd, time.time() + a.duration_s + 5)
    w.wait()
    s = json.load(open(summ))
    print(json.dumps({"ctrl": a.ctrl if a.ctrl != "cmd" else a.cmd, **{k: v for k, v in s.items() if k not in ("faults", "minutes")}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
