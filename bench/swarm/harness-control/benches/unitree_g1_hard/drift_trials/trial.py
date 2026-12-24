#!/usr/bin/env python3
"""trial.py wait DIR: print the letter and note the time. trial.py done DIR: note the time the edit was handed back."""
import json, sys, time
from pathlib import Path
d = Path(sys.argv[2])
if sys.argv[1] == "wait":
    print((d / "letter").read_text()); (d / "t0").write_text(str(time.time()))
else:
    (d / "t1").write_text(str(time.time()))
