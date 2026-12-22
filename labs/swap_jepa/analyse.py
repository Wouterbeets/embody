import json
import sys
from pathlib import Path

import numpy as np

root = Path(sys.argv[1])
data = np.load(root / 'test-hits.npz')
summary = json.loads((root / 'test-summary.json').read_text())
rng = np.random.default_rng(7)
arms = ('plain', 'jepa', 'jepa_swap', 'swap')
out = {'constant': summary['constant'], 'oracle': summary['oracle']}
for condition in ('clean', 'background'):
    hits = {}
    for arm in arms:
        keys = [k for k in data.files if k.startswith(f'{condition}/{arm}/')]
        hits[arm] = np.stack([data[k] for k in sorted(keys, key=lambda k: int(k.split('/')[2]))])
        assert hits[arm].shape[0] == 3
        out[f'{condition}/{arm}'] = {'mean': hits[arm].mean().round(4).item(),
                                   'by_labels_8_32_128': hits[arm].mean((1, 2)).round(4).tolist()}
    for a, b in (('jepa_swap', 'jepa'), ('jepa_swap', 'plain'), ('jepa', 'plain'), ('jepa_swap', 'swap')):
        d = (hits[a] - hits[b]).mean(0)
        s, n = d.shape
        boot = [d[rng.integers(s, size=s)][:, rng.integers(n, size=n)].mean() for _ in range(5000)]
        lo, hi = np.percentile(boot, [2.5, 97.5])
        out[f'{condition}/{a}-{b}'] = {'points': round(100 * float(d.mean()), 2),
                                      'ci': [round(100 * float(lo), 2), round(100 * float(hi), 2)]}
print(json.dumps(out, indent=1))
