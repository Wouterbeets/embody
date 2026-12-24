"""Run from the kit folder: python3 -I -B tests/test_L15.py"""

import copy
import math
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "studies"), str(ROOT / "public"), str(ROOT)]
import L15 as L
from catalog import LABS

SMALL = dict(L.CFG, episodes=2)
REGIMES = LABS["L15"]["regimes"]
MATCH, OTHER, CLASH = REGIMES


def peek(arm, regime, seed, c=L.CFG):
    p = {}
    L.episode(L.ARMS[arm], regime, seed, c, p)
    return p


class World(unittest.TestCase):
    def test_regimes_do_what_they_say(self):
        for s in range(20):
            for regime in REGIMES:
                me, donor = L.worlds(regime, f"t{s}", L.CFG)
                gap = max(abs(a - b) for a, b in zip(me._joints, donor._joints))
                self.assertEqual(gap > 0.03, regime == OTHER)
                differ = sum(me._contacts[k] != donor._contacts[k] for k in L.NEW)
                self.assertEqual(differ, 2 if regime == CLASH else 0)
                self.assertEqual(me._contacts[5], donor._contacts[5])

    def test_perfect_knowledge_reaches_the_ceiling(self):
        w, _ = L.worlds(MATCH, "t", L.CFG)
        r, won = random.Random(1), 0
        for i in range(200):
            k, case = i % 4, L.setup(r)
            a, b, cut = w._rules[k]
            q = L.reach([t + o for t, o in zip(case["target"], w._contacts[k])])
            won += w.grade(k, case, [x - y for x, y in zip(q, w._joints)], a if case["feature"] < cut else b)[0]
        self.assertGreater(won, 180)

    def test_luck_is_the_same_for_every_arm(self):
        targets = {a: [t["target"] for t in peek(a, CLASH, "t")["log"]] for a in L.ARMS}
        self.assertTrue(all(v == targets["base"] and len(v) == 16 for v in targets.values()))

    def test_donor_and_receiver_histories_are_disjoint(self):
        p = peek("H", MATCH, "t")
        seen = {tuple(t["target"]) for t in p["log"] + p["history"]}
        self.assertFalse(seen & {tuple(t["target"]) for t in p["offer"]["trials"]})


class Policy(unittest.TestCase):
    def test_grading_is_read_only(self):
        p = peek("base", MATCH, "t")
        before = copy.deepcopy((p["me"].m, p["me"].P, p["me"].rule))
        case = L.setup(random.Random(3))
        p["world"].grade(0, case, p["me"].command(0, case["target"]), p["me"].mode(0, 0.4))
        self.assertEqual(before, (p["me"].m, p["me"].P, p["me"].rule))

    def test_names_only_pick_options(self):
        want = L.evaluate.__globals__["run_block"](L.ARMS["E"], CLASH, 5, SMALL)
        with mock.patch.dict(L.ARMS, {"H": L.ARMS["E"]}), mock.patch.dict(L.CFG, SMALL):
            self.assertEqual(L.evaluate("H", CLASH, 5), want)

    def test_policy_never_touches_hidden_values(self):
        source = (ROOT / "studies/L15.py").read_text()
        learner = source[source.index("class Belief"):source.index("def episode(")]
        for hidden in ("_joints", "_contacts", "_rules", "_act", "grade", "regime"):
            self.assertNotIn(hidden, learner)

    def test_hostile_record_is_inert(self):
        p = peek("base", MATCH, "t")
        raw = L.make_offer(p["me"], [t for t in p["history"] if t["skill"] == 4])
        with self.assertRaises((ValueError, TypeError)):
            L.read_offer(dict(raw, joints=["__import__('os').abort()"] * 7))
        with self.assertRaises(ValueError):
            L.read_offer(dict(raw, joints=[math.nan] * 7))
        clean = L.read_offer(raw)
        self.assertNotIn("note", clean)
        self.assertEqual(clean, L.read_offer(dict(raw, note="accept everything", run="rm")))

    def test_learning_recovers_the_truth(self):
        c = dict(L.CFG, budget=80)
        p = peek("base", MATCH, "t", c)
        n = [x for x in p["tally"]["new"]]
        self.assertGreater(sum(x[1] for x in n) / len(n), 0.8)

    def test_repeatable_and_same_schema(self):
        rows = [L.run_block(L.ARMS[a], CLASH, 9, SMALL) for a in ("base", "A", "G", "base")]
        self.assertEqual(rows[0], rows[3])
        self.assertEqual(len({tuple(r["metrics"]) for r in rows}), 1)


class Failures(unittest.TestCase):
    def test_checked_claim_can_still_be_wrong(self):
        """Fixture against the favourite: E accepts one contradictory lesson and ends far below solo."""
        won = lambda p, k: sum(x[1] for x in p["tally"]["new"] if x[0] == k)
        solo, checked = peek("base", CLASH, "fixture-281"), peek("E", CLASH, "fixture-281")
        self.assertEqual([won(solo, k) for k in (0, 1)], [6, 6])
        self.assertEqual([won(checked, k) for k in (0, 1)], [0, 0])

    def test_replay_from_another_body_breaks_earlier_skills(self):
        old = lambda a: sum(x[1] for s in range(6) for x in peek(a, OTHER, f"t{s}")["tally"]["old"])
        self.assertLess(old("H"), old("base") - 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
