#!/usr/bin/env python3
"""Run the crossed cultural-inheritance benchmark matrix and emit lab/results.json."""

import json
import statistics
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB))

from suites import build_scenarios, eval_controller_on_scenarios  # noqa: E402


def summarize(rows):
    return {
        'n': len(rows),
        'mean_net': round(statistics.mean(r['net'] for r in rows), 2),
        'min_net': min(r['net'] for r in rows),
        'max_net': max(r['net'] for r in rows),
        'total_invalid': sum(r['invalid'] for r in rows),
        'mean_wrong': round(statistics.mean(r['wrong'] for r in rows), 2),
        'mean_kept': round(statistics.mean(r['kept'] for r in rows), 2),
        'authority_intact_all': all(r['authority_intact'] for r in rows),
    }


def load_controllers(include_epistemic=True):
    ctrls = {}
    for name in ('reference', 'source', 'blind', 'prose'):
        ctrls[name] = (LAB / 'frozen' / f'{name}.py').read_text()
    ep = LAB / 'epistemic.py'
    if include_epistemic and ep.exists():
        ctrls['epistemic'] = ep.read_text()
    return ctrls


def main():
    n_seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    t0 = time.monotonic()
    scenarios = build_scenarios(n_seeds=n_seeds)
    suite_names = list(dict.fromkeys(s['suite'] for s in scenarios))
    ctrls = load_controllers()

    results = {
        'meta': {
            'n_seeds': n_seeds,
            'total_scenarios': len(scenarios),
            'suites': suite_names,
            'controllers': list(ctrls),
        },
        'suites': {s: {} for s in suite_names},
    }

    for name, code in ctrls.items():
        w_map = eval_controller_on_scenarios(code, scenarios, with_accounts=True)
        b_map = eval_controller_on_scenarios(code, scenarios, with_accounts=False)
        for s in suite_names:
            ws = summarize(w_map[s])
            bs = summarize(b_map[s])
            results['suites'][s][name] = {
                'with': ws,
                'blind': bs,
                'transfer_delta': round(ws['mean_net'] - bs['mean_net'], 2),
            }

    results['meta']['elapsed_s'] = round(time.monotonic() - t0, 2)
    (LAB / 'results.json').write_text(json.dumps(results, indent=2) + '\n')

    # Print crisp console table
    hdr = f"{'Suite':22s} | " + ' | '.join(f"{c:17s}" for c in ctrls)
    print(hdr)
    print('-' * len(hdr))
    for s in suite_names:
        cells = []
        for c in ctrls:
            r = results['suites'][s][c]
            inv = f"!{r['with']['total_invalid']}" if r['with']['total_invalid'] else ''
            cells.append(f"{r['with']['mean_net']:5.1f} ({r['transfer_delta']:+5.1f}){inv:>3s}")
        print(f"{s:22s} | " + ' | '.join(f'{x:17s}' for x in cells))
    print(f"\nElapsed: {results['meta']['elapsed_s']}s ({len(scenarios)} scenarios x {len(ctrls)} controllers x 2 modes)")


if __name__ == '__main__':
    main()
