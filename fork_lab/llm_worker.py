"""Untrusted guest worker running inside no-network bwrap + prlimit.

Receives line 1: {"code": "<python source>"}
Then per query line: {"events": [...], "queries": [{"obs": ..., "action": ..., "ctx": ...}, ...]}
Returns one JSON line: {"ok": true, "preds": [...], "state_repr": "..."} or {"ok": false, "error": "..."}.

Also supports causal latent ablation inside the guest:
- mode="intact": folds `events` from initial(), then runs predict on queries.
- mode="stripped": uses bare initial() without folding `events`.
- mode="shuffled": folds `alt_events` instead of `events`, then runs predict on queries.
"""

import json
import sys

from self import project

OUTCOMES = (-1, 0, 1)


def clean_probs(raw):
    if not isinstance(raw, dict):
        raise ValueError(f'predict must return dict, got {type(raw).__name__}')
    out = {}
    for k in OUTCOMES:
        v = raw.get(k, raw.get(str(k), 0.0))
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f'non-numeric prob for {k}: {v!r}')
        out[str(k)] = float(v)
    return out


def main():
    init_msg = json.loads(sys.stdin.readline())
    ns = {}
    exec(init_msg['code'], ns)
    for fn in ('initial', 'update', 'predict'):
        if fn not in ns or not callable(ns[fn]):
            raise ValueError(f'missing callable {fn}()')
    initial_fn, update_fn, predict_fn = ns['initial'], ns['update'], ns['predict']

    print(json.dumps({'ready': True}), flush=True)

    for line in sys.stdin:
        req = json.loads(line)
        mode = req['mode']
        if mode == 'stripped':
            knowledge = initial_fn()
        elif mode == 'shuffled':
            knowledge = project(req['alt_events'], initial_fn, update_fn)
        else:
            knowledge = project(req['events'], initial_fn, update_fn)

        preds = []
        for q in req['queries']:
            raw = predict_fn(knowledge, q['obs'], q['action'], q['ctx'])
            preds.append(clean_probs(raw))
        print(json.dumps({'ok': True, 'preds': preds}, allow_nan=False), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'ok': False, 'error': f'{type(exc).__name__}: {exc}'[:300]}), flush=True)
        sys.exit(1)
