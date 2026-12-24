import unittest

import numpy as np

import teach
from run import part
from steer import Solver, World
from steer import LIKE


def tally(name, n=16, **change):
    w = World(name)
    p = w.start.copy()
    for k, v in change.items():
        p[w.names.index(k.replace("_", ".", 1) if k[:3] in ("via", "mov") else k)] = v
    rs = [w.play(p, 200 + s)[0] for s in range(n)]
    return {k: sum(r[k] for r in rs) for k in ("success", "fact", "fell")}


class Steer(unittest.TestCase):
    def test_solver_puts_the_hand_there_and_the_weight_over_the_feet(self):
        s = Solver()
        for side in (0, 1):
            hand = np.array([.5, (.15, -.15)[side], .35])
            q = s.solve(hand, side, .4, LIKE, 30)
            palm, com, _ = s.where(q, side)
            self.assertLess(np.linalg.norm(palm - hand), .005)
            self.assertLess(abs(com - .045), .01)

    def test_a_hand_made_path_works_in_every_world(self):
        self.assertGreater(tally("knee")["success"], 6)
        for rack in ("rack", "hardrack", "movedrack"):
            self.assertEqual(tally(rack)["success"], 0, rack)
            self.assertGreater(tally(rack, via_out=16, via_back=2, via_up=2)["success"], 3, rack)
        self.assertEqual(tally("handle", move1_back=8, move2_back=13)["success"], 0)
        self.assertGreater(tally("handle", move1_down=9, move2_back=13, move2_down=8)["success"], 1)


class Teach(unittest.TestCase):
    def test_the_rule_picks_the_most_common_unanswered_failure(self):
        t = [[0, 0, 1]] * 5 + [[0, 1, 1]] * 3 + [[0, 0, 0]] * 2 + [[1, 0, 0]] * 10
        self.assertEqual(teach.pick("rack", t, []), "rule")
        self.assertEqual(teach.pick("rack", t, ["rule"]), "fell")
        self.assertEqual(teach.pick("rack", t, ["rule", "fell"]), "short")
        self.assertIsNone(teach.pick("rack", [[1, 0, 0]] * 96, []))

    def test_notes_do_not_leak(self):
        for world in teach.TOLD:
            own = teach.note(world, "own", "x")
            for word in ("rolls", "from the side", "sticks", "Push", "jam"):
                self.assertNotIn(word, own)
            self.assertIn(teach.TOLD[world], teach.note(world, "told", "x"))

    def test_same_seed_same_search(self):
        a, b = (part(World("handle"), {}, 3, 48, 48, 0, None) for _ in range(2))
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
