"""Run: python3 -I -B tests/test_L16.py"""

import inspect
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "public"), str(ROOT / "studies")]
import L16 as m
from catalog import LABS

REGIMES = LABS["L16"]["regimes"]
SCRATCH = 910003


def block(regime=REGIMES[0], seed=SCRATCH):
    return m.lineage(regime, seed, 0)


def total(genome, test):
    by, _ = m.exam(m.fixed(genome), test)
    return m.mean(by)


class Checks(unittest.TestCase):
    def test_contract_and_equal_practice(self):
        self.assertEqual(set(m.BUILDERS), {"base", *LABS["L16"]["arms"]})
        for regime in REGIMES:
            parents, _, dev, *_ = block(regime)
            for build in m.BUILDERS.values():
                bench = m.Bench(dev)
                build(parents, bench)
                self.assertEqual(bench.used, m.PRACTICE)

    def test_repeatable_without_cache(self):
        a = m.evaluate("D", REGIMES[2], SCRATCH)
        m.evaluate("A", REGIMES[0], 5)
        m.raise_parents.cache_clear()
        m.lineage.cache_clear()
        self.assertEqual(a, m.evaluate("D", REGIMES[2], SCRATCH))
        self.assertGreaterEqual(len(a["metrics"]), 2)

    def test_world_and_scoring_never_see_the_arm(self):
        for f in (m.draw_body, m.draw_case, m.rollout, m.exam, m.lineage.__wrapped__, m.raise_parents.__wrapped__):
            self.assertFalse({"method", "arm", "name"} & set(inspect.signature(f).parameters))
        # the same settings score the same whichever builder supplied them
        _, _, _, test, *_ = block()
        self.assertEqual(total(m.ANCESTOR, test), total(tuple(m.ANCESTOR), test))

    def test_no_future_leak(self):
        _, _, _, test, *_ = block()
        for case in test[:6]:
            t = 80
            path = case.path[:t] + [1e6] * (m.STEPS - t)  # nothing after t can score
            a = m.rollout(m.ANCESTOR, case._replace(path=path)).score
            b = m.rollout(m.ANCESTOR, case._replace(path=path, obs=case.obs[:t] + [9.0] * (m.STEPS - t))).score
            self.assertEqual(a, b)

    def test_features_use_warmup_only_and_practice_has_no_drift_or_composition(self):
        _, _, dev, test, _, _ = block(REGIMES[2])
        self.assertEqual({c.kind for c in dev}, {0, 1})
        self.assertEqual({c.kind for c in test}, {0, 1, 2})
        self.assertTrue(all(len(c.obs) == m.STEPS and len(c.feats) == 3 for c in test))

    def test_policy_gets_features_not_labels(self):
        parents, _, dev, test, *_ = block()
        relabelled = [c._replace(kind=2 - c.kind) for c in test]
        for build in m.BUILDERS.values():
            policy = build(parents, m.Bench(dev))
            self.assertEqual(
                [m.rollout(policy(c.feats)[0], c, policy(c.feats)[1]) for c in test],
                [m.rollout(policy(c.feats)[0], c, policy(c.feats)[1]) for c in relabelled],
            )

    def test_merge_rules(self):
        a, b = list(m.ANCESTOR), list(m.ANCESTOR)
        a[0], a[5], b[5], b[1] = 100.0, 2.0, 3.0, 20.0
        self.assertEqual(m.merge(tuple(a), tuple(b)), (100.0, 20.0, 0.30, 0.05, 25.0, 2.0))

    def test_patches_are_small(self):
        for regime in REGIMES:
            for g in block(regime)[0]:
                self.assertLessEqual(len(m.patch(g)), m.PATCH_MAX)

    def test_clean_merge_that_backfires(self):
        """No line in common, both parents fine, union far worse than the better parent."""
        parents, _, dev, test, *_ = block("compatible", 910003)
        self.assertFalse(m.patch(parents[0]) & m.patch(parents[1]))
        run = lambda k: m.mean(m.exam(m.BUILDERS[k](parents, m.Bench(dev)), test)[0])
        self.assertLess(run("A"), run("base") - 0.15)
        self.assertGreater(run("H"), run("A") + 0.15)  # behaviour check catches it

    def test_checks_can_be_fooled(self):
        """Selector and veto both pass practice, then lose once the environment drifts."""
        parents, _, dev, test, *_ = block("shifting environment", 910071)
        run = lambda k: m.mean(m.exam(m.BUILDERS[k](parents, m.Bench(dev)), test)[0])
        self.assertLess(run("H"), run("base") - 0.05)
        self.assertLess(run("D"), run("base") - 0.05)


if __name__ == "__main__":
    unittest.main(verbosity=2)
