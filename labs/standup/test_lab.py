import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import Mock

import numpy as np
from audit import receipt
from policy import Policy
from report import compare, summarize
from swing import Canary
from trials import strict


class Distillery(unittest.TestCase):
    def test_independent_contact_gate(self):
        self.assertTrue(strict(.65, .85, [20, 130, 4.9]))
        for support in ([19, 200, 0], [200, 0, 0], [75, 74, 0], [170, 170, 5]):
            self.assertFalse(strict(.7, .95, support))
        self.assertFalse(strict(.64, 1, [170, 170, 0]))
        self.assertFalse(strict(.7, .84, [170, 170, 0]))

    def test_direction_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'selector.npz'
            np.savez(path, mean=[0.], scale=[1.], jepa_actions=[320, 260],
                     jepa_w1=[[0.], [1.]], jepa_b1=[0.], jepa_w2=[[1.]], jepa_b2=[0.],
                     jepa_w3=[[-1.]], jepa_b3=[0.], knots=[0.], clone_w=[[1.]], clone_b=[0.])
            net = Policy(path)
            self.assertEqual(net.choose('jepa', [1.]), 260)
            self.assertEqual(net.choose('jepa', [np.nan]), 320)
            self.assertEqual(net.choose('jepa', []), 320)
            self.assertEqual(net.clone(2.).item(), 1.)

    def test_canary_falls_back_and_stops_after_two_timeouts(self):
        state = {
            'tick': 1, 'valid': True, 'motors': {'q': [0.] * 43},
            'body': {'valid': True, 'pelvis_vel': [0.] * 3, 'pelvis_angvel': [0.] * 3, 'foot_fn': [0.] * 2},
            'derived': {'min_m': 1., 'axes': [[0., 0.]] * 3, 'z': .15, 'xfz': 0., 'ylz': 0.,
                        'upright': 1., 'rel_fwd': 0., 'rel_left': 0., 'sum_fn': 0.},
        }
        with redirect_stderr(io.StringIO()):
            c = Canary('/missing-file', 'invalid')
            self.assertEqual(c.select(state, 'kip_up', .32), .32)
            c.model = Mock(mean=[0.] * 29, scale=[1.] * 29)
            c.model.choose.return_value = 260
            self.assertEqual(c.select(state, 'kip_up_pivot', .33), .33)
            self.assertEqual(c.select(state, 'kip_up', .32), .26)
            self.assertEqual(c.select(state, 'kip_up', .31), .31)
            c.watch({**state, 'tick': 2501})
            self.assertFalse(c.armed)
            for tick in range(2502, 3002):
                c.watch({'tick': tick, 'valid': True, 'derived': {'z': .7, 'upright': 1., 'sum_fn': 300}})
            self.assertTrue(c.armed)
            state['tick'] = 4000
            self.assertEqual(c.select(state, 'kip_up', .32), .26)
            c.watch({**state, 'tick': 6500})
            self.assertIsNone(c.model)

    def test_receipt_checks_applied_motion_not_proposal(self):
        rows = []
        for dt in range(10, 130, 10):
            u = dt / 130
            knee = .34 + 2.38 * u * u * (3 - 2 * u)
            applied = {'active': True, 'cmd_seq': dt, 'q': [0, 0, 0, round(knee, 4)]}
            rows.append({'body': {'valid': True}, 'tick': 200 + dt, 'applied': applied})
        self.assertEqual(receipt(rows, 200, 320, 260), 'matched')
        self.assertEqual(receipt(rows, 200, 260, 320), 'inconclusive')
        self.assertEqual(receipt(rows, 200, 320, 320), 'unchanged')
        self.assertEqual(receipt(rows[:2], 200, 320, 260), 'inconclusive')
        rows[3]['body']['valid'] = False
        self.assertEqual(receipt(rows, 200, 320, 260), 'inconclusive')

    def test_paired_comparison_counts_starts_not_ticks(self):
        rows = [{'a': {'success': a}, 'b': {'success': b}} for a, b in
                [(True, False), (True, False), (True, True), (False, False)]]
        self.assertEqual(compare(rows, 'a', 'b'), {'wins': 2, 'losses': 0, 'ties': 2, 'p': .5})
        self.assertEqual(compare(rows, 'b', 'b')['p'], 1.)

    def test_reject_incomplete_duplicates_and_invalid_wins(self):
        meta = {'policy': 'frozen', 'split': 'test', 'n': 2, 'hold': 5}
        row = {'seed': 2, 'results': {'teacher': {'strict_s': 5, 'success': True, 'invalid': True}}}
        for samples in ([row], [row, row], [row, {**row, 'seed': 3}]):
            with self.assertRaises(ValueError):
                summarize(meta, samples)


if __name__ == '__main__':
    unittest.main()
