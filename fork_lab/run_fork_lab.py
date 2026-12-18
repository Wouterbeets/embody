#!/usr/bin/env python3
"""Run the Causal Fork World-Model Assay:
  Part A: Trust-vs-Collapse & Causal Latent Ablation across 3 alien families
  Part B: 3-Way Transfer Battery x Matched Descendant Conditions (early & late forks)
"""

import json
import random
import statistics
import sys
import time
from pathlib import Path

FORK_LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(FORK_LAB))

from assay import build_source_account, measure_embody_trust, run_causal_fork_assay  # noqa: E402
from predictors import (  # noqa: E402
    COLLAPSED_BET_PREDICTOR,
    FACTS_ONLY_PREDICTOR,
    FROZEN_CONSTANTS_LENS,
    SYMBOLIC_JEPA_LEARNED_LENS,
    SYMBOLIC_JEPA_NO_ACCOUNT,
    assert_zero_source_constants,
)
from worlds import AlienWorld, make_vocab, verify_twin_surface_equivalence  # noqa: E402


def mean_metric(rows, *keys):
    vals = []
    for r in rows:
        cur = r
        for k in keys:
            cur = cur[k]
        vals.append(cur)
    return round(statistics.mean(vals), 4)


def run_part_a(n_seeds=10):
    """Trust vs Collapse + Causal Latent Ablation across all 3 alien families."""
    families = ('twin_parity', 'twin_charge', 'alien_lag_shift')
    out = {}
    for fam in families:
        out[fam] = {}
        for pname, code in (('collapsed_bet', COLLAPSED_BET_PREDICTOR), ('symbolic_jepa', SYMBOLIC_JEPA_NO_ACCOUNT)):
            fork_rows, trust_rows = [], []
            for s in range(n_seeds):
                w = AlienWorld(fam, seed=1000 + 100 * families.index(fam) + s)
                fork_rows.append(run_causal_fork_assay(code, w, traj_seed=5000 + s))
                trust_rows.append(measure_embody_trust(code, w, seed=6000 + s))
            out[fam][pname] = {
                'embody_trust': mean_metric(trust_rows, 'embody_trust'),
                'intact_brier': mean_metric(fork_rows, 'intact', 'brier'),
                'intact_nll': mean_metric(fork_rows, 'intact', 'nll'),
                'intact_acc': mean_metric(fork_rows, 'intact', 'acc'),
                'noop_brier': mean_metric(fork_rows, 'noop_brier'),
                'active_brier': mean_metric(fork_rows, 'active_brier'),
                'stripped_brier': mean_metric(fork_rows, 'stripped', 'brier'),
                'shuffled_brier': mean_metric(fork_rows, 'shuffled', 'brier'),
                'cle_stripped': mean_metric(fork_rows, 'cle_stripped_brier'),
                'cle_shuffled': mean_metric(fork_rows, 'cle_shuffled_brier'),
                'persistence_brier': mean_metric(fork_rows, 'persistence', 'brier'),
                'action_blind_brier': mean_metric(fork_rows, 'action_blind', 'brier'),
                'history_blind_brier': mean_metric(fork_rows, 'history_blind', 'brier'),
                'gain_vs_history_blind': mean_metric(fork_rows, 'gain_vs_history_blind'),
            }
    return out


def run_part_b(n_seeds=10):
    """3-way transfer battery x matched descendant conditions (early t=4..14 and late t=18..40)."""
    descendants = {
        'no_account':       (SYMBOLIC_JEPA_NO_ACCOUNT, False),
        'facts_only':       (FACTS_ONLY_PREDICTOR, True),
        'learned_lens':     (SYMBOLIC_JEPA_LEARNED_LENS, True),
        'frozen_constants': (FROZEN_CONSTANTS_LENS, True),
    }
    transfers = ('i_relabeled_same_rule', 'ii_familiar_changed_rule', 'iii_new_dynamics')
    out = {tr: {'early': {}, 'late': {}} for tr in transfers}

    for tr in transfers:
        for dname, (code, use_acc) in descendants.items():
            early_rows, late_rows = [], []
            for s in range(n_seeds):
                rng = random.Random(8000 + 100 * transfers.index(tr) + s)
                v_src = make_vocab(rng)
                v_new = make_vocab(rng, exclude_channels=v_src['channels'], exclude_actions=v_src['actions'])
                src_world = AlienWorld('twin_parity', seed=9000 + s, vocab=v_src)
                src_acc = build_source_account(src_world, n_steps=40, seed=9100 + s, intent='source twin_parity')

                if tr == 'i_relabeled_same_rule':
                    dst_world = AlienWorld('twin_parity', seed=9200 + s, vocab=v_new)
                elif tr == 'ii_familiar_changed_rule':
                    # EXACT SAME vocab (channels + actions), DIFFERENT Training Twin (twin_charge)!
                    dst_world = AlienWorld('twin_charge', seed=9300 + s, vocab=v_src)
                else:
                    dst_world = AlienWorld('alien_lag_shift', seed=9400 + s, vocab=v_new)

                accs = (src_acc,) if use_acc else ()
                early_rows.append(run_causal_fork_assay(
                    code, dst_world, traj_seed=9500 + s, accounts=accs,
                    n_steps=16, fork_ticks=range(4, 16, 2),
                ))
                late_rows.append(run_causal_fork_assay(
                    code, dst_world, traj_seed=9500 + s, accounts=accs,
                    n_steps=42, fork_ticks=range(18, 42, 2),
                ))

            for phase, rows in (('early', early_rows), ('late', late_rows)):
                out[tr][phase][dname] = {
                    'intact_brier': mean_metric(rows, 'intact', 'brier'),
                    'intact_nll': mean_metric(rows, 'intact', 'nll'),
                    'intact_acc': mean_metric(rows, 'intact', 'acc'),
                    'cle_shuffled': mean_metric(rows, 'cle_shuffled_brier'),
                    'history_blind_brier': mean_metric(rows, 'history_blind', 'brier'),
                    'gain_vs_history_blind': mean_metric(rows, 'gain_vs_history_blind'),
                }
    return out


def main():
    n_seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    t0 = time.monotonic()
    assert_zero_source_constants(SYMBOLIC_JEPA_NO_ACCOUNT)
    assert_zero_source_constants(SYMBOLIC_JEPA_LEARNED_LENS)

    twin_check = verify_twin_surface_equivalence()
    part_a = run_part_a(n_seeds=n_seeds)
    part_b = run_part_b(n_seeds=n_seeds)

    report = {
        'meta': {
            'n_seeds': n_seeds,
            'zero_source_constants_verified': True,
            'elapsed_s': round(time.monotonic() - t0, 2),
        },
        'twin_surface_equivalence': twin_check,
        'part_a_trust_vs_causal_latent': part_a,
        'part_b_three_way_transfer': part_b,
    }
    (FORK_LAB / 'fork_results.json').write_text(json.dumps(report, indent=2) + '\n')

    print('=== PART A: TRUST vs CAUSAL FORK ASSAY & LATENT ABLATION (lower Brier = better) ===')
    for fam, d in part_a.items():
        print(f'\n[{fam}]')
        for pname, r in d.items():
            print(f"  {pname:14s}  embody_trust={r['embody_trust']:.3f} | "
                  f"intact={r['intact_brier']:.4f} (acc={r['intact_acc']:.3f}) | "
                  f"strip={r['stripped_brier']:.4f} (CLE={r['cle_stripped']:+.4f}) | "
                  f"shuf={r['shuffled_brier']:.4f} (CLE={r['cle_shuffled']:+.4f}) | "
                  f"pers={r['persistence_brier']:.4f} act_bl={r['action_blind_brier']:.4f} hist_bl={r['history_blind_brier']:.4f}")

    print('\n=== PART B: 3-WAY TRANSFER x MATCHED DESCENDANTS (Brier; lower = better) ===')
    for tr, phases in part_b.items():
        print(f'\n[{tr}]')
        for phase in ('early', 'late'):
            line = f"  {phase:5s} | " + ' | '.join(
                f"{dn}: {r['intact_brier']:.4f} (acc={r['intact_acc']:.2f}, CLE={r['cle_shuffled']:+.3f})"
                for dn, r in phases[phase].items()
            )
            print(line)
    print(f"\nElapsed: {report['meta']['elapsed_s']}s")


if __name__ == '__main__':
    main()
