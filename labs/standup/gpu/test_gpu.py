"""Cheap checks for the GPU lab; no CUDA work unless -- an existing run is supplied."""
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from batch import compare
from cases import target
from screen import calibrate, descriptor, motions, thermal_check


class GPUChecks(unittest.TestCase):
    def test_swing_boundary_and_scalar_timing(self):
        q = np.arange(3, dtype=float)[:, None]
        self.assertAlmostEqual(target(q, 120, 435, 60)[0], .5)
        self.assertAlmostEqual(target(q, 120, 435, 120)[0], 1.)
        self.assertGreater(target(q, 120, 435, 121)[0], 1.)
        self.assertAlmostEqual(target(q, 120, 435, 555)[0], 2.)

    def test_mutations_preserve_prior_and_symmetry(self):
        d = motions(np.stack([np.zeros(9), np.ones(9), -np.ones(9)]))
        np.testing.assert_array_equal(d[0], 0.)
        np.testing.assert_array_equal(d[1], -d[2])
        self.assertEqual(d[1, 0], 20)
        np.testing.assert_array_equal(d[:, 1], d[:, 7])
        np.testing.assert_array_equal(d[:, 2], -d[:, 8])
        np.testing.assert_array_equal(d[:, 30:], 0.)

    def test_invalid_lanes_not_used_as_transfer_evidence(self):
        q = np.zeros((3, 6, 50))
        ref = q.copy()
        q[0, :, 0] = .005
        q[1:] = np.nan
        self.assertIsNone(compare(q, ref, np.zeros(3, bool)))
        self.assertEqual(compare(q, ref, np.array([True, False, False]))['pelvis_mm'], [5.]*6)
        self.assertTrue(np.isfinite(descriptor(ref)).all())

    def test_thermal_guard(self):
        with patch('screen.subprocess.check_output', return_value='61.20, 19900'):
            thermal_check()
        for reply in ('82.00, 20000', '70, 1024', 'nan, 19000'):
            with patch('screen.subprocess.check_output', return_value=reply), self.assertRaises(RuntimeError):
                thermal_check()

    @unittest.skipUnless(os.getenv('GPU_ROOT'), 'set GPU_ROOT for the paired experiment')
    def test_cached_real_rollouts_and_readout(self):
        root = Path(os.environ['GPU_ROOT'])
        with np.load(root / 'cases.npz') as f:
            data = dict(f)
        self.assertEqual(len(data['pos']), 32)
        reports = [json.loads(line[7:]) for name in ('sweep.log', 'scale.log')
                   for line in (root / name).read_text().splitlines() if line.startswith('RESULT ')]
        for world in ('capsule', 'hull'):
            stats = [s for s in reports if s['world'] == world]
            self.assertEqual([s['n'] for s in stats], [1, 16, 64, 256, 512, 1024, 2048, 4096, 8192])
            self.assertFalse(any(s['invalid'] or s['overflow'] for s in stats))
            scorer = calibrate(root, world, data)
            with np.load(root / f'{world}-4096-100.npz') as f:
                q = f['trace']
                self.assertEqual(q.shape, (4096, 6, 50))
                self.assertTrue(np.isfinite(q).all())
                self.assertTrue(np.isfinite(scorer(descriptor(q))).all())


if __name__ == '__main__':
    unittest.main()
