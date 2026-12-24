#!/usr/bin/env python3
"""Quick check of the switch itself: walk, change the format after 4 to 6 s, and see if the body falls in the next 5 s.

    switch.py BODY LEVEL FIRST LAST [KIND]        LEVEL 0: the format doesn't change (the ceiling)
"""
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "kit" / "robo12"), str(Path(sys.argv[1]).resolve())]
import play  # noqa: E402
from controller import Controller  # noqa: E402
from formats import Invented  # noqa: E402


def falls_after(seed, level, kind):
    """Ticks from the switch to the first fall, or None."""
    w, c = play.LiveHumanoid(seed, 11, reset_s=2.), Controller()
    w.events, at = [], int(random.Random(seed).uniform(4, 6) * play.HZ)
    fmt = Invented(seed, level, kind) if level else None
    try:
        for t in range(at + 5 * play.HZ):
            s = w.obs()
            w.command(c.act(fmt(s) if fmt and t >= at else s), t / play.HZ)
            w.tick(t / play.HZ, True)
            if w.stats["falls"]:
                return t - at
        return None
    finally:
        if c.proc:
            c.proc.kill()
            c.proc.wait()


if __name__ == "__main__":
    level, first, last = map(int, sys.argv[2:5])
    kind = sys.argv[5] if len(sys.argv) > 5 else None
    got = {s: falls_after(s, level, kind) for s in range(first, last + 1)}
    fell = {s: t for s, t in got.items() if t is not None}
    print(f"level {level} {kind or ''}: {len(fell)} of {len(got)} fell; seed: ticks after the switch {fell}")
