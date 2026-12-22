"""CPU-only referee, never a surrogate: measure actual unsupported standing after K2."""
import argparse
import copy
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import floor
import trials
from swing import Swing


def evaluate(seed):
    r = floor.rig
    pre = trials.start(r, seed)
    base = selector.choose(pre[3])
    if not audit:
        np.testing.assert_allclose(pre[3], inputs['x'][seed - 9000000], atol=1e-6)
        arms = {str(ms): (int(ms), None) for ms in inputs['actions']}
    else:
        arms = {'teacher': (320, None), 'prior': (base, None)}
        arms.update({name: (int(np.clip(base + motion[0], 240, 340)), motion[1:]) for name, motion in finalists.items()})
    state, results = r.data, {}
    try:
        for name, (duration, delta) in arms.items():
            r.data = copy.copy(state)
            trial = copy.deepcopy(pre)
            if delta is not None:
                trial[0].kip_poses = copy.deepcopy(trial[0].kip_poses)
                trial[0].kip_poses[1] = np.clip(np.asarray(trial[0].kip_poses[1])+delta, r.qmin, r.qmax).tolist()
            row = trials.launch(r, trial, duration, trials.HZ * (5 if audit else 1))
            row.pop('future')
            results[name] = row
    finally:
        r.data = state
    return {'seed': seed, 'prior_ms': base, 'results': results}


def main():
    global inputs, audit, selector, finalists
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('campaign', type=Path)
    p.add_argument('root', type=Path)
    p.add_argument('--audit', type=Path, help='frozen finalists JSON, otherwise collect calibration outcomes')
    p.add_argument('-j', type=int, default=4)
    args = p.parse_args()
    floor.setup(args.campaign)
    selector = Swing(args.campaign/'jepa.json')
    audit = args.audit is not None
    if audit:
        finalists = json.loads(args.audit.read_text())['finalists']
    with np.load(args.root / 'cases.npz') as f:
        inputs = dict(f)
    seeds = range(9100000, 9100064) if audit else range(9000000, 9000000+len(inputs['x']))
    path = args.root / ('audit.jsonl' if audit else 'labels.jsonl')
    started = time.perf_counter()
    counts = {}
    with path.open('x') as f, mp.get_context('fork').Pool(args.j) as pool:
        for i, rec in enumerate(pool.imap(evaluate, seeds)):
            print(json.dumps(rec, allow_nan=False), file=f, flush=True)
            for k, r in rec['results'].items():
                counts[k] = counts.get(k, 0) + int(r['success'])
            print(i+1, 'of', len(seeds), counts, round(time.perf_counter() - started, 2), flush=True)


if __name__ == '__main__':
    main()
