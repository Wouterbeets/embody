"""One round of imitation, outcome learning and joint-embedding prediction on paired starts."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch
from policy import Policy
from torch import nn
from torch.nn import functional as F


def read(path, split):
    with path.open() as f:
        meta = json.loads(next(f))
        rows = [json.loads(line) for line in f]
    if meta['split'] != split or meta['policy'] or len(rows) != meta['n']:
        raise ValueError(f'need complete {split} counterfactuals: {path}')
    if len({r['seed'] for r in rows}) != len(rows):
        raise ValueError('duplicate starts')
    return meta, rows


def flat(rows, durations, weights):
    x = np.array([r['x'] for r in rows], np.float32)
    x = np.clip((x - weights['mean']) / weights['scale'], -5., 5.)
    obs = np.repeat(x, len(durations), axis=0)
    act = (np.tile(durations, len(rows))[:, None] - 300) / 40
    inputs = torch.tensor(np.hstack((obs, act)), dtype=torch.float32)
    outcomes = [r['results'][str(t)] for r in rows for t in durations]
    y = torch.tensor([o['success'] for o in outcomes], dtype=torch.float32)
    # Failed/invalid actions remain negatives. Don't invent a future for a broken simulation.
    good = torch.tensor([not o['invalid'] and len(o['future']) == 3 for o in outcomes])
    future = torch.tensor([o['future'] for o, ok in zip(outcomes, good) if ok], dtype=torch.float32).flatten(1)
    return inputs, y, good, future


def spread(z):
    centered = z - z.mean(0)
    cov = centered.T @ centered / (len(z) - 1)
    diag = cov.diag()
    return F.relu(1 - (diag + 1e-4).sqrt()).mean() + .04 * (cov - diag.diag()).square().sum() / len(diag)


def train(name, rows, actions, dev, base_actions, weights):
    torch.manual_seed(42)
    x, y, good, future = flat(rows, actions, weights)
    net = nn.Sequential(nn.Linear(x.shape[1], 32), nn.Tanh(), nn.Linear(32, 12))
    head = nn.Sequential(nn.Tanh(), nn.Linear(12, 1))
    if name != 'residual':
        # Prediction target is learned from the *future only*. Train both embeddings,
        # with a variance floor and off-diagonal covariance penalty to resist collapse.
        target = nn.Sequential(nn.Linear(future.shape[1], 32), nn.Tanh(), nn.Linear(32, 12))
        mean, sd = future.mean(0), future.std(0).clamp_min(.002)
        future = ((future - mean) / sd).clamp(-5, 5)
        opt = torch.optim.AdamW([*net.parameters(), *target.parameters()], lr=.006)
        for _ in range(240):
            z, expected = net(x[good]), target(future)
            loss = F.mse_loss(z, expected) + spread(z) + spread(expected)
            opt.zero_grad()
            loss.backward()
            opt.step()
        with torch.no_grad():
            dx, _, mask, dy = flat(dev, base_actions, weights)
            other = dx.view(len(dev), len(base_actions), -1).roll(1, dims=1).reshape_as(dx)
            goal = target(((dy - mean) / sd).clamp(-5, 5))
            mse = F.mse_loss(net(dx[mask]), goal)
            shuffled = F.mse_loss(net(other[mask]), goal)
            print(name, 'dev latent MSE / rotated actions / target std:',
                  [round(float(v), 4) for v in (mse, shuffled, goal.std(0).mean())])
    # Both neural arms consume precisely the same signals at actuation time. The
    # auxiliary term keeps the predictor tied to dynamics during supervised tuning.
    opt = torch.optim.AdamW([*net.parameters(), *head.parameters()], lr=.008, weight_decay=.025)
    for _ in range(150):
        z = net(x)
        loss = F.binary_cross_entropy_with_logits(head(z).squeeze(-1), y)
        if name != 'residual':
            loss = loss + .25 * F.mse_loss(z[good], expected.detach())
        opt.zero_grad()
        loss.backward()
        opt.step()
    weights[name + '_actions'] = np.array(actions, np.int32)
    for i, layer in enumerate((net[0], net[2], head[1]), 1):
        weights[name + '_w' + str(i)] = layer.weight.detach().numpy().T.copy()
        weights[name + '_b' + str(i)] = layer.bias.detach().numpy().copy()
    return head(net(x)).detach().numpy().reshape(len(rows), len(actions)).argmax(1)


def imitation(rows, weights):
    demos = [r['results']['320']['demo'][:160] for r in rows if r['results']['320']['success']]
    if not demos:
        raise ValueError('no successful teacher demonstrations')
    # A tiny ReLU net, fitted by least squares to the actual joint targets at 500 Hz.
    # The teacher enters K2 one 2 ms step into its 320 ms duration.
    weights['knots'] = np.arange(32) / 32
    h = np.maximum(0., np.arange(1, 161)[:, None] / 160 - weights['knots'])
    design = np.column_stack((h, np.ones(len(h))))
    w = np.linalg.lstsq(design, np.mean(demos, axis=0), rcond=None)[0]
    weights['clone_w'], weights['clone_b'] = w[:-1], w[-1]
    print('clone demonstrations:', len(demos), 'max radian error:', abs(design @ w - demos).max())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('training', type=Path)
    p.add_argument('dev', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--extra', type=Path, help='second round with new candidate timings for the SAME training seeds')
    args = p.parse_args()
    torch.set_num_threads(1)
    meta, rows = read(args.training, 'train')
    check, dev = read(args.dev, 'dev')
    for k in ('teacher', 'sources', 'durations', 'hold'):
        if meta[k] != check[k]:
            raise ValueError('dev mismatch: ' + k)
    if {r['seed'] for r in rows} & {r['seed'] for r in dev}:
        raise ValueError('development overlaps training')
    actions = meta['durations']
    x = np.asarray([r['x'] for r in rows], dtype=np.float32)
    weights = {'mean': x.mean(0), 'scale': x.std(0).clip(.002), 'teacher': json.dumps(meta['teacher'])}
    imitation(rows, weights)

    def fixed(opts):
        return max(opts, key=lambda t: sum(r['results'][str(t)]['success'] for r in rows))
    best = fixed(actions)
    weights['fixed'] = np.array(best)
    choices = {}
    for name in ('residual', 'jepa'):
        choices[name] = np.asarray(actions)[train(name, rows, actions, dev, actions, weights)]
    if args.extra:
        extra, more = read(args.extra, 'train')
        for k in ('teacher', 'sources', 'hold', 'n'):
            if extra[k] != meta[k]:
                raise ValueError('extra mismatch: ' + k)
        for a, b in zip(rows, more):
            if (a['seed'], a['x']) != (b['seed'], b['x']) or a['results'].keys() & b['results'].keys():
                raise ValueError('must branch new timings from identical starts')
            a['results'].update(b['results'])
        all_actions = actions + extra['durations']
        weights['fixed'] = np.array(fixed(all_actions))
        choices['refined'] = np.asarray(all_actions)[train('refined', rows, all_actions, dev, actions, weights)]
    else:
        print('Suggested refinement around the best constant (ms):', best - 10, best + 10)
    with args.output.open('xb') as f:
        np.savez(f, **weights)
    model = Policy(args.output)
    print('best training constant (ms):', int(weights['fixed']))
    for name, selected in choices.items():
        assert np.array_equal(selected, [model.choose(name, r['x']) for r in rows])
        if name != 'refined':
            n = sum(r['results'][str(model.choose(name, r['x']))]['success'] for r in dev)
            print(name, 'dev:', n, '/', len(dev))


if __name__ == '__main__':
    main()
