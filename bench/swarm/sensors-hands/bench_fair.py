"""bench.py in the ordinary kitchens (all eight objects) for the champion against the corrected grasp without touch.

    python bench_fair.py --body DIR --arm champion|fair --seed 700 --out runs/x      # logs go to runs/x/ARM

champion: the K54 body as it is. fair: the body with grasp.py in its blind mode, except that a hand picking from above is called empty only if
the fingers met nothing while closing (the fixed-angle rule put down things it held, runs/thin-500-563/WHY.md). From the side, where no fault
was seen, grasp.py's own rule stays. On things taken from above fair is the arm `trust` of bench_thin.py. No arm gets touch, lidar or wrist
cameras. The receipts of fair say "blind", the folder says fair.
"""
import runpy
import sys
from pathlib import Path

import plain_kitchen as K


def main():
    at = sys.argv.index("--arm") + 1
    arm = sys.argv[at]
    assert arm in ("champion", "fair")
    if arm == "fair":
        sys.argv[at], Player = "blind", K.Player

        def player(w, body, s):
            p = Player(w, body, s)
            servo = p.body.ctx.modules["task"].servo
            assert servo.mode == "blind"
            keep = servo._empty
            servo._empty = lambda state: False if servo.from_above else keep(state)
            return p
        K.Player = player
    out = sys.argv.index("--out") + 1
    sys.argv[out] = str(Path(sys.argv[out]) / arm)
    runpy.run_path(str(Path(__file__).resolve().parent / "bench.py"), run_name="__main__")


if __name__ == "__main__":
    main()
