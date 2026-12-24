#!/usr/bin/env python3
"""hh adapter around the unchanged sim.py: the seed comes from the environment, `null` becomes no act."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim


class Acts:
    def readline(self):
        line = sys.stdin.readline()
        return '{"acts": []}\n' if line.strip() == "null" else line


sim.run(int(os.environ["BENCH_SEED"]), "/dev/null", inp=Acts())
