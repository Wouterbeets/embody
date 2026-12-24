"""Run: python3 -I -B tests/test_L13.py"""
import ast
import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "studies")]
import L13 as s

ARMS = ["base", *"ABCDEFGH"]


class Checks(unittest.TestCase):
    def worlds(self, held, n=60):
        return [s.World(f"t{k}", held, k % 2 == 1) for k in range(n)]

    def test_dag_is_ordered_and_bounded(self):
        for w in self.worlds(False):
            for i, chain in w.chain.items():
                self.assertEqual(chain[-1], i)
                self.assertLessEqual(len(chain), s.MAX_CHAIN)
                for n, j in enumerate(chain):
                    self.assertTrue(set(w.parents[j]) <= set(chain[:n]))

    def test_held_out_steps_never_run_in_practice(self):
        for w in self.worlds(True):
            self.assertTrue(w.held)
            self.assertEqual(set(w.test), w.held)
            run = {(j, c) for i, c in w.menu for j in w.chain[i]}
            self.assertFalse(run & w.held)
            for i in w.real:
                self.assertGreaterEqual(sum((i, c) in w.menu for c in range(s.CONTEXTS)), 2)

    def test_distractors_are_untested_and_trap_changes_tags_only(self):
        a, b = s.World("x", False, False), s.World("x", False, True)
        self.assertFalse({i for i, _ in a.test} & a.noise)
        for k in ("chain", "grip", "aim", "slip", "coin", "menu", "test"):
            self.assertEqual(getattr(a, k), getattr(b, k))
        for m in ARMS:
            x, y = (s.episode(s.make_policy(m, "x"), "easy reset", "x", t) for t in (False, True))
            if m != "C":
                self.assertEqual(x, y)

    def test_luck_is_shared_and_fixed_by_trial(self):
        """Two scripted policies that agree at trial t meet the same luck there, whatever came before."""
        w = s.World("luck", False, False)
        d = sorted(w.noise)[0]
        for w.coin[d] in (0.5,):
            logs = []
            for first in ((d, 0), (w.real[-1], 1)):
                got = []

                class Spy(s.Record):
                    def note(self, task, tag, oks):
                        got.append(oks)
                        super().note(task, tag, oks)

                s.practise(w, lambda r, tag: first if r.t < 10 else (d, 0), (40, 1e9, 1, 0), "q",
                           record=Spy(w.menu, w.chain, w.parents))
                logs.append(got[10:])
            self.assertEqual(*logs)

    def test_budgets(self):
        for m in ARMS:
            for g, (n, purse, _, _) in s.REGIMES.items():
                r = s.episode(s.make_policy(m, "b"), g, "b", True)
                self.assertLessEqual(r["trials"], n)
                self.assertLessEqual(r["cost"], purse)
                if purse > 1e6:
                    self.assertEqual(r["trials"], n)

    def test_costs_by_hand(self):
        w = s.World("cost", False, False)
        i = w.real[0]  # a root: one step, so a fall costs 1 + 3 and a success 1 + 1
        r = s.episode(lambda rec, tag: (i, 0), "costly recovery", "cost", False)
        self.assertEqual(r["cost"], 4 * r["falls"] + 2 * (r["trials"] - r["falls"]))

    def test_frozen_learner(self):
        w = s.World("f", False, False)
        l, _, _ = s.practise(w, s.make_policy("base", "f"), (30, 1e9, 1, 0), "f")
        before = json.dumps(sorted((str(k), v) for k, v in l.w.items() if any(v)))
        s.competence(w, l)
        self.assertEqual(before, json.dumps(sorted((str(k), v) for k, v in l.w.items() if any(v))))
        with self.assertRaises(RuntimeError):
            l.update(w.real[0], 0, 0, 0, 0, 1)

    def test_scoring_ends(self):
        w = s.World("p", False, False)
        naive = s.competence(w, s.Learner())
        for (i, c), p in naive.items():
            self.assertLessEqual(p, (1 / 9) ** len(w.chain[i]) + 1e-12)
        know = s.Learner(share=False)
        for i in w.real:
            for c in range(s.CONTEXTS):
                g, a = know.rows(i, 0, c)
                g[0][w.grip[i]] = a[0][w.aim[i][c]] = 1.0
        for (i, c), p in s.competence(w, know).items():
            self.assertGreater(p, 0.92 ** s.MAX_CHAIN)

    def test_exact_score_matches_sampling(self):
        w = s.World("mc", False, False)
        l, _, _ = s.practise(w, s.make_policy("base", "mc"), (60, 1e9, 1, 0), "mc")
        r, hits, n = random.Random(1), 0, 20000
        for _ in range(n):
            i, c = r.choice(w.test)
            ok = True
            for j in w.chain[i]:
                g, a = l.greedy(j, w.family[j], c)
                ok = ok and w.step(j, c, r.choice(g), r.choice(a), r.random())
            hits += ok
        e = s.competence(w, l)
        self.assertAlmostEqual(hits / n, sum(e.values()) / len(e), delta=0.012)

    def fixture(self, method, budget, break_one=False):
        tot = 0
        for k in range(80):
            w = s.World(f"g{k}", False, False)
            if break_one:
                bad = w.real[0]
                w.slip[bad] = 1.0
                w.chain = {i: tuple(j for j in ch if j != bad or i == j) for i, ch in w.chain.items()}
            l, _, _ = s.practise(w, s.make_policy(method, f"g{k}"), budget, f"g{k}")
            tot += sum(s.competence(w, l).values()) / len(w.test)
        return tot / 80

    def test_replay_loses_when_falls_are_very_dear(self):
        """Fixture against G: it seeks out failures, so a steep price per fall buys it fewer trials."""
        dear = (80, 320.0, 12.0, False)
        self.assertLess(self.fixture("G", dear), self.fixture("base", dear) - 0.02)

    def test_replay_survives_one_impossible_skill(self):
        """My first guess at G's failure was wrong; kept as a regression check."""
        cheap = (80, 1e9, 0.25, False)
        self.assertGreater(self.fixture("G", cheap, True), self.fixture("base", cheap, True) - 0.02)

    def test_method_name_reaches_the_policy_only(self):
        tree = ast.parse((ROOT / "studies/L13.py").read_text())
        users = {f.name for f in tree.body if isinstance(f, (ast.FunctionDef, ast.ClassDef))
                 if any(isinstance(n, ast.Name) and n.id in ("method", "KNOB") for n in ast.walk(f))}
        self.assertEqual(users, {"make_policy", "evaluate"})

    def test_repeatable_and_in_range(self):
        for m in ARMS:
            for g in s.REGIMES:
                x = s.evaluate(m, g, 7, episodes=4)
                s.evaluate("G", g, 8, episodes=2)
                self.assertEqual(x, s.evaluate(m, g, 7, episodes=4))
                self.assertTrue(0 <= x["score"] <= 1)
                self.assertLess(len(json.dumps(x)), 768)


if __name__ == "__main__":
    unittest.main()
