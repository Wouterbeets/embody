"""Search for corrections to a learned timing prior. Short rollouts are not standing labels."""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import warp as wp
from batch import Batch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from swing import Swing


def descriptor(q):
    # Short-horizon features: posture, angular progress and vertical velocity proxy.
    w, x, y, z = q[:, -3:, 3:7].transpose(2, 0, 1)
    h = q[:, -3:, 2]
    up = 1 - 2*(x*x + y*y)
    tilt = 2*(x*z - w*y)
    roll = np.abs(2*(w*x + y*z))
    return np.column_stack((h, up, tilt, roll, np.diff(h), np.diff(up), q[:, -1, [7, 10, 11, 21]]))


def calibrate(root, world, data):
    with np.load(root / f'{world}-1024-100.npz') as ref:
        n = len(data['pos']) * len(data['actions'])
        if ref['bad'][:n].any() or not np.array_equal(ref['ids'][:n], np.arange(n)):
            raise ValueError('need complete valid calibration traces')
        f = descriptor(ref['trace'][:n]).astype(float)
    with (root/'labels.jsonl').open() as src:
        rows = [json.loads(line) for line in src]
    if [r['seed'] for r in rows] != list(range(9000000, 9000000 + len(data['pos']))):
        raise ValueError('need all matched labels')
    y = np.array([r['results'][str(a)]['success'] for r in rows for a in data['actions']], float)
    def fit(ix):
        center, scale = f[ix].mean(0), f[ix].std(0).clip(.0001)
        x = ((f[ix]-center)/scale).clip(-3, 3)
        b = y[ix].mean()
        weights = np.linalg.solve(x.T@x + 4*np.eye(x.shape[1]), x.T@(y[ix]-b))
        def score(trace):
            return (((trace-center)/scale).clip(-3, 3) @ weights + b).clip(0, 1)
        return score
    # Hold out whole poses. Ranking six commands on one start is the relevant test.
    folds = np.repeat(np.arange(len(rows)) % 4, len(data['actions']))
    pred = np.zeros(n)
    for k in range(4):
        pred[folds == k] = fit(folds != k)(f[folds == k])
    chosen = pred.reshape(len(rows), -1).argmax(1)
    wins = y.reshape(len(rows), -1)[np.arange(len(rows)), chosen].sum()
    print('calibration', world, 'out-of-fold picks', int(wins), '/', len(rows),
          'random expectation', round(float(y.mean()*len(rows)), 2),
          'prior', sum(r['results'][str(r['prior_ms'])]['success'] for r in rows), flush=True)
    if wins <= y.mean() * len(rows):
        raise ValueError('early score does not beat uniform choice')
    return fit(np.ones(n, bool))


def motions(genes):
    # Local bounded, mirror-symmetric perturbations. Never touch fingers or gains.
    d = np.zeros((len(genes), 44), dtype=float)
    d[:, 0] = 2 * np.round(genes[:, 0] * 10)
    for i, (j, k, sign, bound) in enumerate(((0, 6, 1, .04), (1, 7, -1, .035), (3, 9, 1, .05),
                                             (4, 10, 1, .04), (14, 14, 1, .025), (15, 22, 1, .06),
                                             (16, 23, -1, .05), (18, 25, 1, .05)), 1):
        d[:, j+1] = bound * genes[:, i]
        d[:, k+1] = sign * d[:, j+1]
    return d


def thermal_check():
    cmd = ['nvidia-smi', '--id=0', '--query-gpu=temperature.gpu,memory.free', '--format=csv,noheader,nounits']
    heat, free = map(float, subprocess.check_output(cmd, text=True, timeout=5).strip().split(','))
    if not np.isfinite([heat, free]).all() or heat >= 81 or free < 4096:
        raise RuntimeError(f'GPU headroom guard: {heat} C, {free} MiB free')


def search(root, world, batch_size, count, data, prior, readout, inputs=None):
    # One genome per group of 32. Every genome faces every start, not a cherry-picked best pose.
    n = len(prior)
    assert batch_size % n == 0
    group = batch_size // n
    ix = np.tile(np.arange(n), group)
    batch = Batch(root/'models'/f'{world}.xml', data, batch_size)
    rng = np.random.default_rng(9851)
    best = np.empty((0, 10))
    invalid = 0
    started = time.monotonic()
    for turn, begin in enumerate(range(0, count, group)):
        if turn % 10 == 0:
            thermal_check()
        keep = min(group, count - begin)
        if inputs is None:
            genes = rng.uniform(-1, 1, (group, 9))
            if len(best):
                half = group // 2
                a, b = rng.integers(0, len(best), (2, half))
                blend = rng.uniform(.2, .8, (half, 1))
                parents = blend*best[a, 1:] + (1-blend)*best[b, 1:]
                genes[:half] = (parents + rng.normal(0., .15, parents.shape)).clip(-1, 1)
            else:
                genes[0] = 0.
        else:
            genes = np.resize(inputs[begin:begin+keep], (group, 9))
        delta = np.repeat(motions(genes), n, axis=0)
        targets = data['poses'][ix].copy()
        targets[:, 1] += delta[:, 1:]
        ms = np.clip(prior[ix] + delta[:, 0], 240, 340).astype(int)
        batch.reset(data, ix, ms, targets=targets)
        trace, bad, overflow = batch.run()
        if overflow.any():
            raise RuntimeError(f'physics capacity/solver overflow: {np.bitwise_or.reduce(overflow)}')
        quality = readout(descriptor(trace)).reshape(group, n)
        # Drop whole genotypes with even one invalid world, penalise extrapolation.
        eligible = ~bad.reshape(group, n).any(1) & np.isfinite(quality).all(1)
        fitness = quality.mean(1) - .15*quality.std(1) - .04*np.mean(genes**2, axis=1)
        if not begin:
            source = 'unchanged prior' if inputs is None else 'capsule winner'
            print(source, 'proxy score', world, round(float(fitness[0]), 5), flush=True)
        invalid += int(bad[:keep*n].sum())
        valid = np.column_stack((fitness, genes))[:keep][eligible[:keep]]
        top = np.vstack((best, valid))
        best = top[np.argsort(-top[:, 0])[:128]]
        if turn % 10 == 0 or begin+keep == count:
            elapsed = time.monotonic()-started
            progress = {'model': world, 'screens': (begin+keep)*n, 'invalid': invalid,
                        'sps': round((begin+keep)*n*192/elapsed), 'elapsed_s': round(elapsed, 2),
                        'top_proxy': float(best[0, 0]) if len(best) else None}
            print(json.dumps(progress), flush=True)
            tmp = root / 'search.tmp'
            tmp.write_text(json.dumps(progress))
            os.replace(tmp, root/'search.json')
            np.save(root/f'{world}-elites.npy', best)
    if len(best) < 2:
        raise RuntimeError('too few valid genomes')
    return best


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('prior', type=Path)
    parser.add_argument('--genomes', type=int, default=125000)
    parser.add_argument('--batch', type=int, default=4096)
    parser.add_argument('--calibrate-only', action='store_true')
    args = parser.parse_args()
    if not 2 <= args.genomes <= 125000 or args.batch not in (256, 512, 1024, 2048, 4096):
        parser.error('invalid population size')
    root = args.root
    with np.load(root/'cases.npz') as src:
        data = dict(src)
    policy = Swing(args.prior)
    prior = np.array([policy.choose(x) for x in data['x']])
    readouts = {w: calibrate(root, w, data) for w in ('capsule', 'hull')}
    if args.calibrate_only:
        return
    if (root / 'finalists.json').exists():
        parser.error('use a new directory; refusing to overwrite a frozen search')
    wp.init()
    wp.set_device('cuda:0')
    thermal_check()
    best = search(root, 'capsule', args.batch, args.genomes, data, prior, readouts['capsule'])
    finalists = search(root, 'hull', args.batch, len(best), data, prior, readouts['hull'], best[:, 1:])
    values = {'genomes': args.genomes, 'starts': len(prior), 'finalists': {
        'fast': motions(best[:1, 1:])[0].tolist(), 'hull': motions(finalists[:1, 1:])[0].tolist()}}
    with (root/'finalists.json').open('x') as f:
        json.dump(values, f, indent=2)


if __name__ == '__main__':
    main()
