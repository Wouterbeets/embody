"""Focused checks for L12. Run: python3 -I -B tests/test_L12.py"""

import inspect
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "studies")]
import L12 as L


class WorldChecks(unittest.TestCase):
    def test_exogenous_events_do_not_depend_on_policy(self):
        ep = L.draw("a", L.TRAIN)
        before = repr(ep)
        L.rollout(ep, lambda o: L.STOP)
        L.rollout(ep, lambda o: L.CONTINUE)
        self.assertEqual(before, repr(ep))
        self.assertEqual(before, repr(L.draw("a", L.TRAIN)))

    def test_world_never_receives_a_method_name(self):
        for f in (L.draw, L.World.__init__, L.World.act, L.World.observe, L.rollout, L.utility, L.test):
            self.assertNotIn("method", inspect.getsource(f))

    def test_cue_is_causally_inert(self):
        ep = L.draw("b", L.TRAIN)
        blind = L.rule([0.4, 0, 0, 0, 0.3, 0.4, 0.2, 0.9, 0.5])
        a = L.rollout(ep, blind)
        b = L.rollout(dict(ep, background=[0.0] * L.T), blind)
        self.assertEqual((a.x, a.v, a.progress, a.count), (b.x, b.v, b.progress, b.count))

    def test_cue_reliability_by_regime(self):
        def agreement(world):
            hit = n = 0
            for i in range(300):
                e = L.draw(f"c{i}", world)
                for t in range(L.T):
                    due = any(abs(p) > 0.15 for p in e["push"][t : t + 3])
                    hit += due == bool(e["background"][t])
                    n += 1
            return hit / n

        # Small bumps are missed by the 0.15 cut, so tolerances are loose.
        self.assertAlmostEqual(agreement(L.TRAIN), 0.9, delta=0.04)
        self.assertAlmostEqual(agreement(L.WORLDS["spurious background"]), 0.5, delta=0.03)

    def test_held_out_load_is_outside_training(self):
        self.assertGreater(L.WORLDS["held-out load"]["load"][0], L.TRAIN["load"][1])

    def test_step_depends_on_the_free_foot(self):
        for phase, stumbles in ((0.25, 0), (0.75, 1)):
            w = L.World(dict(L.draw("d", L.TRAIN), phase=phase, push=[0.0] * L.T))
            w.x = 0.5
            w.act(L.STEP, 1.0)
            self.assertEqual(w.stumbles, stumbles)

    def test_observation_is_mirror_symmetric(self):
        ep = L.draw("e", L.TRAIN)
        ep["noise"] = [[0.0] * 5 for _ in range(L.T)]
        a, b = L.World(ep), L.World(dict(ep, phase=ep["phase"] + 0.5))
        a.x, a.v, b.x, b.v = 0.3, 0.2, -0.3, -0.2
        (oa, sa), (ob, sb) = a.observe(), b.observe()
        self.assertEqual(sa, -sb)
        for u, v in zip(oa, ob):
            self.assertAlmostEqual(u, v)

    def test_fall_scores_zero(self):
        w = L.World(L.draw("f", L.TRAIN))
        w.progress, w.fallen = 90.0, True
        self.assertEqual(L.utility(w), 0.0)


class LearnerChecks(unittest.TestCase):
    def test_gradient_matches_finite_difference(self):
        r = random.Random(1)
        x = [r.gauss(0, 1) for _ in range(7)] + [1.0]
        target = [(0, 1.0, 1.0), (1, 0.3, 0.5)]

        def loss(net):
            h = net.latent(x)
            p = L.sigmoid(net.out(h, 0))
            return -math.log(p) + 0.25 * (net.out(h, 1) - 0.3) ** 2

        def make():
            net = L.Net("g", 8, 5, 2, [0])
            q = random.Random(2)
            net.o = [[q.gauss(0, 0.5) for _ in row] for row in net.o]
            return net

        base, moved = make(), make()
        moved.step(x, target, 1e-6)
        for name in ("w", "o"):
            for i, row in enumerate(getattr(base, name)):
                for j, old in enumerate(row):
                    analytic = (old - getattr(moved, name)[i][j]) / 1e-6
                    up, down = make(), make()
                    getattr(up, name)[i][j] += 1e-5
                    getattr(down, name)[i][j] -= 1e-5
                    self.assertAlmostEqual(analytic, (loss(up) - loss(down)) / 2e-5, places=4)

    def test_every_arm_spends_the_same_simulated_episodes(self):
        real, used = L.rollout, []
        L.fit_outcomes.cache_clear()
        try:
            for m in ["base", *"ABCDEGH"]:
                n = [0]

                def counted(*a, **k):
                    n[0] += 1
                    return real(*a, **k)

                L.rollout = counted
                L.learn(m, 77)
                used.append(n[0])
        finally:
            L.rollout = real
        self.assertEqual(used, [L.BUDGET] * 8)

    def test_swap_control_shares_the_fitted_model(self):
        d, f = L.learn("D", 77)[0], L.learn("F", 77)[0]
        seen = set()
        for i in range(30):
            log = []
            L.rollout(L.draw(f"s{i}", L.TRAIN), d, log)
            for row in log:
                seen.add((d(row[1]), f(row[1])))
        self.assertIn((L.BRACE, L.STEP), seen)
        self.assertNotIn(L.STOP, {b for a, b in seen if a != L.STOP})

    def test_favourite_fails_when_the_cue_misleads(self):
        """Counterexample fixture: with an inverted cue the action-conditioned model drops below a cue-blind rule."""
        d = L.learn("D", 77)[0]
        blind = L.rule([0.35, 0, 0, 0, 0.3, 0.45, 0.25, 1.0, 0.55])
        world = {"load": (0.0, 1.0), "agree": 0.1}

        def score(p, w):
            return sum(map(L.utility, L.test(p, w, "z", 200))) / 200

        self.assertGreater(score(d, L.TRAIN), score(blind, L.TRAIN))
        self.assertLess(score(d, world), score(blind, world))


class ContractChecks(unittest.TestCase):
    def test_deterministic_and_compact(self):
        import campaign as c

        a = L.evaluate("base", "held-out load", 5)
        L._evaluate.cache_clear()
        self.assertEqual(a, L.evaluate("base", "held-out load", 5))
        c.observation(a)
        a["metrics"]["falls"] = -1
        self.assertNotEqual(a, L.evaluate("base", "held-out load", 5))


if __name__ == "__main__":
    unittest.main(verbosity=2)
