import json
import unittest
from pathlib import Path

import numpy as np

import teach
from climb import stage
from facts import HERE, REACH, World


def tally(world, params, n=12):
    rs = [world.play(params, 100 + s)[0] for s in range(n)]
    return {k: sum(r[k] for r in rs) for k in ("success", "fact", "fell")}


class Facts(unittest.TestCase):
    def test_knee_world_is_round_twos(self):
        import badknee
        for s in range(3):
            self.assertEqual(World("knee").play(REACH, s)[0]["score"], badknee.play(REACH, s)[0]["score"])

    def test_rack_rolls_from_the_front_and_stays_from_the_side(self):
        w = World("rack")
        front, side = tally(w, w.start), tally(w, teach.SHOW["rack"])
        self.assertEqual(front["success"], 0)
        self.assertGreater(front["fact"], 8)
        self.assertGreater(side["success"], 2)

    def test_handle_jams_when_only_pulled(self):
        w = World("handle")
        pull = tally(w, np.r_[REACH, [10., 0., 14., 0.]])
        up = tally(w, np.r_[REACH, [0., -11., 14., -11.]])
        right = tally(w, teach.SHOW["handle"])
        self.assertEqual((pull["success"], up["success"]), (0, 0))
        self.assertGreater(right["success"], 4)

    def test_same_seed_same_search(self):
        w = World("handle")
        a, b = (stage(w, {}, 3, 48, 48, np.random.default_rng(3), 1.)[0] for _ in range(2))
        self.assertEqual(a, b)

    def test_notes_do_not_leak(self):
        for world in teach.TOLD:
            own = teach.note(world, "own", 0, "x")
            for word in ("give way", "bad knees", "from the side", "rolls away", "sticks", "Push it"):
                self.assertNotIn(word, own)
            self.assertIn(teach.TOLD[world], teach.note(world, "told", 0, "x"))


if __name__ == "__main__":
    unittest.main()
