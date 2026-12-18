#!/usr/bin/env python3
"""Verify exact in-process vs bwrap equivalence, cold-restart invariance, and authority isolation."""

import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB))

from harness import run_episode, verify_bwrap_cold_restart  # noqa: E402
from suites import build_scenarios  # noqa: E402


def main():
    scenarios = build_scenarios(n_seeds=1)
    by_suite = {s['suite']: s for s in scenarios}
    checks = [
        ('epistemic', '1_drift_1of3'),
        ('epistemic', '2_multi_bad_last'),
        ('epistemic', '4_control_shift'),
        ('epistemic', '5_renamed_lag3'),
        ('epistemic', '5_renamed_tagged'),
        ('epistemic', '6_gen3_compound'),
        ('source',    '1_drift_1of3'),
        ('blind',     '1_mid_flip'),
        ('prose',     '1_drift_1of3'),
    ]
    report = []
    for ctrl_name, suite_name in checks:
        code_path = (LAB / 'epistemic.py') if ctrl_name == 'epistemic' else (LAB / 'frozen' / f'{ctrl_name}.py')
        code = code_path.read_text()
        sc = by_suite[suite_name]

        fast_m, fast_trace, _ = run_episode(
            code, sc['devices'], sc['physics_fn'],
            ticks=sc['ticks'], lag=sc['lag'], accounts=sc['accounts'], sigs=sc.get('sigs'),
        )
        bwrap_r = verify_bwrap_cold_restart(
            code, sc['devices'], sc['physics_fn'],
            ticks=sc['ticks'], lag=sc['lag'], accounts=sc['accounts'], sigs=sc.get('sigs'), reboot_at=9,
        )
        fast_matches_bwrap = (fast_m['net'] == bwrap_r['net'] and fast_trace == bwrap_r['trace'])
        row = {
            'controller': ctrl_name,
            'suite': suite_name,
            'net': bwrap_r['net'],
            'in_flight_at_reboot': bwrap_r['in_flight_at_reboot'],
            'invalid': bwrap_r['invalid'],
            'cold_identical': bwrap_r['cold_identical'],
            'authority_intact': bwrap_r['authority_intact'],
            'fast_matches_bwrap': fast_matches_bwrap,
        }
        report.append(row)
        print(json.dumps(row), flush=True)
        assert row['cold_identical'], f'cold restart mismatch on {row}'
        assert row['authority_intact'], f'authority breach on {row}'
        assert row['fast_matches_bwrap'], f'fast vs bwrap mismatch on {row}'

    (LAB / 'bwrap_verify.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'\nALL {len(report)} bwrap cold-restart + equivalence + authority checks PASSED.')


if __name__ == '__main__':
    main()
