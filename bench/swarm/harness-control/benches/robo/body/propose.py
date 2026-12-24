"""Reference controller as one propose(): CTRL is "stand" (PD), "ref_walk" or "ref_ctrl" (C gaits)."""
import json
import subprocess
from pathlib import Path

from adapter import flat
from ctrl import CTRL
from stand_core import torques

HERE = Path(__file__).resolve().parent
gait = None


def control(s):
    global gait
    if CTRL == "stand":
        return torques(s)
    if s["status"] == "down":  # restart the gait after every fall, as robo_evo does
        if gait:
            gait.stdin.close()
            gait.wait()
            gait = None
        return [0.0] * 12
    if not gait:
        gait = subprocess.Popen([str(HERE / CTRL)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    print(json.dumps(s, separators=(",", ":")), file=gait.stdin, flush=True)
    return json.loads(gait.stdout.readline())["u"]


def propose(p):
    s = flat(p)
    if s is None:
        return {}  # unknown telemetry layout: wake the mind
    clock = "t" if "t" in p else "seq"
    return {CTRL: {"act": {"u": control(s)}, "expect": {clock: p[clock] + 1}}}
