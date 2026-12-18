import unittest

from assay import build_source_account, measure_embody_trust, run_causal_fork_assay
from predictors import (
    COLLAPSED_BET_PREDICTOR,
    SYMBOLIC_JEPA_LEARNED_LENS,
    SYMBOLIC_JEPA_NO_ACCOUNT,
    assert_zero_source_constants,
)
from worlds import AlienWorld, verify_twin_surface_equivalence


class TestCausalForkAssay(unittest.TestCase):
    def test_training_twins_have_identical_surface_marginals(self):
        stats = verify_twin_surface_equivalence(n_steps=8000)
        for k in (-1, 0, 1):
            self.assertAlmostEqual(stats['twin_parity']['active_dy'][k], stats['twin_charge']['active_dy'][k], delta=0.03)
        for k in (0, 1, 2):
            self.assertAlmostEqual(stats['twin_parity']['g_dist'][k], stats['twin_charge']['g_dist'][k], delta=0.03)

    def test_zero_source_constants_in_learned_lens(self):
        assert_zero_source_constants(SYMBOLIC_JEPA_NO_ACCOUNT)
        assert_zero_source_constants(SYMBOLIC_JEPA_LEARNED_LENS)

    def test_collapsed_bet_has_high_trust_but_fails_causal_fork(self):
        w = AlienWorld('twin_parity', seed=42)
        trust = measure_embody_trust(COLLAPSED_BET_PREDICTOR, w, seed=7)
        res = run_causal_fork_assay(COLLAPSED_BET_PREDICTOR, w, traj_seed=7)
        self.assertGreater(trust['embody_trust'], 0.9)
        self.assertGreater(res['intact']['brier'], res['history_blind']['brier'])
        self.assertLess(abs(res['cle_shuffled_brier']), 0.05)

    def test_symbolic_jepa_beats_baselines_and_proves_causal_latent(self):
        for fam in ('twin_parity', 'twin_charge', 'alien_lag_shift'):
            w = AlienWorld(fam, seed=77)
            res = run_causal_fork_assay(SYMBOLIC_JEPA_NO_ACCOUNT, w, traj_seed=11)
            self.assertLess(res['intact']['brier'], 0.05)
            self.assertLess(res['intact']['brier'], res['history_blind']['brier'] - 0.2)
            self.assertGreater(res['cle_shuffled_brier'], 0.4)
            self.assertGreater(res['cle_stripped_brier'], 0.4)
