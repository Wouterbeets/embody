"""Run: python3 -I -B tests/test_L06.py [TestClass ...]"""
import inspect
import json
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "studies"), str(ROOT / "public")]
import L06 as m

SENSOR, BOTH = m.REGIMES["sensor drift"], m.REGIMES["both with noise"]


def moves(seed, n=m.N_OBS):
    r = random.Random(seed)
    return [(m.pose_in_box(r), m.glide(r)) for _ in range(n)]


class Geometry(unittest.TestCase):
    def test_derivatives_match_finite_differences(self):
        r = random.Random(1)
        e, v = m.pose_in_box(r), m.glide(r)
        x = [r.uniform(-0.05, 0.05) for _ in range(11)]
        f = lambda x: m.mark_model(e, v, m.MARKS[0], x[:7], x[7], x[8:])
        _, cols = f(x)
        for i in range(11):
            hi, lo = x[:], x[:]
            hi[i] += 1e-5
            lo[i] -= 1e-5
            for k in range(3):
                self.assertAlmostEqual((f(hi)[0][k] - f(lo)[0][k]) / 2e-5, cols[i][k], places=6)

    def test_hit_chance(self):
        r = random.Random(2)
        sd = 0.009
        hits = sum(math.hypot(*(r.gauss(0, sd) for _ in range(3))) <= m.TOL for _ in range(20000)) / 20000
        self.assertAlmostEqual(hits, m.hit_chance(3 * sd * sd), delta=0.015)


class Truth(unittest.TestCase):
    def test_twins_cannot_be_told_apart_by_any_motion(self):
        for seed in range(20):
            a, b = m.World("twin_body", SENSOR, seed), m.World("twin_world", SENSOR, seed)
            self.assertNotEqual(a.s, b.s)
            for u, v in moves(seed + 50):
                x, y = a.probe(u, v), b.probe(u, v)
                self.assertEqual(x["e"], y["e"])
                self.assertIsNone(x["marks"][1])
                self.assertLess(math.dist(x["marks"][0], y["marks"][0]), 1e-12)

    def test_twins_need_different_commands(self):
        far = 0
        for seed in range(20):
            a, b = m.World("twin_body", SENSOR, seed), m.World("twin_world", SENSOR, seed)
            t = a.targets[0]
            ideal = [x + s for x, s in zip(t[0], a.s)]
            self.assertLess(a.miss_distance(ideal, t), 1e-9)
            far += b.miss_distance(ideal, t) > m.TOL
        self.assertGreater(far, 15)

    def test_sensor_offset_is_invisible_in_encoder(self):
        for seed in range(10):
            a, b = m.World("body", SENSOR, seed), m.World("none", SENSOR, seed)
            for u, v in moves(seed):
                self.assertEqual(a.probe(u, v)["e"], b.probe(u, v)["e"])

    def test_kinds_do_not_change_luck(self):
        a, b = m.World("body", BOTH, 5), m.World("world", BOTH, 5)
        self.assertEqual((a.events, a.targets), (b.events, b.targets))


class Contract(unittest.TestCase):
    def test_budget_and_reveal_order(self):
        w = m.World("none", SENSOR, 3)
        for u, v in moves(3):
            w.probe(u, v)
        with self.assertRaises(ValueError):
            w.probe(list(m.HOME), m.STILL)

        def peek(probe, reveal, stream):
            return reveal()

        original, m.act = m.act, lambda policy, probe, reveal, stream: peek(probe, reveal, stream)
        try:
            with self.assertRaises(ValueError):
                m.episode(m.POLICIES["base"], "none", SENSOR, 3)
        finally:
            m.act = original

    def test_names_stay_out_of_world_and_scorer(self):
        for part in (m.World, m.episode, m.block, m.act):
            self.assertNotIn("method", inspect.getsource(part))
        self.assertIs(m.POLICIES["H"][0], m.POLICIES["base"][0])

    def test_same_policy_same_result_and_schema(self):
        a = m.evaluate("base", "both with noise", 12345)
        self.assertEqual(a, m.evaluate("base", "both with noise", 12345))
        b = m.evaluate("H", "both with noise", 12345)
        self.assertEqual(set(a["metrics"]), set(b["metrics"]))
        self.assertLess(len(json.dumps(b)), 768)
        x = b["metrics"]
        self.assertEqual(x["hits"] + x["miss"] + x["abstain"], x["reaches"])

    def test_observations_carry_no_truth(self):
        w = m.World("both", BOTH, 9)
        self.assertEqual(set(w.probe(*moves(1)[0])), {"t", "u", "v", "e", "marks"})


class Solver(unittest.TestCase):
    def test_error_vanishes_with_noise(self):
        """At the working noise level the prior shrinks estimates on purpose; without noise it must not bias them."""
        saved = m.NOISE, m.ENC_SD
        m.NOISE, m.ENC_SD = 0.001, 0.0
        try:
            worst = []
            for seed in range(700, 712):
                w = m.World("body", BOTH, seed, vis_sd=0.0, outlier=0.0)
                w.k_body, w.ramp = 0, 0.0
                est = m.estimate([w.probe(u, v) for u, v in moves(seed + 8)])
                worst.append(max(w.miss_distance(m.plan(est, t)[0], t) for t in w.targets))
        finally:
            m.NOISE, m.ENC_SD = saved
        self.assertLess(max(worst), 0.004)

    def test_encoder_solver_finds_actuator_offset(self):
        w = m.World("body", m.REGIMES["actuator drift"], 21)
        w.k_body, w.ramp = 0, 0.0
        est = m.fit_encoder([w.probe(u, v) for u, v in moves(4)])
        self.assertLess(max(abs(a - b) for a, b in zip(est["a"], w.a)), 0.006)


class FavouriteFails(unittest.TestCase):
    """The best arm on scratch seeds (G) must be beaten by an unidentifiable case, not rescued by it."""

    def test_G_is_wrong_on_twins(self):
        missed = right = 0
        for seed in range(6):
            for kind in ("twin_body", "twin_world"):
                ep = m.episode(m.POLICIES["G"], kind, SENSOR, 600 + seed)
                right += ep["right"]
                missed += sum(d > m.TOL for d, t in zip(ep["dist"], ep["world"].targets) if not t[2])
        self.assertLessEqual(right, 6)
        self.assertGreater(missed, 18)  # of 36 pelvis-fixed reaches


if __name__ == "__main__":
    unittest.main()
