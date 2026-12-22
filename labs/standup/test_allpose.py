import json
import math
import os
import unittest
from pathlib import Path
from types import SimpleNamespace

import allpose
import campaign
import floor
import qualify
import recovery


class Prior:
    mean = [0.] * 29
    scale = [1.] * 29

    def choose(self, x, default):
        self.velocity = x[8:10]
        return 240


class AllPose(unittest.TestCase):
    def test_quarter_turn_does_not_change_prior_or_relax_guard(self):
        prior = Prior()
        for vx, vy in ((1, 2), (2, -1), (-1, -2), (-2, 1)):
            x = [0.] * 29
            x[8:10] = vx, vy
            self.assertEqual(allpose.swing_choice(x, prior, 270), 240)
            self.assertEqual(prior.velocity, [1, 2])
        for value in (math.inf, math.nan, 12.):
            self.assertEqual(allpose.swing_choice([value] * 29, prior, 270), 270)

    def test_no_short_move_scores_as_a_completed_stand(self):
        rows = [{'first_s': first, 'success': first is not None, 'invalid': False, 'attempts': attempts,
                 'events': [{'event': 'roll_result', 'aligned': True}]} for first, attempts in ((6., 1), (10., 2), (None, 1))]
        score = qualify.stats(rows, 20)
        self.assertEqual((score['stood'], score['first_attempt'], score['cost']), (2, 1, 12.))

    def test_holdout_requires_95_percent_and_no_invalid_motion(self):
        stats = {'candidate': {'n': 40, 'stood': 38, 'invalid': 0, 'cost': 7}, 'teacher': {'stood': 12, 'cost': 17}}
        self.assertTrue(qualify.qualified(stats, 'mixed'))
        self.assertFalse(qualify.qualified(stats, 'trap'))
        for change in ({'invalid': 1}, {'stood': 37}, {'n': 39}, {'cost': 17}):
            self.assertFalse(qualify.qualified({**stats, 'candidate': {**stats['candidate'], **change}}, 'left'))

    def test_mirroring_an_entry_does_not_replace_the_original(self):
        left = [125, 180] + list(range(86))
        right = {'motion': [100] * 88}
        bank = {'left': [{'motion': left}], 'right': [right]}
        result = qualify.library(bank, SimpleNamespace(mirror_pose=lambda q: [-v for v in q]))
        self.assertEqual(result['right'][0]['motion'], left[:2] + [-v for v in left[2:]])
        self.assertEqual(result['right'][1:], bank['right'])
        self.assertEqual(len(bank['right']), 1)

    @unittest.skipUnless(os.getenv('ALLPOSE_ROOT'), 'set ALLPOSE_ROOT for the full kitchen check')
    def test_replay_unchanged_left_trial_and_mixed_sampler(self):
        root = Path(os.environ['ALLPOSE_ROOT'])
        recovery.setup(root)
        state, _, _ = floor.spawn(recovery.body, 'mixed', 12993091)
        self.assertLess(state['derived']['z'], .35)
        job = {'rolls': json.loads((root/'frozen-rolls.json').read_text()), 'mode': 'smooth',
               'seed': 13000000, 'seconds': 18, 'pose': 'left', 'audit': True, 'hold': 5}
        row = allpose.run(job)
        campaign.verify(row)
        archived = json.loads((root/'trials/gate-left/13000000-smooth.json').read_text())
        self.assertEqual(row['trace'], archived['trace'])
        self.assertEqual(row['success'], archived['success'])


if __name__ == '__main__':
    unittest.main()
