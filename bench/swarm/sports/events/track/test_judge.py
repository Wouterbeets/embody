"""~/hb/bin/python events/track/test_judge.py"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "kit")]
import mujoco
import numpy as np

import judge
from body import World


class Bar(unittest.TestCase):
    def test_untouched_bar_lies_still(self):
        World.ARENA = judge.arena("high", 0.5)
        e = World(1, 0, train=False)
        e.place("high", 0.5)
        bar = e.m.body("prop0").id
        for _ in range(round(8 / e.m.opt.timestep)):                 # longer than any attempt; the robot falls far from it
            mujoco.mj_step(e.m, e.d[0])
        self.assertLess(np.abs(e.d[0].xpos[bar] - (0, 0, 0.485)).max(), 0.001)


if __name__ == "__main__":
    unittest.main()
