"""Fit shared and pose-specialist K2 policies from search data only (CPU, no services)."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import torch
from fit import train
from policy import Policy
from swing import Swing


def fit(bank, pose, rows):
    # Last fifth reserved for a prediction diagnostic, never for picking winners.
    if len(rows) < 12:
        return []
    split = len(rows) * 4 // 5
    train_rows, diagnostic = rows[:split], rows[split:]
    actions = list(map(int, rows[0]['results']))
    x = np.asarray([r['x'] for r in train_rows], dtype=np.float32)
    weights = {'mean': x.mean(0), 'scale': x.std(0).clip(.002)}
    outcomes = [a['success'] for r in train_rows for a in r['results'].values()]
    if sum(outcomes) < 4 or not any(not y for y in outcomes):
        return []
    names = []
    for arm in ('residual', 'jepa'):
        if arm == 'jepa' and any(sum(not a['invalid'] and len(a['future']) == 3
                                    for r in part for a in r['results'].values()) < 3
                                 for part in (train_rows, diagnostic)):
            continue
        train(arm, train_rows, actions, diagnostic, actions, weights)
        name = f'{pose}-{arm}'
        out = {k: weights[k].tolist() for k in ('mean', 'scale')}
        out.update({k: weights[arm + '_' + k].T.tolist() for k in ('actions', 'w1', 'b1', 'w2', 'b2', 'w3')})
        path = bank / (name + '.json')
        path.write_text(json.dumps(out, allow_nan=False, separators=(',', ':')))
        names.append(name)
    path = bank / (pose + '.npz')
    np.savez(path, **weights)
    reference = Policy(path)
    verified = []
    for name in names:
        model = Swing(bank / (name + '.json'))
        if any(model.choose(r['x']) != reference.choose(name.split('-')[1], r['x']) for r in rows):
            print('Excluded: portable model parity failed:', name, flush=True)
        else:
            verified.append(name)
    return verified


def main(root):
    torch.set_num_threads(1)
    groups = {'all': []}
    for path in sorted((root / 'cases/collect').glob('*.json')):
        row = json.loads(path.read_text())
        if 'x' in row:
            groups.setdefault(row['pose'], []).append(row)
            groups['all'].append(row)
    # Don't let seed ordering make the pooled diagnostic a single posture.
    rng = np.random.default_rng(731)
    bank = root / 'bank'
    index = {}
    for pose, rows in groups.items():
        rng.shuffle(rows)
        index[pose] = fit(bank, pose, rows)
        print(pose, len(rows), index[pose], flush=True)
    (bank / 'index.tmp').write_text(json.dumps(index, indent=2))
    os.replace(bank / 'index.tmp', bank / 'index.json')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
