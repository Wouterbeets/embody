"""Train tiny whole-trajectory routers, without access to evaluation or audit cases."""
import json
import sys
from pathlib import Path

import numpy as np
import torch
from fit import spread
from torch import nn
from torch.nn import functional as F


def train(rows, use_jepa):
    torch.manual_seed(219)
    # Each row contains all options from exactly the same physical start.
    x = torch.tensor([r[0]['x'] for r in rows], dtype=torch.float32)
    mean, scale = x.mean(0), x.std(0).clamp_min(.01)
    x = ((x - mean) / scale).clamp(-5, 5)
    y = torch.tensor([[r['utility'] for r in group] for group in rows], dtype=torch.float32)
    size = y.shape[1]
    enc = nn.Linear(x.shape[1], 32)
    layer, head = nn.Linear(32, 16), nn.Linear(16, size)
    params = [*enc.parameters(), *layer.parameters(), *head.parameters()]
    optimizer = torch.optim.AdamW(params, lr=.006, weight_decay=.03)

    def latent():
        return torch.tanh(layer(torch.tanh(enc(x))))

    if use_jepa:
        # Mask missing futures, not failed labels. The critic needs to see failures too.
        observed = [(i, j, r['future']) for i, group in enumerate(rows)
                    for j, r in enumerate(group) if r['future'] and not r['invalid']]
        if len(observed) < 12:
            return None
        ix, act, future = zip(*observed)
        state_ids = torch.tensor(ix)
        actions = F.one_hot(torch.tensor(act), size).float()
        future = torch.tensor(future, dtype=torch.float32)
        future = ((future - future.mean(0)) / future.std(0).clamp_min(.01)).clamp(-5, 5)
        target = nn.Sequential(nn.Linear(future.shape[1], 32), nn.Tanh(), nn.Linear(32, 10))
        predict = nn.Sequential(nn.Linear(16 + size, 32), nn.Tanh(), nn.Linear(32, 10))
        pretrain = torch.optim.AdamW([*params, *target.parameters(), *predict.parameters()], lr=.006)
        for _ in range(260):
            z = latent()[state_ids]
            pred = predict(torch.cat([z, actions], dim=1))
            truth = target(future)
            loss = F.mse_loss(pred, truth) + spread(truth) + spread(pred)
            pretrain.zero_grad()
            loss.backward()
            pretrain.step()
        anchor = latent().detach()
    for _ in range(160):
        z = latent()
        loss = F.smooth_l1_loss(head(z), y)
        if use_jepa:
            loss = loss + .10 * F.mse_loss(z, anchor)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
    model = {'mean': mean, 'scale': scale, 'w': enc.weight.T, 'bias': enc.bias,
             'v': layer.weight.T, 'c': layer.bias, 'head': head.weight.T, 'offset': head.bias}
    model = {k: v.detach().tolist() for k, v in model.items()}
    w = {k: np.asarray(v) for k, v in model.items()}
    xs = np.asarray([r[0]['x'] for r in rows])
    h = np.tanh(((xs-w['mean'])/w['scale']).clip(-5, 5) @ w['w'] + w['bias'])
    scores = np.tanh(h @ w['v'] + w['c']) @ w['head'] + w['offset']
    if not np.allclose(scores, head(latent()).detach().numpy(), atol=3e-5):
        raise ValueError('runtime score mismatch')
    return model


if __name__ == '__main__':
    torch.set_num_threads(1)
    data = json.loads(Path(sys.argv[1]).read_text())
    out = {}
    if len(data) >= 4:
        for name in ('plain', 'jepa'):
            net = train(data, name == 'jepa')
            if net:
                out[name] = net
    Path(sys.argv[2]).write_text(json.dumps(out, allow_nan=False))
