import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

ACTIONS = (320, 300, 340, 280, 260, 240, 250, 270, 290)
LABELS = (8, 32, 128)
ARMS = ('plain', 'jepa', 'jepa_swap', 'swap')
GRID = {'plain': (0.,), 'jepa': (.25, 1., 4., 16.), 'jepa_swap': (.3, 1., 3., 10.), 'swap': (.3, 1., 3., 10.)}
BACKGROUND = 32
WIDTH = 12
HIDDEN = 32


def read(path):
    with open(path) as f:
        meta = json.loads(next(f))
        rows = [json.loads(line) for line in f]
    assert len(rows) == meta['n'] and len({r['seed'] for r in rows}) == len(rows), path
    return meta, rows


def table(rows):
    x = np.array([r['x'] for r in rows], np.float32)
    y = np.array([[r['results'][str(a)]['success'] for a in ACTIONS] for r in rows], np.float32)
    good = np.zeros(y.shape, bool)
    future = np.zeros((*y.shape, 3 * x.shape[1]), np.float32)
    for i, r in enumerate(rows):
        for j, a in enumerate(ACTIONS):
            o = r['results'][str(a)]
            if not o['invalid'] and len(o['future']) == 3:
                good[i, j] = True
                future[i, j] = np.asarray(o['future'], np.float32).ravel()
    return x, y, good, future


def add_background(x, future, seed):
    rng = np.random.default_rng(seed)
    now = rng.standard_normal((len(x), BACKGROUND)).astype(np.float32)
    later, state = [], now
    for _ in range(3):
        state = .98 * state + math.sqrt(1 - .98 ** 2) * rng.standard_normal(now.shape).astype(np.float32)
        later.append(state)
    later = np.repeat(np.concatenate(later, 1)[:, None], len(ACTIONS), axis=1)
    return np.concatenate((x, now), 1), np.concatenate((future, later), 2), now


def prepare(split, condition, stats, seed, device):
    x, y, good, future = split
    bg = None
    if condition == 'background':
        x, future, bg = add_background(x, future, seed)
    if stats is None:
        seen = future[good]
        stats = x.mean(0), x.std(0).clip(.002), seen.mean(0), seen.std(0).clip(.002)
    mx, sx, mf, sf = stats
    x = ((x - mx) / sx).clip(-5, 5)
    act = np.broadcast_to(((np.array(ACTIONS, np.float32) - 300) / 40)[None, :, None], (*y.shape, 1))
    inputs = np.concatenate((np.repeat(x[:, None], len(ACTIONS), 1), act), 2)
    future = ((future - mf) / sf).clip(-5, 5)
    send = lambda v: torch.as_tensor(np.array(v), device=device)
    return dict(x=send(inputs), y=send(y), good=send(good), future=send(future),
                bg=None if bg is None else send(bg)), stats


def layer(gens, n_in, n_out, device):
    bound = 1 / math.sqrt(n_in)
    w = torch.stack([torch.rand(n_out, n_in, generator=g) for g in gens]) * 2 * bound - bound
    b = torch.stack([torch.rand(n_out, generator=g) for g in gens]) * 2 * bound - bound
    return [w.to(device).requires_grad_(), b.to(device).requires_grad_()]


def apply(p, x):
    lead = 'sna' if x.dim() == 4 else 'na'
    h = torch.tanh(torch.einsum(f'{lead}i,soi->snao', x, p[0]) + p[1][:, None, None])
    return torch.einsum('snai,soi->snao', h, p[2]) + p[3][:, None, None]


def mlp(gens, n, device):
    return layer(gens, n, HIDDEN, device) + layer(gens, HIDDEN, WIDTH, device)


def score(head, z):
    return torch.einsum('snai,soi->snao', torch.tanh(z), head[0]).squeeze(-1) + head[1][:, None]


def spread(z, good):
    z = z[:, good]
    c = z - z.mean(1, keepdim=True)
    cov = c.transpose(1, 2) @ c / (z.shape[1] - 1)
    diag = cov.diagonal(dim1=1, dim2=2)
    off = cov.square().sum((1, 2)) - diag.square().sum(1)
    return F.relu(1 - (diag + 1e-4).sqrt()).mean(1) + .04 * off / WIDTH


def regress(z, goal, good):
    return (z[:, good] - goal[:, good]).square().mean((1, 2))


def swap_logits(z, goal, good, temperature):
    d = (goal[:, :, :, None] - z[:, :, None]).square().mean(-1)
    return (-d * temperature.exp()[:, None, None, None]).masked_fill(~good[None, :, None, :], -1e9)


def swap_loss(z, goal, good, temperature):
    logp = swap_logits(z, goal, good, temperature).log_softmax(-1).diagonal(dim1=2, dim2=3)
    return -logp[:, good].mean(1)


def step(opt, loss):
    opt.zero_grad()
    loss.sum().backward()
    opt.step()


def fit(arm, knob, data, labels, seeds, device):
    gens = [torch.Generator().manual_seed(1000 + s) for s in seeds]
    n, k, width = data['x'].shape
    net = mlp(gens, width, device)
    head = layer(gens, WIDTH, 1, device)
    target = mlp(gens, data['future'].shape[-1], device)
    subset = torch.zeros(len(seeds), n, device=device)
    for i, g in enumerate(gens):
        subset[i, torch.randperm(n, generator=g)[:labels].to(device)] = 1
    temperature = torch.full((len(seeds),), math.log(5.), device=device, requires_grad=True)
    good = data['good']
    tie = knob if arm == 'jepa' else .25
    weight = knob if 'swap' in arm else 0.
    latent = arm in ('jepa', 'jepa_swap')
    if arm != 'plain':
        opt = torch.optim.AdamW([*net, *target, temperature], lr=.006)
        for _ in range(240):
            z, goal = apply(net, data['x']), apply(target, data['future'])
            loss = spread(z, good) + spread(goal, good)
            if latent:
                loss = loss + regress(z, goal, good)
            if weight:
                loss = loss + weight * swap_loss(z, goal, good, temperature)
            step(opt, loss)
        goal, temperature = goal.detach(), temperature.detach()
    opt = torch.optim.AdamW([*net, *head], lr=.008, weight_decay=.025)
    for _ in range(150):
        z = apply(net, data['x'])
        bce = F.binary_cross_entropy_with_logits(score(head, z), data['y'].expand(len(seeds), n, k), reduction='none')
        loss = (bce.mean(2) * subset).sum(1) / labels
        if latent:
            loss = loss + tie * regress(z, goal, good)
        if weight:
            loss = loss + .25 * weight * swap_loss(z, goal, good, temperature)
        step(opt, loss)
    return net, head, target, temperature


@torch.no_grad()
def judge(model, arm, data):
    net, head, target, temperature = model
    z = apply(net, data['x'])
    s, y = score(head, z), data['y']
    pick = s.argmax(2)
    hits = torch.gather(y.expand(len(s), *y.shape), 2, pick[..., None]).squeeze(-1)
    better = (y[:, :, None] > y[:, None, :])
    gap = s[:, :, :, None] - s[:, :, None, :]
    auc = ((gap > 0).float() + .5 * (gap == 0).float())[:, better].mean(1)
    out = {'hits': hits.cpu().numpy(), 'auc': auc.cpu().numpy()}
    if arm != 'plain':
        goal = apply(target, data['future'])
        right = swap_logits(z, goal, data['good'], temperature).argmax(-1) == torch.arange(len(ACTIONS), device=z.device)
        out['swap'] = right[:, data['good']].float().mean(1).cpu().numpy()
    if data['bg'] is not None:
        code = z.mean(2)
        code = torch.cat((code, torch.ones_like(code[..., :1])), -1)
        half = code.shape[1] // 2
        sol = torch.linalg.lstsq(code[:, :half], data['bg'][:half].expand(len(z), -1, -1)).solution
        left = (data['bg'][half:] - code[:, half:] @ sol).square().sum((1, 2))
        base = (data['bg'][half:] - data['bg'][:half].mean(0)).square().sum()
        out['background'] = (1 - left / base).cpu().numpy()
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=('dev', 'test'))
    p.add_argument('frozen', type=Path)
    p.add_argument('root', type=Path)
    p.add_argument('--seeds', type=int, default=40)
    args = p.parse_args()
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    _, rows = read(args.frozen / 'train.jsonl')
    _, extra = read(args.frozen / 'extra.jsonl')
    for a, b in zip(rows, extra, strict=True):
        assert a['seed'] == b['seed'] and a['x'] == b['x']
        a['results'].update(b['results'])
    train = table(rows)
    meta, held = read(args.root / f'{args.mode}.jsonl')
    assert meta['hold'] == 5
    assert not {r['seed'] for r in rows} & {r['seed'] for r in held}
    evaluation = table(held)
    seeds = range(args.seeds) if args.mode == 'test' else range(500, 500 + args.seeds)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if args.mode == 'test':
        chosen = json.loads((args.root / 'chosen.json').read_text())
        assert chosen['code'] == code, 'code changed since tuning'
    summary, arrays, begin = {}, {}, time.monotonic()
    for condition in ('clean', 'background'):
        data, stats = prepare(train, condition, None, 11, device)
        held_out, _ = prepare(evaluation, condition, stats, 12 if args.mode == 'dev' else 13, device)
        for arm in ARMS:
            for knob in GRID[arm] if args.mode == 'dev' else (chosen['knobs'][arm],):
                for labels in LABELS:
                    out = judge(fit(arm, knob, data, labels, seeds, device), arm, held_out)
                    key = f'{condition}/{arm}/{knob}/{labels}'
                    summary[key] = {k: round(float(v.mean()), 4) for k, v in out.items()}
                    arrays[f'{condition}/{arm}/{labels}/{knob}'] = out['hits']
                    print(key, summary[key], round(time.monotonic() - begin), flush=True)
    y = evaluation[1]
    constant = int(train[1].sum(0).argmax())
    summary['constant'] = {'ms': ACTIONS[constant], 'hits': float(y[:, constant].mean())}
    summary['oracle'] = float(y.max(1).mean())
    if args.mode == 'dev':
        knobs = {arm: max(GRID[arm], key=lambda v: np.mean([summary[f'{c}/{arm}/{v}/{n}']['hits']
                 for c in ('clean', 'background') for n in LABELS])) for arm in ARMS}
        (args.root / 'chosen.json').write_text(json.dumps({'code': code, 'knobs': knobs}))
        print(knobs)
    (args.root / f'{args.mode}-summary.json').write_text(json.dumps(summary, indent=1))
    np.savez_compressed(args.root / f'{args.mode}-hits.npz', constant=y[:, constant], outcomes=y, **arrays)
    print({k: summary[k] for k in ('constant', 'oracle')})


if __name__ == '__main__':
    main()
