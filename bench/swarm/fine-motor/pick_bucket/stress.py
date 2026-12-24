"""Our own harder test, not part of the benchmark: camera tier with its fixed bias multiplied.

  python stress.py body.py BIAS [--touch] [--seeds a:b] [--out f.json]      BIAS 1 = kit camera tier (3 mm, 2 deg)
"""
import argparse
import json
import sys
from collections import Counter
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'kit'))
import run  # noqa: E402
import worlds  # noqa: E402


def episode(job):
    *job, scale = job
    plain = worlds.Eyes.noisy

    def noisy(self, name, pose):
        fresh = name not in self.bias
        out = plain(self, name, pose)
        if fresh:
            self.bias[name] = tuple(scale * b for b in self.bias[name])
            out = plain(self, name, pose)
        return out
    worlds.Eyes.noisy = noisy
    try:
        return run.episode(job)
    finally:
        worlds.Eyes.noisy = plain


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('body')
    a.add_argument('bias', type=float)
    a.add_argument('--touch', action='store_true')
    a.add_argument('--dynamics', action='store_true')
    a.add_argument('--seeds', default='200:240')
    a.add_argument('--jobs', type=int, default=4)
    a.add_argument('--out')
    a = a.parse_args()
    lo, hi = map(int, a.seeds.split(':'))
    kw = {'eyes': 'camera', 'touch': a.touch} | ({'dynamics': True} if a.dynamics else {})
    with get_context('spawn').Pool(a.jobs) as pool:
        rows = pool.map(episode, [(a.body, 'pick_bucket', kw, s, None, a.bias) for s in range(lo, hi)], chunksize=1)
    won = [r for r in rows if r['success']]
    lost = Counter((r['first_wakes'] + r['last_wakes'] or [{'bet': None}])[-1]['bet'] and
                   (r['first_wakes'] + r['last_wakes'])[-1]['bet']['id'] for r in rows if not r['success'])
    print(f"bias x{a.bias} touch={a.touch}: {len(won)}/{len(rows)} median steps {sorted(r['steps'] for r in won)[len(won) // 2] if won else 0}",
          'errors', sum(bool(r['error']) for r in rows), 'last miss when lost', dict(lost),
          'lost seeds', [r['seed'] for r in rows if not r['success']])
    if a.out:
        Path(a.out).write_text(json.dumps({'bias': a.bias, 'sensors': kw, 'rows': rows}, indent=1))
