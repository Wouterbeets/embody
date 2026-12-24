"""Run from the kit root: python3 -I -B tests/test_L09.py"""

import hashlib
import inspect
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "public"), str(ROOT / "studies")]
import L09
from embody import Loop

ARMS = ("base", *"ABCDEFGH")
QUIET = dict(L09.COMMON, ext=0, reflex=0, unapplied=0, ack_loss=0, ack_delay=0, load_lag=0, cam_loss=0,
             cam_wrong=0, load_fn=0, load_fp=0, touch_bg=0, strike=0, opens=0)


def wire(**k):
    return dict(dict(owner="self", closed=False, load=False, touch=False, ack=-1, cam=None), **k)


def play(method, stream, setting=(0, 12)):
    """First verdict the rule gives on a hand-written stream."""
    rule = L09.make_rule(method, setting)(7)
    for w in stream:
        v = rule.step(w)
        if v:
            return v


class World(unittest.TestCase):
    def test_deterministic_and_shared_luck(self):
        for name, cfg in L09.REGIMES.items():
            self.assertEqual(L09.world(cfg, 5), L09.world(cfg, 5))
            for m in ARMS:
                self.assertEqual(L09.evaluate(m, name, 5), L09.evaluate(m, name, 5))
                self.assertEqual(sum(L09.evaluate(m, name, 5)["metrics"][k] for k in
                                     ("n_caught", "n_failed", "n_none")), L09.SLOTS)

    def test_skill_changes_only_success_threshold(self):
        cfg = L09.REGIMES["physical defeat"]
        for s in L09.world(cfg, 9)[1]:
            low, high = L09.physics(s, 0.3, cfg), L09.physics(s, 0.9, cfg)
            self.assertEqual(low[0] == "none", high[0] == "none")
            if low[0] == high[0]:
                self.assertEqual(low, high)

    def test_no_global_randomness_or_method_in_world(self):
        random.seed(1)
        before = random.getstate()
        L09.evaluate("F", "physical defeat", 3)
        self.assertEqual(before, random.getstate())
        for f in (L09.world, L09.physics, L09.follow_up, L09.simulate):
            self.assertNotIn("method", inspect.signature(f).parameters)

    def test_wire_hides_truth(self):
        cfg = L09.REGIMES["physical defeat"]
        _, _, w = L09.physics(L09.world(cfg, 1)[1][0], 0.5, cfg)
        self.assertEqual(set(w[0]), {"owner", "closed", "load", "touch", "ack", "cam"})

    def test_rules_are_causal(self):
        """Changing the future of a stream cannot change verdicts already given."""
        r = random.Random(4)
        def rnd():
            return wire(owner=r.choice(["self"] * 8 + ["reflex", "task"]), closed=r.random() < .4,
                        load=r.random() < .5, touch=r.random() < .2, ack=r.choice([-1, 7]),
                        cam=r.choice([None, None, "held", "gone", "there"]))
        for m in ARMS:
            for _ in range(50):
                past, x, y = [rnd() for _ in range(8)], rnd(), rnd()
                a, b = L09.make_rule(m, (1, 12))(7), L09.make_rule(m, (1, 12))(7)
                self.assertEqual([a.step(w) for w in past + [x]][:8], [b.step(w) for w in past + [y]][:8])

    def test_perfect_world_is_solved_by_base(self):
        self.assertEqual(L09.simulate(L09.make_rule("base", (0, 12)), QUIET, 2)["score"], 1.0)


class Kernel(unittest.TestCase):
    def test_kernel_unmodified(self):
        self.assertIs(L09.Loop, Loop)
        # Published copy: compares with the pinned checksum instead of the lab's local kit path.
        self.assertEqual(hashlib.sha256((ROOT / "public/embody.py").read_bytes()).hexdigest(),
                         "5f8749ef65b6df0214d86dabfcab652bf24cd425760e9849aea9bcac3c86d42c")

    def test_loop_checks_void_first(self):
        loop = Loop()
        loop.pending["x"] = dict(id="s", expect=dict(caught=True), void=dict(void=True), within=1)
        self.assertIsNone(loop.observe("x", dict(caught=False, void=True)))
        self.assertEqual(loop.score["s"], [1, 1])

    def test_ledger_matches_verdicts(self):
        trace, loops = [], []
        class Spy(Loop):
            def __init__(self):
                super().__init__()
                loops.append(self)
        L09.Loop = Spy
        try:
            for m in ARMS:
                trace.clear()
                L09.simulate(L09.make_rule(m), L09.REGIMES["late or missing receipt"], 11, trace=trace)
                for k in L09.SKILLS:
                    got = [x["verdict"] for x in trace if x["skill"] == k]
                    self.assertEqual(loops[-1].score[k], [1 + got.count("kept"), 1 + got.count("miss")])
        finally:
            L09.Loop = Loop


class Rules(unittest.TestCase):
    def test_fail_before_void_only_moves_visible_misses(self):
        both = [wire(), wire(closed=True, owner="reflex")]
        self.assertEqual((play("base", both), play("A", both)), ("void", "miss"))
        strike = [wire(touch=True), wire(owner="reflex")]  # hand never closed
        self.assertEqual((play("base", strike), play("A", strike)), ("void", "void"))

    def test_timeout_of_unapplied_attempt(self):
        idle = [wire()] * 23
        self.assertEqual(play("base", idle), "miss")
        self.assertEqual(play("E", idle), "void")
        self.assertEqual(play("H", idle), "void")

    def test_stale_receipt_is_not_credit(self):
        self.assertEqual(play("E", [wire(ack=6)] * 23), "void")
        self.assertEqual(play("E", [wire(ack=7)] * 23), "miss")

    def test_handoff_reads_the_hand_on_return(self):
        s = [wire(), wire(owner="task"), wire(closed=True, load=True)]
        self.assertEqual((play("base", s), play("C", s)), ("void", "kept"))
        self.assertEqual(play("C", [wire(), wire(owner="task"), wire()]), "void")

    def test_dwell_ignores_a_flicker(self):
        s = [wire(closed=True, load=x) for x in (True, False, False)]
        self.assertEqual((play("base", s, (1, 12)), play("D", s, (1, 12))), ("kept", "miss"))

    def test_conservative_refuses_conflict(self):
        self.assertEqual(play("G", [wire(closed=True, load=True, ack=7, owner="task")]), "unknown")

    def test_outcome_report_overrides_and_can_be_fooled(self):
        s = [wire(owner="reflex"), wire(cam="gone")]
        self.assertEqual(play("B", s), "miss")
        # favourite fails: a clean catch, camera wrong, base right
        s = [wire(cam="gone", closed=True, load=True)]
        self.assertEqual((play("base", s), play("B", s)), ("kept", "miss"))

    def test_evidence_rules_fail_on_a_bump(self):
        """Counterexample: an unrelated push that touches the hand looks exactly like a strike."""
        s = [wire(ack=7), wire(ack=7, touch=True, owner="reflex")]
        self.assertEqual(play("base", s), "void")
        for m in "FH":
            self.assertEqual(play(m, s), "miss")


if __name__ == "__main__":
    unittest.main(verbosity=1)
