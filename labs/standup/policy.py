"""NumPy-only inference. One choice at the start of K2; no future observations."""
import argparse
import json
from pathlib import Path

import numpy as np
from swing import Swing


class Policy:
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as f:
            self.weights = dict(f)

    def clone(self, phase):
        w = self.weights
        h = np.maximum(0., min(1., phase) - w['knots'])
        return h @ w['clone_w'] + w['clone_b']

    def choose(self, arm, features):
        w = self.weights
        if arm == 'fixed':
            return int(w['fixed'])
        actions = w[arm + '_actions']
        x = np.asarray(features, dtype=np.float32)
        if x.shape != w['mean'].shape or not np.all(np.isfinite(x)):
            return 320
        state = np.clip((x - w['mean']) / w['scale'], -5., 5.)
        inputs = np.empty((len(actions), len(x) + 1), dtype=np.float32)
        inputs[:, :-1] = state
        inputs[:, -1] = (actions - 300) / 40
        h = np.tanh(inputs @ w[arm + '_w1'] + w[arm + '_b1'])
        z = h @ w[arm + '_w2'] + w[arm + '_b2']
        score = np.tanh(z) @ w[arm + '_w3'] + w[arm + '_b3']
        return int(actions[score.argmax()]) if np.all(np.isfinite(score)) else 320


def main():
    p = argparse.ArgumentParser(description='Export one timing policy without a Torch or NumPy runtime.')
    p.add_argument('policy', type=Path)
    p.add_argument('arm', choices=['residual', 'jepa', 'refined'])
    p.add_argument('output', type=Path)
    p.add_argument('traces', type=Path, nargs='+', help='JSONL files for parity checks')
    args = p.parse_args()
    model = Policy(args.policy)
    w, prefix = model.weights, args.arm + '_'
    exported = {k: w[k].tolist() for k in ('mean', 'scale')}
    exported.update({k: w[prefix + k].T.tolist() for k in ('actions', 'w1', 'b1', 'w2', 'b2', 'w3')})
    with args.output.open('x') as f:
        json.dump(exported, f, separators=(',', ':'))
    portable = Swing(args.output)
    count = 0
    for path in args.traces:
        with path.open() as f:
            next(f)
            for line in f:
                x = json.loads(line)['x']
                if portable.choose(x) != model.choose(args.arm, x):
                    raise ValueError(f'decision mismatch in {path}')
                count += 1
    print(args.arm, count, 'decisions matched')


if __name__ == '__main__':
    main()
