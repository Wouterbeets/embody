"""Run from the kit: python3 -I -B tests/test_L04.py"""

import inspect
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "public"), str(ROOT / "studies")]
import L04 as L

ZERO = dict(rot=0.0, trans=0.0, enc=0.0, bend=0.0, palm_bias=0.0, occ=0.0, swap=0.0, speed=(0.0, 0.0))


def mean_score(method, c, seeds=(501, 502), wrap=None):
    out = []
    for s in seeds:
        for i in range(L.EPISODES):
            w = L.make_world(c, s, i)
            p = L.make_policy(method, w["side"])
            out.append(L.roll(w, wrap(p, w) if wrap else p))
    return L.summarize(out)


class Spy:
    def __init__(self, inner, seen):
        self.inner, self.seen = inner, seen

    def step(self, obs):
        self.seen.append(obs)
        return self.inner.step(obs)


class Constant:
    def __init__(self, v):
        self.v = v

    def step(self, obs):
        return self.v


class Mirrored:
    """A policy whose picture is flipped left-right: the classic sign bug."""

    def __init__(self, inner):
        self.inner = inner

    def step(self, obs):
        x, y, z = self.inner.step(obs)
        return (x, -y, z)


class L04Tests(unittest.TestCase):
    def test_repeatable_and_order_free(self):
        a = L.evaluate("F", "hand occlusion", 7)
        L.evaluate("D", "moving target", 8)
        self.assertEqual(a, L.evaluate("F", "hand occlusion", 7))

    def test_world_unchanged_by_any_policy(self):
        for name in L.POLICIES:
            w = L.make_world(L.REGIMES["moving target"], 11, 3)
            L.roll(w, L.make_policy(name, w["side"]))
            self.assertEqual(w, L.make_world(L.REGIMES["moving target"], 11, 3))

    def test_world_and_score_never_see_the_name(self):
        for f in (L.make_world, L.look, L.roll, L.summarize):
            self.assertNotIn("method", inspect.getsource(f))

    def test_policy_gets_only_wire_data(self):
        seen = []
        w = L.make_world(L.REGIMES["hand occlusion"], 12, 0)
        L.roll(w, Spy(L.make_policy("F", w["side"]), seen))
        self.assertEqual({k for o in seen for k in o}, {"q", "frame", "touch"})
        frames = [o["frame"] for o in seen if o["frame"]]
        self.assertEqual({k for f in frames for k in f}, {"palms", "target", "q", "age"})
        self.assertIsNone(seen[0]["frame"])  # pictures arrive late, none from the future

    def test_budget_holds_for_all(self):
        for name in L.POLICIES:
            for i in range(6):
                w = L.make_world(L.REGIMES["moving target"], 13, i)
                self.assertLessEqual(L.roll(w, L.make_policy(name, w["side"]))["travel"], L.BUDGET + 1e-9)

    def test_error_free_body_needs_no_sight_of_the_hand(self):
        self.assertGreater(mean_score("base", ZERO)["score"], 0.75)
        self.assertLess(mean_score("F", ZERO)["score"], mean_score("base", ZERO)["score"] + 0.02)

    def test_no_motion_is_counted(self):
        w = L.make_world(L.REGIMES["camera offset"], 14, 0)
        r = L.roll(w, Constant((0.0, 0.0, 0.0)))
        self.assertTrue(r["still"])
        self.assertEqual((r["travel"], r["moves"]), (0.0, 0))

    def test_sign_inversion_is_counted(self):
        good = mean_score("base", ZERO)["metrics"]
        bad = mean_score("base", ZERO, wrap=lambda p, w: Mirrored(p))["metrics"]
        self.assertGreater(bad["inverted"] / bad["moves"], 5 * good["inverted"] / good["moves"] + 0.1)

    def test_wrong_hand_burst_swaps_labels(self):
        w = L.make_world(dict(ZERO, swap=3.0), 15, 0)
        k = next(i for i, f in enumerate(w["frames"]) if f["swap"])
        seen = L.look(w, k, w["q"], w["path"][0])["palms"][w["side"]]
        u, v, _ = L.project(w["other_palm"])
        self.assertLess(math.hypot(seen[0] - u, seen[1] - v), 8)

    def test_gate_stops_wrong_hand(self):
        c = dict(ZERO, swap=1.5)
        self.assertGreater(mean_score("F", c)["score"], mean_score("C", c)["score"] + 0.05)

    def test_favourite_fails_when_palm_is_mismarked(self):
        """F's counterexample: accurate joints, palm marked up to 14 px off, all inside the gate."""
        c = dict(ZERO, palm_bias=14.0)
        self.assertLess(mean_score("F", c)["score"], mean_score("base", c)["score"] - 0.1)

    def test_constant_correction_cancels(self):
        """With no noise and a displaced camera, C recovers the hand-target gap better than FK."""
        c = dict(ZERO, rot=2.0)
        self.assertGreater(mean_score("C", c)["score"], mean_score("base", c)["score"] + 0.1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
