"""Run: python3 -I -B tests/test_L05.py"""
import inspect
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "studies"), str(ROOT / "public")]
import L05
from L05 import Learner, POLICY, RIGID, SOFT, WRONG


def quiet(stiff, depth=0.4, error=0.0, edge=None, link="tip"):
    """One noise-free push target; the estimate is off by `error`."""
    model, actual = L05.signatures(random.Random(5))
    z7 = [0.0] * 7
    return {"z": depth + error, "s": depth, "stiff": stiff, "edge": edge, "link": link, "model": model, "actual": actual,
            "bump": z7, "bump_at": 0, "bump_len": 0, "zero": z7, "ramp": z7,
            "tau_n": [z7] * L05.TICKS, "x_n": [0.0] * L05.TICKS, "gap_n": 0.0}


def practise(name, t, n=8):
    learner = Learner(**POLICY[name])
    for _ in range(n):
        learner.learn(L05.push(t, learner.c))
    return learner.c


class Checks(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(L05, "EPISODES", 8)
        p.start()
        self.addCleanup(p.stop)

    def test_contract_and_repeatability(self):
        keys = None
        for m in POLICY:
            for g in (RIGID, SOFT, WRONG):
                a = L05.evaluate(m, g, 77)
                self.assertEqual(a, L05.evaluate(m, g, 77))
                self.assertTrue(0 <= a["score"] <= 1)
                keys = keys or set(a["metrics"])
                self.assertEqual(set(a["metrics"]), keys)
                self.assertEqual(a["metrics"]["labels"] + a["metrics"]["no_label"], 64)

    def test_world_and_scoring_never_see_the_method(self):
        self.assertEqual(list(inspect.signature(L05.world).parameters), ["regime", "seed"])
        for f in (L05.world, L05.push, L05.trial, L05.signatures):
            self.assertNotIn("method", inspect.getsource(f))
            self.assertNotIn("POLICY", inspect.getsource(f))
        swapped = dict(POLICY, A=POLICY["G"], G=POLICY["A"])
        g = L05.evaluate("G", RIGID, 3)
        with mock.patch.object(L05, "POLICY", swapped):
            self.assertEqual(g, L05.evaluate("A", RIGID, 3))

    def test_learner_log_holds_no_truth(self):
        log = L05.push(quiet(20000.0), 0.0)
        self.assertEqual(set(log), {"xc", "xm", "tau", "gap", "model", "z"})

    def test_noise_does_not_depend_on_the_action(self):
        t = L05.world(RIGID, 4)[1]["practice"][0]
        a, b = L05.push(t, 0.0, contact=False), L05.push(t, 0.02, contact=False)
        self.assertEqual(a["xm"], b["xm"][: len(a["xm"])])

    def test_forearm_contact_is_silent_at_the_wrist(self):
        model, _ = L05.signatures(random.Random(1))
        self.assertEqual(model["forearm"][4:], [0.0] * 3)
        self.assertGreater(max(map(abs, model["tip"][4:])), 1e-3)

    def test_forearm_and_tip_share_the_same_upper_arm_geometry(self):
        # Zero wrist, same point expressed in both frames, must give the same shoulder and elbow torques.
        import prim_arm_fk as fk
        q = [0.0] * 43
        q[15:19] = [-0.6, 0.2, 0.1, 0.3]
        a = fk.arm_fk_full(q, "left", (0, 0, 0.75), (1, 0, 0, 0), (-0.084, 0.0, -0.035))
        b = fk.arm_fk_full(q[:19] + [0.4] + q[20:], "left", (0, 0, 0.75), (1, 0, 0, 0), (-0.084, 0.0, 0.0))
        self.assertLess(max(abs(x - y) for x, y in zip(a[3][3], b[3][3])), 1e-12)

    def test_clean_rigid_touch_reads_the_surface(self):
        t = quiet(20000.0, error=0.02)
        for m in ("base", "A", "B", "C", "F"):
            label = Learner(**POLICY[m]).learn(L05.push(t, 0.0))
            self.assertAlmostEqual(label, -0.02, delta=0.006, msg=m)

    def test_veto_rejects_forearm_and_keeps_tip(self):
        self.assertIsNotNone(Learner(**POLICY["D"]).learn(L05.push(quiet(20000.0), 0.0)))
        t = quiet(20000.0, edge=0.37, link="forearm")
        self.assertIsNone(Learner(**POLICY["D"]).learn(L05.push(t, 0.0)))
        self.assertIsNotNone(Learner(**POLICY["base"]).learn(L05.push(t, 0.0)))

    def test_no_contact_is_no_lesson_for_baseline(self):
        self.assertEqual(practise("base", quiet(20000.0, error=-0.045)), 0.0)
        self.assertGreater(practise("G", quiet(20000.0, error=-0.045)), 0.02)

    def test_favourite_fails_when_a_touch_is_too_soft_to_feel(self):
        """G's counterexample: estimate exactly right, target too soft to register, and G learns to aim past it."""
        t = quiet(25.0)
        self.assertEqual(practise("base", t), 0.0)
        self.assertGreater(practise("G", t), L05.TOL)

    def test_favourite_fails_when_touch_is_dead(self):
        t = quiet(20000.0)
        g, b = Learner(**POLICY["G"]), Learner(**POLICY["base"])
        for _ in range(8):
            g.learn(L05.push(t, g.c, contact=False))
            b.learn(L05.push(t, b.c, contact=False))
        self.assertEqual(b.c, 0.0)
        self.assertGreater(g.c, L05.DEEP)

    def test_new_session_starts_from_zero(self):
        made = []
        def make():
            made.append(Learner())
            self.assertEqual(made[-1].c, 0.0)
            return made[-1]
        L05.trial(make, RIGID, 9)
        self.assertEqual(len(made), 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
