"""Scripted mind: the bench's own SCRIPT mapping (run.py --live off), after an optional thinking delay.
Woken on a still-flat packet (a spurious miss) it changes nothing, as it has seen no new layout."""
import json
import os
import sys
import time
from pathlib import Path

SCRIPT = {"x y z": "base.pos", "vx vy vz": "base.vel", "roll pitch yaw": "base.rpy", "wx wy wz": "base.gyro",
          "q": "joints.pos", "dq": "joints.vel", "contact": ["feet.L", "feet.R"], "status": "state"}
wake = json.loads(Path(os.environ["HH_WAKE_FILE"]).read_text())
time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 0)
if "q" in wake["state"]["packet"]:
    sys.exit("flat packet: nothing to map (no foresight)")
p = Path(os.environ["HH_WORK"]) / "propose.py"
p.write_text(p.read_text().replace("\nMAPPING = None\n", f"\nMAPPING = {SCRIPT!r}\n"))
