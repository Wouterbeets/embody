#!/usr/bin/env python3
"""Mind command for a live agent outside the jail: block until `.done` appears in the work dir."""
import os, sys, time
from pathlib import Path
sys.stdin.read()
d = Path(os.environ["HH_WORK"]) / ".done"
while not d.exists():
    time.sleep(0.3)
d.unlink()
