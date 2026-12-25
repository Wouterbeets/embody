"""Every trouble of g1-floor-v2, measured on the robot against what the track says. About a minute: python test_g1_reach.py"""
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

LOOP = next(p for p in Path(__file__).resolve().parents if (p / "kit/g1floor2").exists())
sys.path.insert(0, str(Path(__file__).resolve().parent))
from g1_reach import measure  # noqa: E402

FAMILIES = ("push", "payload", "slippery", "weak_leg", "hands")


class Reach(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ProcessPoolExecutor(3) as ex:
            cls.got = dict(zip(FAMILIES, ex.map(measure, [LOOP / "kit/g1floor/champion"] * 5, FAMILIES, [2] * 5)))

    def test_the_floor_carries_the_load_on_the_back(self):
        g = self.got["payload"]
        self.assertTrue(4 <= g["drawn_kg"] <= 9)
        self.assertAlmostEqual(g["extra_kg_late"], g["drawn_kg"], delta=.3)

    def test_the_feet_lose_their_grip(self):
        low, high = self.got["slippery"]["friction"]
        self.assertTrue(.3 * .6 <= low == high <= .5 * .6)
        self.assertEqual(self.got["payload"]["friction"], [.6, .6])

    def test_one_leg_gives_less_torque_than_asked(self):
        s = self.got["weak_leg"]["strength"]
        self.assertTrue(.6 <= min(s.values()) <= .8)
        self.assertEqual(max(s.values()), 1)

    def test_a_push_leaves_its_momentum(self):
        g = self.got["push"]
        for force, change in zip(g["push_n"], g["push_ns"]):
            self.assertAlmostEqual(change, force * .1, delta=4)         # the feet take part of it, or add to it, within a tenth of a second

    def test_the_hands_are_loaded_and_held(self):
        g = self.got["hands"]
        self.assertAlmostEqual(g["extra_kg_early"], 0, delta=.3)
        self.assertAlmostEqual(g["extra_kg_late"], 2, delta=.3)
        self.assertLess(g["arms_off"], .15)

    def test_senses_are_as_late_as_drawn(self):
        for g in self.got.values():
            self.assertTrue(2 <= g["age_ticks"] <= 10)
            self.assertEqual(g["measured_age"][1], g["age_ticks"])


if __name__ == "__main__":
    unittest.main()
