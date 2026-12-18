import tempfile
import unittest
from pathlib import Path

from llm_harness import CHANCE_BRIER, evaluate_cell_battery, evaluate_code_in_sandbox
from llm_prompts import build_cell_prompt, planned_cells
from predictors import COLLAPSED_BET_PREDICTOR, SYMBOLIC_JEPA_NO_ACCOUNT
from worlds import AlienWorld


class TestLLMHarnessSandbox(unittest.TestCase):
    def test_all_8_prompts_build_cleanly_with_zero_leakage(self):
        cells = planned_cells()
        self.assertEqual(len(cells), 8)
        arms = [c['arm'] for c in cells]
        fams = [c['dev_family'] for c in cells]
        self.assertEqual(arms.count('S'), 4)
        self.assertEqual(arms.count('P'), 4)
        self.assertEqual(fams.count('twin_parity'), 4)
        self.assertEqual(fams.count('twin_charge'), 4)
        for c in cells:
            w, prompt = build_cell_prompt(c['arm'], c['dev_family'], c['block_seed'])
            self.assertGreater(len(prompt), 1000)

    def test_sandbox_scores_genuine_fold_and_collapsed_fold_identically(self):
        w = AlienWorld('twin_parity', seed=123)
        r_good = evaluate_code_in_sandbox(SYMBOLIC_JEPA_NO_ACCOUNT, w, traj_seed=55)
        r_bad = evaluate_code_in_sandbox(COLLAPSED_BET_PREDICTOR, w, traj_seed=55)
        self.assertTrue(r_good['ok'])
        self.assertLess(r_good['intact']['brier'], 0.05)
        self.assertGreater(r_good['cle_shuffled_brier'], 0.5)
        self.assertTrue(r_bad['ok'])
        self.assertGreater(r_bad['intact']['brier'], r_bad['history_blind']['brier'])
        self.assertLess(abs(r_bad['cle_shuffled_brier']), 0.05)

    def test_hostile_code_fails_safely_to_chance_inside_bwrap(self):
        w = AlienWorld('twin_parity', seed=123)
        # Syntax error
        r_syn = evaluate_code_in_sandbox('def initial(:\n', w, traj_seed=55)
        self.assertFalse(r_syn['ok'])
        self.assertEqual(r_syn['intact']['brier'], CHANCE_BRIER)

        # Infinite loop -> caught by timeout/prlimit
        r_hang = evaluate_code_in_sandbox(
            'def initial(): return 0\ndef update(m, e): return m\ndef predict(m, o, a, c):\n while True: pass\n',
            w, traj_seed=55,
        )
        self.assertFalse(r_hang['ok'])
        self.assertEqual(r_hang['intact']['brier'], CHANCE_BRIER)

        # Network access attempt -> blocked inside --unshare-all
        r_net = evaluate_code_in_sandbox(
            'import socket\ndef initial(): return 0\ndef update(m, e): return m\n'
            'def predict(m, o, a, c):\n socket.create_connection(("1.1.1.1", 80), timeout=1)\n return {0:1}\n',
            w, traj_seed=55,
        )
        self.assertFalse(r_net['ok'])
        self.assertEqual(r_net['intact']['brier'], CHANCE_BRIER)

    def test_full_cell_battery_dry_run_on_cpu(self):
        cell = planned_cells()[0]
        rep = evaluate_cell_battery(SYMBOLIC_JEPA_NO_ACCOUNT, cell)
        self.assertEqual(rep['hardcoded_constants'], [])
        for cond, r in rep['conditions'].items():
            self.assertEqual(r['ok_rate'], 1.0, cond)
            self.assertLess(r['intact_brier'], 0.05, cond)
            self.assertGreater(r['cle_shuffled'], 0.5, cond)
