"""More wrist pictures of the kitchens kept for choosing.   python wrist_dev.py DATA"""
import os, sys
from pathlib import Path
import scene as S
import render
for i, (l, s) in enumerate([(9, 9), (9, 2), (9, 28), (9, 44), (2, 9), (28, 9), (44, 9), (16, 9)]):
    if (Path(sys.argv[1]) / f"{l}_{s}_{9100 + i}").exists():
        continue
    if os.fork() == 0:
        try:
            render.kitchen(Path(sys.argv[1]), l, s, 9100 + i, 3, 60, S.TRAIN)
        except Exception as e:
            print("FAILED", l, s, repr(e)[:100])
        sys.stdout.flush(); os._exit(0)
    os.wait()
