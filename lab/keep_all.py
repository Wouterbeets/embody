"""Minimal non-overwriting inheritance: keep all alternatives, ground per device, stop on contradiction.

Zero privileged permutations, zero signature mapping hints, zero source names, zero global lag.
"""

import json

ACTS = ('a', 'b', 'c', 'd')
CONFIGS = tuple(
    {a: (1 if a == p else (-1 if a == m else 0)) for a in ACTS}
    for p in ACTS for m in ACTS if p != m
)
MAX_LAG = 3


def initial():
    return {'own': {}, 'hist': {}, 'lag': {}, 'cands': {}, 'cand_lags': {}}


def _consistent(m):
    v = list(m.values())
    return v.count(1) <= 1 and v.count(-1) <= 1 and v.count(0) <= 2


def _record_own(mem, s, a, dx):
    cur = mem['own'].setdefault(s, {})
    if (a in cur and cur[a] != dx) or not _consistent({**cur, a: dx}):
        mem['own'][s] = {a: dx}
    else:
        cur[a] = dx


def _extract_per_device(events):
    """Extract per-device (obs_map, lag_votes, evidence_count) independently per subject."""
    hist = {}
    for ev in events:
        if not isinstance(ev, dict) or ev.get('name') not in ('embody.step', 'embody.wake'):
            continue
        p = ev.get('payload')
        st = p.get('state') if isinstance(p, dict) else None
        if not isinstance(st, dict) or not isinstance(st.get('subject'), str) or type(st.get('x')) is not int:
            continue
        bet = p.get('bet')
        act = bet.get('act') if isinstance(bet, dict) and bet.get('act') in ACTS else None
        hist.setdefault(st['subject'], []).append((st['x'], act))

    out = {}
    for s, h in hist.items():
        votes = {}
        n = len(h)
        for i in range(n):
            if h[i][1] is None:
                continue
            for d in range(1, min(MAX_LAG + 1, n - i)):
                if d > 1 and h[i + d - 1][1] is not None:
                    break
                if h[i + d][0] != h[i + d - 1][0]:
                    votes[d] = votes.get(d, 0) + 1
                    break
        lag = max(votes, key=lambda k: (votes[k], -k)) if votes else None
        if lag is None:
            continue
        obs, n_obs = {}, 0
        for i in range(n - lag):
            x0, act = h[i]
            if act is None or any(h[i + j][1] is not None for j in range(1, lag)):
                continue
            dx = h[i + lag][0] - x0
            if dx in (-1, 0, 1):
                n_obs += 1
                obs = {act: dx} if ((act in obs and obs[act] != dx) or not _consistent({**obs, act: dx})) else {**obs, act: dx}
        out[s] = (obs, votes, n_obs)
    return out


def _ingest(mem, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get('record'), list):
        return
    rec = payload['record']
    own_recs = [e for e in rec if isinstance(e, dict) and e.get('via') != 'account']
    for s, (obs, votes, n_obs) in _extract_per_device(own_recs).items():
        if obs:
            mem['cands'].setdefault(s, []).append((obs, n_obs))
        if votes:
            mem['cand_lags'].setdefault(s, []).append(votes)
    for e in rec:
        if isinstance(e, dict) and e.get('name') == 'account.received':
            _ingest(mem, e.get('payload'))


def _device_lag(mem, s):
    if mem['lag'].get(s):
        v = mem['lag'][s]
        return max(v, key=lambda k: (v[k], -k)), True
    # Only borrow a device's lag from testimony if testimony agrees on one lag for THAT device.
    votes = {}
    for cv in mem['cand_lags'].get(s, ()):
        for k, cnt in cv.items():
            votes[k] = votes.get(k, 0) + cnt
    if len(votes) == 1:
        return next(iter(votes)), True
    if votes:
        # Conflicting lag testimony -> take conservative max so we never overlap!
        return max(votes), True
    return MAX_LAG, False


def _settle(mem, s, x):
    h = mem['hist'].setdefault(s, [])
    if h and x != h[-1][0]:
        for d in range(1, min(MAX_LAG, len(h)) + 1):
            if h[-d][1] is not None:
                v = mem['lag'].setdefault(s, {})
                v[d] = v.get(d, 0) + 1
                break
    lag, known = _device_lag(mem, s)
    if len(h) >= lag:
        x0, prev_act, prev_w = h[-lag]
        if prev_act is not None and not any(h[-j][1] is not None for j in range(1, lag)):
            dx = x - x0
            if dx in (-1, 0, 1) and (known or dx != 0 or lag >= (prev_w or MAX_LAG)):
                _record_own(mem, s, prev_act, dx)


def update(memory, event):
    if not isinstance(event, dict):
        return memory
    name, p = event.get('name'), event.get('payload')
    if name == 'account.received':
        _ingest(memory, p)
    elif name in ('embody.step', 'embody.wake') and event.get('via') != 'account' and isinstance(p, dict):
        st = p.get('state')
        if isinstance(st, dict) and isinstance(st.get('subject'), str) and type(st.get('x')) is int:
            s, x = st['subject'], st['x']
            _settle(memory, s, x)
            bet = p.get('bet')
            act = bet.get('act') if isinstance(bet, dict) and bet.get('act') in ACTS else None
            w = bet.get('within') if isinstance(bet, dict) and type(bet.get('within')) is int else None
            memory['hist'].setdefault(s, []).append((x, act, w))
    return memory


def answer(memory, args):
    st = json.loads(args[0])
    if st.get('done'):
        return None
    s, x = st.get('subject'), st.get('x')
    if not isinstance(s, str) or type(x) is not int:
        return None
    sim = {
        'own': {k: dict(v) for k, v in memory['own'].items()},
        'hist': {k: list(v) for k, v in memory['hist'].items()},
        'lag': {k: dict(v) for k, v in memory['lag'].items()},
        'cands': memory['cands'],
        'cand_lags': memory['cand_lags'],
    }
    _settle(sim, s, x)
    lag, _ = _device_lag(sim, s)
    cur = sim['own'].get(s, {})
    for a in ACTS:
        if cur.get(a) == 1:
            return {f'{s}:{a}': {'act': a, 'expect': {'x': x + 1}, 'within': lag, 'want': 1.0}}

    valid = [cfg for cfg in CONFIGS if all(cfg[a] == dx for a, dx in cur.items())] or list(CONFIGS)
    weights = [1.0 / len(valid)] * len(valid)  # blind uniform baseline always stays in the pool

    # Non-overwriting candidate ensemble: keep only alternatives consistent with our own evidence on s.
    for cmap, n_obs in sim['cands'].get(s, ()):
        if any(a in cmap and cmap[a] != dx for a, dx in cur.items()):
            continue  # regret brake: contradicted alternative disqualified immediately
        matched = [i for i, cfg in enumerate(valid) if all(cfg[a] == v for a, v in cmap.items())]
        if matched:
            share = (1.0 + 0.5 * min(n_obs, 6)) / len(matched)
            for i in matched:
                weights[i] += share

    total = sum(weights) or 1.0
    p_plus = {a: sum(w for cfg, w in zip(valid, weights) if cfg[a] == 1) / total for a in ACTS}
    p_minus = {a: sum(w for cfg, w in zip(valid, weights) if cfg[a] == -1) / total for a in ACTS}
    cands = [a for a in ACTS if a not in cur and p_plus[a] > 1e-9] or list(ACTS)
    best = max(cands, key=lambda a: (round(p_plus[a] - p_minus[a], 9), round(p_plus[a], 9), -ACTS.index(a)))
    return {f'{s}:{best}': {'act': best, 'expect': {'x': x + 1}, 'within': lag, 'want': max(0.1, min(1.0, p_plus[best]))}}
