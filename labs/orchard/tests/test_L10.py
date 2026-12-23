"""python3 -I -B tests/test_L10.py"""
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies"))
import L10 as S

ARMS = ["base", *"ABCDEFGH"]


def drive(world, method):
    policy, acts = S.make_policy(method), []
    _, cues, kept = world
    for t, (cue, ok) in enumerate(zip(cues, kept)):
        go = policy.act(cue) or t < S.WARM
        policy.learn(cue, go, ok if go else None)
        acts.append(go)
    return acts


def fixed(kept, cues):
    """Hand-made world: a kept/missed script after a warm-up of successes in context A."""
    n = S.STEPS
    assert len(kept) == len(cues) == n
    return [0.9] * S.WARM + [0.9 if k else 0.1 for k in kept], [0] * S.WARM + cues, [True] * S.WARM + kept


class Fairness(unittest.TestCase):
    def worlds(self):
        for r in S.REGIMES:
            yield from S.worlds(r, "L10-test-" + r, 6)

    def test_deterministic_without_global_random(self):
        for m in ARMS:
            random.seed(1)
            a = S.evaluate(m, S.REGIMES[1], 5)
            random.seed(2)
            self.assertEqual(a, S.evaluate(m, S.REGIMES[1], 5))

    def test_future_outcomes_and_cues_cannot_change_past_actions(self):
        for chance, cues, kept in self.worlds():
            cut = 130
            other = chance, cues[:cut] + [1 - c for c in cues[cut:]], kept[:cut] + [not k for k in kept[cut:]]
            for m in ARMS:
                self.assertEqual(drive((chance, cues, kept), m)[:cut], drive(other, m)[:cut])

    def test_withheld_outcomes_are_never_seen(self):
        for chance, cues, kept in self.worlds():
            for m in ARMS:
                acts = drive((chance, cues, kept), m)
                hidden = [k if a else not k for k, a in zip(kept, acts)]
                self.assertEqual(acts, drive((chance, cues, hidden), m))

    def test_truth_does_not_reach_policy(self):
        for chance, cues, kept in self.worlds():
            for m in ARMS:
                a = S.play((chance, cues, kept), S.make_policy(m))
                b = S.play(([0.9] * len(chance), cues, kept), S.make_policy(m))
                self.assertEqual(a[:3], b[:3])

    def test_same_world_for_every_method(self):
        seen, real = [], S.play
        try:
            S.play = lambda w, p: (seen.append(w), real(w, p))[1]
            for m in ARMS:
                S.evaluate(m, S.REGIMES[2], 9)
        finally:
            S.play = real
        blocks = [seen[i:i + S.EPISODES] for i in range(0, len(seen), S.EPISODES)]
        self.assertEqual(len(blocks), 9)
        self.assertTrue(all(b == blocks[0] for b in blocks))

    def test_regimes_differ_only_in_success_chance(self):
        a, b, c = (S.make_world(r, random.Random(3)) for r in S.REGIMES)
        self.assertEqual(a[1], b[1])
        self.assertEqual(a[1], c[1])
        self.assertTrue(a[0][:S.WARM] == b[0][:S.WARM] == c[0][:S.WARM])

    def test_schema_and_accounting(self):
        for r in S.REGIMES:
            for m in ARMS:
                x = S.evaluate(m, r, 4)
                k = x["metrics"]
                self.assertEqual(k["opportunities"], S.EPISODES * S.STEPS)
                utility = (k["attempts"] - 2 * k["misses"]
                           + S.WITHHELD * (k["opportunities"] - k["attempts"])) / k["opportunities"]
                self.assertAlmostEqual(x["score"], (utility + 1) / 2)
                self.assertTrue({"withheld_good", "attempted_bad"} <= set(k))


class Mechanics(unittest.TestCase):
    def test_change_point_matches_brute_force(self):
        h, prior, n = 0.07, 0.6, 2.0
        rng = random.Random(0)
        m = S.ChangePoint(h, prior, n)
        runs = [(1.0, prior * n, (1 - prior) * n)]
        for _ in range(40):
            runs = [(h, prior * n, (1 - prior) * n)] + [(w * (1 - h), a, b) for w, a, b in runs]
            if rng.random() < 0.3:
                m.idle()
            else:
                ok = rng.random() < 0.6
                m.learn(ok, False)
                runs = [(w * (a if ok else b) / (a + b), a + ok, b + (not ok)) for w, a, b in runs]
                z = sum(w for w, _, _ in runs)
                runs = [(w / z, a, b) for w, a, b in runs]
            self.assertAlmostEqual(m.value(), sum(w * a / (a + b) for w, a, b in runs), delta=0.01)

    def test_shell_opens_probes_and_backs_off(self):
        s = S.Shell(S.Streak(2), 0.001, 3, 2.0)
        acts = []
        for _ in range(16):
            go = s.act(0)
            s.learn(0, go, False if go else None)
            acts.append(int(go))
        self.assertEqual(acts, [1, 1, 0, 0, 0, 1] + [0] * 6 + [1] + [0] * 3)

    def test_rearm_probes_once_per_entry(self):
        p = S.make_policy("H", dict(rate=1.0, boost=0.0, threshold=0.5, debounce=2))
        acts = []
        for cue in [0] * 5 + [1] * 5 + [0] * 5 + [1] * 5:
            go = p.act(cue)
            p.learn(cue, go, False if go else None)
            acts.append(int(go))
        self.assertEqual(acts, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0])


class WhereFavouritesFail(unittest.TestCase):
    def test_keying_learns_a_global_failure_twice(self):
        # Total failure after step 40, irrelevant cue switching every 20: keyed trust pays for both cues.
        cues = [(t // 20) % 2 for t in range(S.STEPS)]
        kept = [t < 40 for t in range(S.STEPS)]
        w = fixed(kept, cues)
        shell = dict(rate=0.3, boost=0.0, threshold=0.2, cool=1000, backoff=1.0)
        base = S.play(w, S.make_policy("base", shell))
        keyed = S.play(w, S.make_policy("E", shell))
        self.assertEqual(keyed[1], 2 * base[1])

    def test_context_rearm_never_notices_recovery_without_a_switch(self):
        cues = [0] * S.STEPS
        kept = [not 20 <= t < 60 for t in range(S.STEPS)]
        w = fixed(kept, cues)
        self.assertEqual(sum(drive(w, "H")[S.WARM + 60:]), 0)
        self.assertGreater(sum(drive(w, "base")[S.WARM + 60:]), 170)

    def test_lifetime_ledger_outvotes_new_misses(self):
        w = fixed([False] * S.STEPS, [0] * S.STEPS)
        first_hold = {m: drive(w, m)[S.WARM:].index(False) for m in ("A", "F")}
        self.assertEqual(first_hold["F"], 4)
        self.assertGreater(first_hold["A"], 3 * first_hold["F"])


if __name__ == "__main__":
    unittest.main()
