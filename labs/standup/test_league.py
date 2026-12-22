import random
import tempfile
import unittest
from pathlib import Path

from floor import POSES, TEACHER, classify
from league import batch, choose, passed, population, rank, seeds, stats


class League(unittest.TestCase):
    def test_pose_router_uses_observations(self):
        for x, y, knee, pose in [(1, 0, 0, 'back'), (1, 0, 1, 'folded'), (-1, 0, 0, 'prone'),
                                 (0, -1, 0, 'left'), (0, 1, 0, 'right')]:
            s = {'derived': {'xfz': x, 'ylz': y}, 'motors': {'q': [knee] * 43}}
            self.assertEqual(classify(s), pose)

    def test_disjoint_starts_even_at_maximum_budget(self):
        all_seeds = set()
        for pose in POSES:
            for phase in ('evolve', 'collect', 'gate', 'audit'):
                for g in range(16 if phase == 'evolve' else 1):
                    ids = set(seeds(2000000, phase, pose, 400, g))
                    self.assertFalse(ids & all_seeds)
                    all_seeds.update(ids)

    def test_reproducible_elitism_and_bounded_mutation(self):
        rng = random.Random(100)
        elite = []
        for _ in range(100):
            pop = population(rng, elite)
            self.assertEqual(pop[:len(elite)], elite)
            self.assertEqual(len(set(pop)), 6)
            for roll, rate, settle, k1, k2, rise in pop:
                self.assertIn(roll, range(4))
                self.assertTrue(80 <= rate <= 120 and 650 <= settle <= 1150)
                self.assertTrue(520 <= k1 <= 720 and 240 <= k2 <= 340 and 90 <= rise <= 170)
            elite = pop[-2:]

    def test_fast_failures_do_not_win(self):
        def score(times):
            rows = [{'results': {'a': {'success': bool(t), 'first_s': t, 'invalid': False, 'fallen': False}}}
                    for t in times]
            return stats(rows, 'a')
        reliable, brittle = score([6., 7.]), score([1., None])
        self.assertLess(rank(reliable), rank(brittle))
        self.assertEqual(choose({'teacher': reliable, 'net': brittle}), 'teacher')
        self.assertEqual(choose({'teacher': reliable, 'tie': reliable}), 'teacher')

    def test_blind_check_is_a_veto_not_a_second_selection(self):
        old = {'stood': 22, 'n': 40, 'invalid': 0, 'penalized_s': 10.}
        candidate = {**old, 'stood': 34, 'penalized_s': 7.}
        board = {'teacher': old, 'fixed': old, 'previous': old, 'evolved': candidate}
        self.assertTrue(passed(board, 'evolved'))
        for change in ({'invalid': 1}, {'stood': 31}, {'penalized_s': 10.}):
            self.assertFalse(passed({**board, 'evolved': {**candidate, **change}}, 'evolved'))
        self.assertFalse(passed({**board, 'previous': candidate}, 'evolved'))

    def test_resume_skips_completed_jobs(self):
        class Pool:
            def imap_unordered(self, fn, jobs):
                for pose, seed, plans, _, _ in jobs:
                    calls.append(seed)
                    yield {'pose': pose, 'seed': seed, 'results': dict.fromkeys(plans)}
        calls = []
        jobs = [('left', i, {'teacher': (TEACHER, None)}, 1, False) for i in (3, 4)]
        with tempfile.TemporaryDirectory() as path:
            batch(Path(path), Pool(), 'gate', jobs[:1])
            result = batch(Path(path), Pool(), 'gate', jobs)
        self.assertEqual(calls, [3, 4])
        self.assertEqual([r['seed'] for r in result], [3, 4])


if __name__ == '__main__':
    unittest.main()
