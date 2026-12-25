"""Wrist pictures from the scoring kitchens (never trained on), for scoring only.   python wrist_test.py OUT"""
import os
import sys
from pathlib import Path

import scene as S
import render

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for l, k in S.ROOMS:
    if (out / f"{l}_{k}_9000").exists():
        continue
    if os.fork() == 0:
        render.kitchen(out, l, k, 9000, 3, 90, S.TEST)
        sys.stdout.flush()
        os._exit(0)
    os.wait()
