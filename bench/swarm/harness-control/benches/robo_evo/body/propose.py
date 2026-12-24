"""500 Hz humanoid walker: fuse tune (learned trim) and motor (C gait) into one propose().

State: {"tick", "packet" (robot telemetry), "echo" (the last act the robot accepted)}.
Act:   {"origin", "version", "trim", "sample", "u" (12 torques), "decoded"}.
MAPPING adapts a telemetry packet whose layout is not the flat one the gait reads. None = flat layout.
Format: {"x y z": "path.to.positionArray", "vx vy vz": "path", "roll pitch yaw": "path", "wx wy wz": "path",
"q": "jointAngleArrayPath", "dq": "jointVelocityArrayPath", "contact": ["left.path", "right.path"],
"status": "path"} with dot paths from the packet root.
"""
import json
import subprocess
from pathlib import Path

from arm import CLOCK, LEARN, WAKE_ON_LOSS
from control import Search, decode, resolve

MAPPING = None

HERE = Path(__file__).resolve().parent
search = Search()
gait = None


def motor(t, packet, frame):
    global gait
    obs = decode(packet, MAPPING)
    v, trim = resolve(t, frame)
    act = {"origin": t, "version": v, "trim": trim, "sample": None, "u": [0] * 12, "decoded": obs is not None}
    if obs is None or obs["status"] == "down":
        if gait:
            gait.stdin.close()
            gait.wait()
            gait = None
        return act
    if not gait:
        act["startup"] = True
        gait = subprocess.Popen([str(HERE / "walker")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    act["sample"] = [obs[k] for k in ("pitch", "roll", "wy", "wx", "vx")]
    obs["pitch"] -= trim[0]
    obs["roll"] -= trim[1]
    print(json.dumps(obs, separators=(",", ":")), file=gait.stdin, flush=True)
    u = json.loads(gait.stdout.readline())["u"]
    for i in (3, 9):
        u[i] = max(-1, min(1, u[i] * (1 + trim[2])))
    act["u"] = u
    return act


def propose(state):
    t = state["tick"]
    act = motor(t, state["packet"], search.step(t, state["echo"]) if LEARN else None)
    if not act["decoded"] and WAKE_ON_LOSS == "empty":
        return {}  # joint stream not at the expected paths: no bet, ask the mind
    if not act["decoded"] and WAKE_ON_LOSS == "error":
        raise ValueError("no joint stream at the expected paths; diagnose the live packet")
    if not act["decoded"] and WAKE_ON_LOSS == "miss":
        return {"stream_lost": {"act": act, "expect": {"tick": -1}}}  # keep acting, fail on purpose next tick
    if CLOCK == "min":  # any later tick will do (needs ranges)
        return {"walk": {"act": act, "expect": {"tick": {"min": t + 1}}}}
    if "n" in state:  # deliveries are numbered: ticks may be skipped, the next delivery may not
        return {"walk": {"act": act, "expect": {"n": state["n"] + 1}}}
    return {"walk": {"act": act, "expect": {"tick": t + 1}}}
