import json
import unittest
from pathlib import Path

import numpy as np

import badknee
from reach import START

RUNS = Path(__file__).resolve().parents[1] / "runs"


def last(name):
    return json.loads((RUNS / f"{name}.json").read_text())["fresh"]["1920"]["params"]


class BadKnee(unittest.TestCase):
    def test_standing_earns_almost_nothing_and_keeps_its_knees(self):
        r, _ = badknee.play(START, 3)
        self.assertFalse(r["fell"] or r["gave_way"])
        self.assertLess(r["score"], .25)

    def test_a_squat_gives_way_and_the_next_episode_is_whole_again(self):
        before = badknee.play(START, 3)[0]
        model = badknee.LowRack(3).m
        gain = model.actuator_gainprm.copy()
        self.assertTrue(badknee.play(last("both-0"), 5_000_008)[0]["gave_way"])
        np.testing.assert_array_equal(gain, model.actuator_gainprm)
        self.assertEqual(before, badknee.play(START, 3)[0])

    def test_locked_knees_can_still_succeed(self):
        rs = [badknee.play(last("told_wrong-4"), s)[0] for s in range(12)]
        self.assertGreater(sum(r["success"] for r in rs), 4)
        self.assertFalse(any(r["gave_way"] for r in rs))

    def test_swinging_past_no_longer_pays(self):
        import reach
        swing = last("alone-0")
        self.assertLess(np.mean([badknee.play(swing, s)[0]["score"] for s in range(4)]),
                        np.mean([reach.play(swing, s)[0]["score"] for s in range(4)]))


if __name__ == "__main__":
    unittest.main()
