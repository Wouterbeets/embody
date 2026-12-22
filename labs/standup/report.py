"""Summarise paired physical results, never individual correlated ticks."""
import argparse
import hashlib
import json
import math
import time
from collections import Counter
from pathlib import Path

import numpy as np
from policy import Policy


def compare(rows, arm, baseline):
    pairs = Counter((r[arm]['success'], r[baseline]['success']) for r in rows)
    wins, losses = pairs[True, False], pairs[False, True]
    n = wins + losses
    # Two-sided exact sign test; exploratory, not adjusted for multiple comparisons.
    p = min(1., 2 * sum(math.comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n)
    return {'wins': wins, 'losses': losses, 'ties': len(rows) - n, 'p': p}


def summarize(meta, samples):
    if (not meta['policy'] or meta['split'] != 'test' or len(samples) != meta['n']
            or len({s['seed'] for s in samples}) != len(samples)):
        raise ValueError('need a complete, paired test set')
    rows = [s['results'] for s in samples]
    arms = list(rows[0])
    out = {}
    for name in arms:
        records = [r[name] for r in rows]
        for a in records:
            if a['success'] != (a['strict_s'] >= meta['hold'] and not a['invalid'] and not a['fallen']):
                raise ValueError('inconsistent settlement')
        times = [a['first_s'] for a in records if a['success']]
        out[name] = {
            'success': len(times), 'n': len(rows), 'invalid': sum(a['invalid'] for a in records),
            'falls': sum(a['fallen'] for a in records),
            'median_s': round(float(np.median(times)), 3) if times else None,
            'choices': dict(Counter(a['duration'] for a in records)),
            'vs': {b: compare(rows, name, b) for b in ('teacher', 'fixed', 'residual', 'jepa') if b != name},
        }
    return out


def bench(fn, values):
    samples = []
    for i in range(2100):
        val = values[i % len(values)]
        start = time.perf_counter_ns()
        fn(val)
        if i >= 100:
            samples.append((time.perf_counter_ns() - start) / 1000)
    return dict(zip(('p50_us', 'p99_us'), np.percentile(samples, [50, 99]).round(2).tolist()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('policy', type=Path)
    p.add_argument('test', type=Path)
    args = p.parse_args()
    with args.test.open() as f:
        meta = json.loads(next(f))
        samples = [json.loads(line) for line in f]
    if hashlib.sha256(args.policy.read_bytes()).hexdigest() != meta['policy']:
        p.error('weights do not match those used for testing')
    model = Policy(args.policy)
    results = summarize(meta, samples)
    for s in samples:
        for arm in ('fixed', 'residual', 'jepa', 'refined'):
            assert model.choose(arm, s['x']) == s['results'][arm]['duration']
        assert s['results']['distilled']['duration'] == s['results']['refined']['duration']
    for arm in ('residual', 'jepa', 'refined'):
        results[arm]['inference'] = bench(lambda x, a=arm: model.choose(a, x), [s['x'] for s in samples])
    results['clone']['inference'] = bench(model.clone, np.arange(1, 161) / 160)
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
