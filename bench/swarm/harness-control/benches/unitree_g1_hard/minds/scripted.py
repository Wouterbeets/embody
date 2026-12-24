#!/usr/bin/env python3
"""Scripted mind = the bench's own SMOKE_MAPPING. argv[1] = seconds of pretend thinking on EVERY wake."""
import json, os, sys, time
from pathlib import Path
sys.stdin.read()
work = Path(os.environ["HH_WORK"])
sys.path.insert(0, str(work))
sys.dont_write_bytecode = True
wake = json.loads(Path(os.environ["HH_WAKE_FILE"]).read_text())
time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 0)
M = {"status": "telemetry.state", "rpy": "telemetry.imu.euler", "gyro": "telemetry.imu.omega", "vel": "telemetry.base.vxyz",
     "com_rel": "telemetry.base.com_offset", "q": "telemetry.actuators.pos", "dq": "telemetry.actuators.vel"}
if "telemetry" in wake["state"]:
    from control import decode_state
    decode_state(wake["state"], M)
    (work / "mapping.json").write_text(json.dumps(M) + "\n")
    print("mapped")
else:
    print("nothing to repair")  # a false wake: the body stays unchanged and the gate rejects it
