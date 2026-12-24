"""Run from the kit root: python3 -I -B tests/test_L14.py [TestCase.test_name]"""

import collections
import importlib.util
import inspect
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("L14", ROOT / "studies/L14.py")
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)
METHODS = ["base", *"ABCDEFGH"]
REGIMES = ["stable world", "late sensor addition", "new goal after practice"]
STABLE, LATE, NEW = REGIMES


class Recorder(L.Learner):
    """Learner that writes down every lesson it is given."""

    def __init__(self, key, cfg):
        super().__init__(key, cfg)
        self.log = []

    def practise(self, skill, k, xs, ys):
        self.log.append((skill, k, repr((xs, ys))))
        super().practise(skill, k, xs, ys)


def lessons(method, regime, key="t/0"):
    world, body = L.World(regime, key, L.CONFIG), Recorder(key, L.CONFIG)
    L.live(L.scheduler(method, key), world, body)
    return body.log


class Fairness(unittest.TestCase):
    def test_same_lessons_in_every_arm(self):
        for regime in (STABLE, NEW):
            want = sorted(lessons("base", regime))
            for m in METHODS[1:]:
                self.assertEqual(sorted(lessons(m, regime)), want, (m, regime))

    def test_late_regime_same_labels_and_events(self):
        # Only the visibility of the late sensor may differ between orders.
        def strip(log):
            return sorted((s, k, str([x[:12] for x in eval(r)[0]]), str(eval(r)[1])) for s, k, r in log)

        want = strip(lessons("base", LATE))
        for m in "BGH":
            self.assertEqual(strip(lessons(m, LATE)), want)

    def test_orders(self):
        for m in METHODS:
            log = [s for s, _, _ in lessons(m, STABLE)]
            self.assertEqual(collections.Counter(log), dict.fromkeys(L.SKILLS, L.LESSONS))
        n = L.LESSONS
        for m, head in zip("ACDE", ("sight", "touch", "balance", "recovery")):
            self.assertEqual(set(L.make_order(m, "k")[:n]), {head})
        self.assertEqual(set(L.make_order("B", "k")[: 3 * n]), set(L.TASK))
        self.assertEqual(L.make_order("H", "k")[::n], ["lift", "grasp", "reach", "recovery", *L.SENSES[::-1]])
        self.assertEqual(len(set(L.make_order("F", "k")[::n])), 7)

    def test_names_only_reach_the_ordering(self):
        users = [n for n, f in vars(L).items() if inspect.isfunction(f) and "method" in inspect.signature(f).parameters]
        self.assertEqual(sorted(users), ["evaluate", "grow", "make_order", "scheduler"])
        source = (ROOT / "studies/L14.py").read_text()
        for name in ("World", "Learner", "PrivateLearner"):
            body = re.search(rf"^class {name}:\n(?:(?:[ ].*)?\n)+", source, re.M).group()
            self.assertGreater(body.count("\n"), 10)
            self.assertIsNone(re.search(r"\bmethod\b", body))


class Ablation(unittest.TestCase):
    def test_order_has_zero_effect_without_sharing(self):
        for regime in (STABLE, NEW):
            want = L.evaluate("base", regime, 1, private=True)
            for m in "ABFGH":
                self.assertEqual(L.evaluate(m, regime, 1, private=True), want, (m, regime))


class World(unittest.TestCase):
    def test_late_sensor_is_silent_then_clean(self):
        w = L.World(LATE, "k", L.CONFIG)
        lo = 4 * w.noisy
        x = [i / 20 for i in range(12)]
        self.assertEqual(w.sense(x, [1] * 4, w.arrival - 1)[12:], [0.0] * 4)
        after = w.sense(x, [1] * 4, w.arrival)
        self.assertEqual(after[12:], x[lo : lo + 4])
        self.assertNotEqual(after[lo : lo + 4], x[lo : lo + 4])
        for regime in (STABLE, NEW):
            self.assertEqual(L.World(regime, "k", L.CONFIG).sense(x, [1] * 4, 10**9), x + [0.0] * 4)

    def test_no_skill_is_always_a_prerequisite(self):
        uses = collections.Counter()
        for i in range(400):
            w = L.World(STABLE, i, L.CONFIG)
            for s in L.SENSES:
                uses[s] += any(s in w.recipe[t] for t in L.TASK)
        for s in L.SENSES:
            self.assertTrue(0.5 < uses[s] / 400 < 0.95, uses)
        self.assertLess(max(uses.values()) - min(uses.values()), 60)


class Learning(unittest.TestCase):
    def test_deterministic(self):
        for m in ("base", "G"):
            self.assertEqual(L.evaluate(m, LATE, 3), L.evaluate(m, LATE, 3))

    def test_library_is_sound(self):
        for m in METHODS:
            _, b = L.grow(m, STABLE, 5, 0, L.CONFIG)
            self.assertLessEqual(len(b.units), L.CONFIG["capacity"])
            for n, (_, x, y) in b.units.items():
                for p in (x, y):
                    self.assertTrue(p < n and (p < L.CHANNELS or p in b.units))
            for nodes, w in b.heads.values():
                self.assertEqual(len(w), len(nodes) + 1)
                self.assertTrue(all(n < L.CHANNELS or n in b.units for n in nodes))

    def test_beats_guessing_the_mean(self):
        wins = 0
        for life in range(6):
            w, b = L.grow("base", STABLE, 7, life, L.CONFIG)
            blank = L.Learner("k", L.CONFIG)
            for s in L.SKILLS:
                blank.heads[s] = ([], [sum(w.lesson(s, 0, 0)[1]) / L.BATCH])
            wins += L.grade(w, b)[1]["touch"] > L.grade(w, blank)[1]["touch"]
        self.assertGreaterEqual(wins, 5)


class Counterexample(unittest.TestCase):
    """A fixture where 'senses first' must be useless: no skill is built from a sensory part."""

    def test_senses_first_has_nothing_to_offer(self):
        for i in range(30):
            w = L.World(STABLE, i, dict(L.CONFIG, share=0.0))
            for s in L.SKILLS[3:]:
                self.assertTrue(all(isinstance(v, int) for v in w.recipe[s][1:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
