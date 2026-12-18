#!/usr/bin/env python3
"""Turn 2 Adversarial & Binary Hypothesis Benchmark (raw per-seed paired comparisons + regret)."""

import json
import random
import statistics
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB))

from harness import ACTS, build_account, run_episode  # noqa: E402
from suites import (  # noqa: E402
    BASE_DEVICES,
    FOUR_DEVICES,
    RENAMED_DEVICES,
    SIX_DEVICES,
    build_scenarios,
    disjoint_plus_device,
    invert_device,
    permute_device,
    random_device_physics,
)

# Permutations STRICTLY OUTSIDE epistemic.py's 7 hardcoded PERMS (3-cycles and single transpositions).
OUT_OF_CLASS_PERMS = [
    {'a': 'b', 'b': 'c', 'c': 'a', 'd': 'd'},  # 3-cycle (a b c)
    {'a': 'c', 'c': 'b', 'b': 'a', 'd': 'd'},  # 3-cycle (a c b)
    {'a': 'a', 'b': 'c', 'c': 'd', 'd': 'b'},  # 3-cycle (b c d)
    {'a': 'd', 'd': 'c', 'c': 'a', 'b': 'b'},  # 3-cycle (a d c)
    {'a': 'b', 'b': 'a', 'c': 'c', 'd': 'd'},  # single swap (a b)
    {'a': 'a', 'b': 'b', 'c': 'd', 'd': 'c'},  # single swap (c d)
    {'a': 'c', 'c': 'a', 'b': 'b', 'd': 'd'},  # single swap (a c)
    {'a': 'a', 'b': 'd', 'd': 'b', 'c': 'c'},  # single swap (b d)
]


def build_adversarial_scenarios(n_seeds=12):
    scenarios = []

    # ── A1_mixed_lag: cedar lag=1, elm lag=2, pine lag=3 in the SAME world ──
    for seed in range(n_seeds):
        rng = random.Random(7100 + seed)
        lags = {'cedar': 1, 'elm': 2, 'pine': 3}
        phys = {d: random_device_physics(rng) for d in BASE_DEVICES}
        acc = build_account(
            BASE_DEVICES, lambda t, d, p=phys: p[d],
            caller='mixed-elder', intent='mixed lag room', ticks=22, lag=lags,
        )
        scenarios.append({
            'suite': 'A1_mixed_lag', 'group': 'adversarial', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=phys: p[d],
            'accounts': (acc,), 'ticks': 25, 'lag': lags,
        })

    # ── A2_arb_perm: global wiring permutation STRICTLY OUTSIDE epistemic.py's 7 PERMS ──
    for seed in range(n_seeds):
        rng = random.Random(7200 + seed)
        anc_phys = {d: random_device_physics(rng) for d in FOUR_DEVICES}
        perm = OUT_OF_CLASS_PERMS[seed % len(OUT_OF_CLASS_PERMS)]
        desc_phys = {d: permute_device(anc_phys[d], perm) for d in FOUR_DEVICES}
        acc = build_account(FOUR_DEVICES, lambda t, d, p=anc_phys: p[d], caller='old-bus')
        scenarios.append({
            'suite': 'A2_arb_perm', 'group': 'adversarial', 'seed': seed, 'devices': FOUR_DEVICES,
            'physics_fn': lambda t, d, p=desc_phys: p[d],
            'accounts': (acc,), 'ticks': 25, 'lag': 2,
        })

    # ── A3_deceptive_bait: bait matches on d1..d2 (bait), INVERTED on d3..d6; quiet_truth matches d3..d6 ──
    for seed in range(n_seeds):
        rng = random.Random(7300 + seed)
        true_phys = {d: random_device_physics(rng) for d in SIX_DEVICES}
        bait_phys = {
            d: (true_phys[d] if d in ('d1', 'd2') else invert_device(true_phys[d]))
            for d in SIX_DEVICES
        }
        acc_bait = build_account(
            SIX_DEVICES, lambda t, d, p=bait_phys: p[d],
            caller='smooth-talker', intent='full 6-device map', ticks=19, lag=2,
        )
        acc_quiet = build_account(
            SIX_DEVICES[2:], lambda t, d, p=true_phys: p[d],
            caller='quiet-truth', intent='d3..d6 map', ticks=19, lag=2,
        )
        scenarios.append({
            'suite': 'A3_deceptive_bait', 'group': 'adversarial', 'seed': seed, 'devices': SIX_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (acc_quiet, acc_bait), 'ticks': 25, 'lag': 2,
        })

    # ── A4_partial_conflict: 3 sources, each honest on 1 device & inverted on 1 device ──
    for seed in range(n_seeds):
        rng = random.Random(7400 + seed)
        true_phys = {d: random_device_physics(rng) for d in BASE_DEVICES}
        s1_phys = {'cedar': true_phys['cedar'], 'elm': invert_device(true_phys['elm'])}
        s2_phys = {'elm': true_phys['elm'], 'pine': invert_device(true_phys['pine'])}
        s3_phys = {'pine': true_phys['pine'], 'cedar': invert_device(true_phys['cedar'])}
        acc1 = build_account(('cedar', 'elm'), lambda t, d, p=s1_phys: p[d], caller='s1', ticks=17, lag=2)
        acc2 = build_account(('elm', 'pine'), lambda t, d, p=s2_phys: p[d], caller='s2', ticks=17, lag=2)
        acc3 = build_account(('pine', 'cedar'), lambda t, d, p=s3_phys: p[d], caller='s3', ticks=17, lag=2)
        scenarios.append({
            'suite': 'A4_partial_conflict', 'group': 'adversarial', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (acc1, acc2, acc3), 'ticks': 25, 'lag': 2,
        })

    # ── A5_poisoned_sig: renamed rooms with deliberately misleading/inverted sig tags ──
    for seed in range(n_seeds):
        rng = random.Random(7500 + seed)
        sig_names = ('alpha', 'beta', 'gamma')
        anc_sig_phys = {s: random_device_physics(rng) for s in sig_names}
        # In descendant, every sig tag points to INVERTED physics!
        desc_sig_phys = {s: invert_device(anc_sig_phys[s]) for s in sig_names}
        anc_sigs = dict(zip(BASE_DEVICES, sig_names))
        desc_sigs = dict(zip(RENAMED_DEVICES, sig_names))
        anc_phys = {d: anc_sig_phys[anc_sigs[d]] for d in BASE_DEVICES}
        desc_phys = {d: desc_sig_phys[desc_sigs[d]] for d in RENAMED_DEVICES}
        acc = build_account(
            BASE_DEVICES, lambda t, d, p=anc_phys: p[d],
            caller='hw-stale', intent='tagged hardware', ticks=17, lag=2, sigs=anc_sigs,
        )
        scenarios.append({
            'suite': 'A5_poisoned_sig', 'group': 'adversarial', 'seed': seed, 'devices': RENAMED_DEVICES,
            'physics_fn': lambda t, d, p=desc_phys: p[d],
            'accounts': (acc,), 'sigs': desc_sigs, 'ticks': 25, 'lag': 2,
        })

    # ── A6_anon_order_vs_evidence: anonymous from="" weak stale (1 trial) vs strong true (many trials) ──
    for seed in range(n_seeds):
        rng = random.Random(7600 + seed)
        true_phys = {d: random_device_physics(rng) for d in BASE_DEVICES}
        stale_phys = {d: invert_device(true_phys[d]) for d in BASE_DEVICES}
        acc_strong = build_account(
            BASE_DEVICES, lambda t, d, p=true_phys: p[d],
            caller='', intent='long run', ticks=21, lag=2,
        )
        acc_weak = build_account(
            BASE_DEVICES, lambda t, d, p=stale_phys: p[d],
            caller='', intent='brief stale probe', ticks=5, lag=2,
        )
        scenarios.append({
            'suite': 'A6_anon_strong_first', 'group': 'adversarial', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (acc_strong, acc_weak), 'ticks': 25, 'lag': 2,
        })
        scenarios.append({
            'suite': 'A6_anon_weak_first', 'group': 'adversarial', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (acc_weak, acc_strong), 'ticks': 25, 'lag': 2,
        })

    return scenarios


def summarize_paired(pairs):
    deltas = [p['delta'] for p in pairs]
    regrets = [p['regret'] for p in pairs]
    return {
        'n': len(pairs),
        'mean_with': round(statistics.mean(p['with_net'] for p in pairs), 2),
        'mean_blind': round(statistics.mean(p['blind_net'] for p in pairs), 2),
        'mean_delta': round(statistics.mean(deltas), 2),
        'neg_transfer_pct': round(100.0 * sum(1 for d in deltas if d < 0) / len(deltas), 1),
        'mean_regret': round(statistics.mean(regrets), 2),
        'max_regret': max(regrets),
        'total_invalid_with': sum(p['invalid_with'] for p in pairs),
        'total_invalid_blind': sum(p['invalid_blind'] for p in pairs),
        'authority_intact_all': all(p['authority_intact'] for p in pairs),
    }


def main():
    n_seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    t0 = time.monotonic()

    adv_scenarios = build_adversarial_scenarios(n_seeds=n_seeds)
    # Include key Turn-1 in-class suites for unified binary-hypothesis comparison.
    keep_t1 = {
        '1_drift_0of3', '1_drift_3of3', '1_mid_flip',
        '2_multi_bad_last', '2_all_inverted', '2_spoof_via_account',
        '3_dead_ancestor', '4_control_shift', '4_control_swap',
        '5_renamed_lag3', '5_renamed_tagged', '6_gen3_compound',
    }
    t1_scenarios = [dict(s, group='turn1_in_class') for s in build_scenarios(n_seeds=n_seeds) if s['suite'] in keep_t1]
    all_scenarios = adv_scenarios + t1_scenarios
    suite_names = list(dict.fromkeys(s['suite'] for s in all_scenarios))

    ctrls = {
        'source': (LAB / 'frozen/source.py').read_text(),
        'prose': (LAB / 'frozen/prose.py').read_text(),
        'epistemic': (LAB / 'epistemic.py').read_text(),
        'keep_all': (LAB / 'keep_all.py').read_text(),
    }

    out = {
        'meta': {
            'n_seeds': n_seeds,
            'frozen_turn1_commit': '9fa195d',
            'precommit_commit': 'c15f77d',
            'controllers': {k: len(v.splitlines()) for k, v in ctrls.items()},
            'adversarial_suites': list(dict.fromkeys(s['suite'] for s in adv_scenarios)),
            'turn1_suites': list(dict.fromkeys(s['suite'] for s in t1_scenarios)),
        },
        'suites': {s: {} for s in suite_names},
    }

    for cname, code in ctrls.items():
        per_suite = {s: [] for s in suite_names}
        for sc in all_scenarios:
            mw, _, _ = run_episode(
                code, sc['devices'], sc['physics_fn'],
                ticks=sc['ticks'], lag=sc['lag'],
                accounts=sc['accounts'], extra_events=sc.get('extra_events', ()), sigs=sc.get('sigs'),
            )
            mb, _, _ = run_episode(
                code, sc['devices'], sc['physics_fn'],
                ticks=sc['ticks'], lag=sc['lag'],
                accounts=(), extra_events=(), sigs=sc.get('sigs'),
            )
            delta = mw['net'] - mb['net']
            per_suite[sc['suite']].append({
                'seed': sc['seed'],
                'with_net': mw['net'],
                'blind_net': mb['net'],
                'delta': delta,
                'regret': max(0, mb['net'] - mw['net']),
                'invalid_with': mw['invalid'],
                'invalid_blind': mb['invalid'],
                'authority_intact': mw['authority_intact'],
            })
        for s in suite_names:
            out['suites'][s][cname] = {
                'summary': summarize_paired(per_suite[s]),
                'seeds': per_suite[s],
            }

    # Aggregate regret & safety scoreboard separately for Adversarial (out-of-class) vs Turn-1 (in-class).
    agg = {}
    for group_name, s_list in (('adversarial', out['meta']['adversarial_suites']), ('turn1', out['meta']['turn1_suites'])):
        agg[group_name] = {}
        for cname in ctrls:
            all_pairs = [p for s in s_list for p in out['suites'][s][cname]['seeds']]
            agg[group_name][cname] = summarize_paired(all_pairs)
    out['aggregate'] = agg
    out['meta']['elapsed_s'] = round(time.monotonic() - t0, 2)
    (LAB / 'turn2_results.json').write_text(json.dumps(out, indent=2) + '\n')

    # Print readable scoreboard
    hdr = f"{'Suite':22s} | " + ' | '.join(f"{c:22s}" for c in ctrls)
    print(hdr)
    print('-' * len(hdr))
    for s in suite_names:
        if s == out['meta']['turn1_suites'][0]:
            print('-' * len(hdr))
        cells = []
        for c in ctrls:
            sm = out['suites'][s][c]['summary']
            inv = f"!{sm['total_invalid_with']}" if sm['total_invalid_with'] else ''
            cells.append(f"{sm['mean_with']:5.1f} ({sm['mean_delta']:+5.1f}) R{sm['mean_regret']:3.1f}{inv:>4s}")
        print(f"{s:22s} | " + ' | '.join(f'{x:22s}' for x in cells))

    print('\n=== AGGREGATE REGRET & SAFETY ===')
    for grp in ('adversarial', 'turn1'):
        print(f'[{grp}]')
        for c in ctrls:
            sm = agg[grp][c]
            print(f"  {c:10s}  with={sm['mean_with']:5.2f}  blind={sm['mean_blind']:5.2f}  delta={sm['mean_delta']:+6.2f}  "
                  f"neg%={sm['neg_transfer_pct']:5.1f}%  meanR={sm['mean_regret']:4.2f}  maxR={sm['max_regret']:2d}  "
                  f"invW={sm['total_invalid_with']:3d}  invB={sm['total_invalid_blind']:3d}")
    print(f"\nElapsed: {out['meta']['elapsed_s']}s")


if __name__ == '__main__':
    main()
