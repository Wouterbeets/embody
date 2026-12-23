"""Run from the kit root: python3 -I -B tests/test_L02.py"""

import inspect
import json
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "studies"), str(ROOT / "public")]
import L02 as L

ARMS = ["base", *"ABCDEFGH"]
SEED = 424242  # scratch, not a campaign seed


def score(method, regime="straight", n=60, make=None, **knobs):
    return L.evaluate(method, regime, SEED, n, knobs, make)


class Contract(unittest.TestCase):
    def test_deterministic_in_any_order(self):
        one = [L.evaluate(m, "side entry", SEED, 4) for m in ARMS]
        two = [L.evaluate(m, "side entry", SEED, 4) for m in ARMS[::-1]][::-1]
        self.assertEqual(one, two)

    def test_schema_and_size(self):
        rows = [L.evaluate(m, "high target", SEED, 4) for m in ARMS]
        self.assertEqual(len({tuple(r["metrics"]) for r in rows}), 1)
        for r in rows:
            self.assertLessEqual(len(json.dumps(r)), 768)
            self.assertTrue(0 <= r["score"] <= 1)

    def test_method_name_only_builds_the_policy(self):
        for thing in (L.World, L.Belief, L.Arm, L.episode, L.Policy):
            self.assertIsNone(re.search(r"\bmethod\b", re.sub(r'""".*?"""', "", inspect.getsource(thing), flags=re.S)))

    def test_same_luck_for_everyone(self):
        def world():
            return L.World("straight", SEED, 3, dict(L.KNOBS))

        used = []
        for m in ARMS:
            w = world()
            L.episode(L.policy(m), w)
            used.append((w.push, w.noise, w.joint, w.rot, w.shift, w.q0))
        self.assertTrue(all(u == used[0] for u in used))

    def test_policy_never_touches_the_world(self):
        class Spy(L.Policy):
            seen = set()

            def plan(self, *a):
                self.seen |= {type(x).__name__ for x in a}

            def want(self, *a):
                self.seen |= {type(x).__name__ for x in a}
                return False

        L.episode(Spy(), L.World("straight", SEED, 0, dict(L.KNOBS)))
        self.assertNotIn("World", Spy.seen)

    def test_budget_and_time_are_matched(self):
        rows = {m: score(m, n=20)["metrics"] for m in ARMS}
        for m in "ABCDEFG":
            self.assertLessEqual(rows[m]["approach_frames"], 20 * L.EXTRA)
        for m in "ABCDE":
            self.assertEqual(rows[m]["approach_frames"], 20 * L.EXTRA)
            self.assertAlmostEqual(rows[m]["approach_s"], rows["H"]["approach_s"], delta=0.03)
        self.assertEqual(rows["base"]["approach_frames"] + rows["H"]["approach_frames"], 0)


class World(unittest.TestCase):
    def test_target_hidden_at_contact_and_seen_at_start(self):
        for regime in L.REGIMES:
            w = L.World(regime, SEED, 1, dict(L.KNOBS))
            q, _ = w.arm.solve(w.q0, w.target)
            self.assertTrue(w.arm.visible(w.q0, w.target))
            self.assertFalse(w.arm.visible(q, w.target))
            w.joint = [0.0] * 7
            self.assertIsNone(w.photograph(5, q)[0])

    def test_filter_uncertainty_is_honest(self):
        """Aim error over predicted spread should be near 1 after the recent estimate."""
        total = n = 0
        for i in range(150):
            w = L.World("straight", SEED, i, dict(L.KNOBS))
            b = L.Belief(w.arm, w.k)
            p, j = w.arm.fk(w.q0)
            for t in range(8):
                b.frame(w.photograph(t, w.q0), w.q0)
            goal = b.aim(j)
            true = [t - a + c for t, a, c in zip(w.target, w.tip(w.q0), p)]
            total += math.dist(goal, true) ** 2 / (3 * b.spread(j) ** 2)
            n += 1
        self.assertTrue(0.75 < total / n < 1.3, total / n)

    def test_jump_is_rejected(self):
        old, L.MAX_STEP = L.MAX_STEP, 0.001
        try:
            r = score("base", n=5)
        finally:
            L.MAX_STEP = old
        self.assertEqual((r["score"], r["metrics"]["rejected"]), (0.0, 5))

    def test_baseline_has_room(self):
        self.assertGreater(score("base", oracle="start")["score"], score("base")["score"] + 0.2)


class Mechanism(unittest.TestCase):
    def test_blank_frames_do_not_help(self):
        real, blank, slow = score("C")["score"], score("C", blank=True)["score"], score("H")["score"]
        self.assertGreater(real, blank + 0.1)
        self.assertLessEqual(blank, slow + 0.05)

    def test_favourite_fails_when_it_arrives_too_late(self):
        """Counterexample: the same late look with 0.30 s latency loses to never looking again."""
        self.assertLess(score("C", latency=15)["score"], score("base")["score"])

    def test_neutral_wins_in_a_still_calibrated_world(self):
        quiet = {"drift": 0.0, "sway": 0.0, "cam_rot": 0.0, "cam_pos": 0.0, "joint": 0.0}
        base = score("base", **quiet)["score"]
        for m in "ABCDEFG":
            self.assertGreater(base, score(m, **quiet)["score"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
