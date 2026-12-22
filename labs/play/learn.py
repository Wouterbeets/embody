import json
import sys
from pathlib import Path

import numpy as np
from conditions import FAILURES, exam, units, handicap

ACTIONS = np.array([240, 250, 260, 270, 280, 290, 300, 320, 340])
NEAR = np.exp(-.5 * ((ACTIONS[:, None] - ACTIONS) / 12.) ** 2)
ARMS = ('practice', 'random', 'play')
BUDGET, TRIES, SEEDS, TARGET = 100, 3, 200, .6


def read(path):
    with open(path) as f:
        meta = json.loads(next(f))
        rows = [json.loads(line) for line in f]
    assert len(rows) == meta['n'], path
    return rows


def table(rows):
    y = np.array([[bool(r['results'][str(a)]['success']) for a in ACTIONS] for r in rows])
    x = np.array([r['x'] if r['x'] else [np.nan] * 29 for r in rows])
    return x, y


class Memory:
    def __init__(self, width):
        self.x, self.tried, self.won, self.width = [], [], [], width

    def add(self, x, tried, won):
        self.x.append(x)
        self.tried.append(tried)
        self.won.append(won)

    def rates(self, x, tried, won):
        X = np.array(self.x).reshape(-1, len(x))
        T, W = (np.array(v, float).reshape(-1, 9) for v in (self.tried, self.won))
        prior = (W.sum(0) @ NEAR + .5) / (T.sum(0) @ NEAR + 1)
        seen = T @ NEAR
        local = (W @ NEAR + .5 * prior) / (seen + .5)
        w = np.exp(-.5 * ((X - x) ** 2).mean(1) / self.width ** 2)
        for a in np.flatnonzero(tried):
            w = w * (local[:, a] if won[a] else 1 - local[:, a])
        w = w[:, None] * seen
        return ((w * local).sum(0) + .05 * prior) / (w.sum(0) + .05)

    def episode(self, x, y, limit):
        tried, won = np.zeros(9, bool), np.zeros(9, bool)
        for _ in range(limit):
            p = self.rates(x, tried, won)
            p[tried] = -1
            a = int(p.argmax())
            tried[a], won[a] = True, y[a]
            if y[a]:
                break
        return tried, won


def life(arm, seed, ordinary, wide, width):
    rng = np.random.default_rng([seed, 5])
    m = Memory(width)
    ox, oy, oc = ordinary
    order = list(rng.permutation(len(ox)))
    log = []
    for i in order[:10]:
        t, w = m.episode(ox[i], oy[i], TRIES)
        m.add(ox[i], t, w)
        log.append((oc[i], w.any()))
    order, left, spent = order[10:], list(rng.permutation(len(wide[0]))), 0
    homes = trips = 0
    while spent < BUDGET:
        if arm == 'practice':
            i, (px, py, pc) = order.pop(), ordinary
        else:
            px, py, pc = wide
            if arm == 'random':
                i = left.pop()
            else:
                C, H = np.array([c for c, _ in log]), np.array([h for _, h in log], float)
                k = np.exp(-.5 * ((pc[left][:, None] - C) ** 2).mean(2))
                home = (k @ H) / (k.sum(1) + .3)
                i = left.pop(int(np.abs(home - TARGET).argmin()))
        t, w = m.episode(px[i], py[i], min(TRIES, BUDGET - spent))
        m.add(px[i], t, w)
        log.append((pc[i], w.any()))
        spent += t.sum()
        trips += 1
        homes += w.any()
    return m, homes / trips, trips


def main():
    root, frozen = Path(sys.argv[1]), Path(sys.argv[2])
    rows = read(frozen / 'train.jsonl')
    for a, b in zip(rows, read(frozen / 'extra.jsonl'), strict=True):
        assert a['seed'] == b['seed']
        a['results'].update(b['results'])
    ox, oy = table(rows)
    mean, sd = ox.mean(0), ox.std(0).clip(.002)
    scale = lambda x: ((np.where(np.isnan(x), mean, x) - mean) / sd).clip(-5, 5)
    rng = np.random.default_rng(3)
    ordinary = scale(ox), oy, np.c_[rng.uniform(-1, 1, (len(ox), 2)), np.ones(len(ox)), rng.uniform(-1, 1, len(ox))]
    wrows = read(root / 'wide.jsonl')
    wx, wy = table(wrows)
    wide = scale(wx), wy, np.array([units(handicap(r['seed'])) for r in wrows])
    print('some timing works: ordinary', oy.any(1).mean().round(3), 'wide', wy.any(1).mean().round(3), 'unreached', sum(r['x'] is None for r in wrows))
    if len(sys.argv) > 3:
        return
    d = ((ordinary[0][:, None] - ordinary[0]) ** 2).mean(2) ** .5
    width = float(np.median(np.sort(d, 1)[:, 5]))
    ex, ey = table(read(root / 'exam.jsonl'))
    kinds = np.array([FAILURES.index(exam(i)[0]) for i in range(len(ex))])
    hx, hy = table(read(Path(sys.argv[2]).parent / 'swap-jepa-20261222/dev.jsonl'))
    sets = {'exam': (scale(ex), ey), 'ordinary': (scale(hx), hy)}
    got = {}
    for arm in ARMS:
        trip = []
        for s in range(SEEDS):
            m, home, n = life(arm, s, ordinary, wide, width)
            trip.append((home, n))
            for name, (X, Y) in sets.items():
                for x, y in zip(X, Y):
                    t, w = m.episode(x, y, TRIES)
                    got.setdefault((name, arm), []).append((w.any(), w.any() and t.sum() == 1))
        print(arm, 'got home %.2f, trips %.1f' % tuple(np.mean(trip, 0)))
    got = {k: np.array(v, float).reshape(SEEDS, -1, 2) for k, v in got.items()}
    print('ceiling: exam', ey.any(1).mean().round(3), [round(float(ey[kinds == k].any(1).mean()), 2) for k in range(5)], 'ordinary', hy.any(1).mean().round(3))
    for (name, arm), v in got.items():
        extra = [round(float(v[:, kinds == k, 0].mean()), 3) for k in range(5)] if name == 'exam' else ''
        print(name, arm, 'within three %.3f first %.3f' % tuple(v.mean((0, 1))), extra)
    for name in sets:
        for other in ('practice', 'random'):
            d = (got[name, 'play'] - got[name, other])[:, :, 0]
            groups = [np.flatnonzero(kinds == k) for k in range(5)] if name == 'exam' else [np.arange(d.shape[1])]
            boot = []
            for _ in range(4000):
                cols = np.concatenate([rng.choice(g, len(g)) for g in groups])
                boot.append(d[rng.integers(SEEDS, size=SEEDS)].mean(0)[cols].mean())
            print(name, 'play -', other, '%.1f points' % (100 * d.mean()), (100 * np.percentile(boot, [2.5, 97.5])).round(1))


if __name__ == '__main__':
    main()
