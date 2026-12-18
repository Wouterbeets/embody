"""Epistemic Lineage Fold: meta-trust over ancestors & structural morphisms.

Unifies:
- Strict provenance separation (via != 'account' for first-hand experience)
- Empirical physical-lag inference (zero-shot from testimony, safe probe when blind)
- Per-source competing hypotheses (never last-write-wins; arrival-order invariant)
- Structural morphisms: identity, flipped (+1<->-1), cyclic shifts, pairwise swaps,
  and signature-based transfer across renamed worlds
- Exact 12-configuration Bayesian posterior per device (inherits negative testimony
  from dead ancestors and detects/recovers from mid-episode drift)
"""

import json

ACTS = ('a', 'b', 'c', 'd')
CONFIGS = tuple(
    {a: (1 if a == p else (-1 if a == m else 0)) for a in ACTS}
    for p in ACTS for m in ACTS if p != m
)

PERMS = {
    'id': {a: a for a in ACTS},
    'sh1': {ACTS[i]: ACTS[(i + 1) % 4] for i in range(4)},
    'sh2': {ACTS[i]: ACTS[(i + 2) % 4] for i in range(4)},
    'sh3': {ACTS[i]: ACTS[(i + 3) % 4] for i in range(4)},
    'sw_ac': {'a': 'c', 'c': 'a', 'b': 'd', 'd': 'b'},
    'sw_ab': {'a': 'b', 'b': 'a', 'c': 'd', 'd': 'c'},
    'sw_ad': {'a': 'd', 'd': 'a', 'b': 'c', 'c': 'b'},
}

# (kind, perm_name, sign, prior_weight)
MORPHISMS = [
    ('subj', 'id',    1, 1.00),
    ('subj', 'id',   -1, 0.25),
    ('subj', 'sh1',   1, 0.12),
    ('subj', 'sh2',   1, 0.12),
    ('subj', 'sh3',   1, 0.12),
    ('subj', 'sw_ac', 1, 0.12),
    ('subj', 'sw_ab', 1, 0.12),
    ('subj', 'sw_ad', 1, 0.12),
    ('sig',  'id',    1, 0.90),
    ('sig',  'id',   -1, 0.20),
]

MAX_SAFE_LAG = 3


def initial():
    return {
        'own': {},          # subj -> {act: dx}
        'prev_own': {},     # subj -> pre-drift {act: dx}
        'own_sig': {},      # subj -> last seen sig
        'own_hist': {},     # subj -> list of (x, bet_act, bet_within)
        'own_lag_votes': {},
        'sources': [],      # list of {'id': str, 'subj': {s: {a: dx}}, 'sig': {sig: {a: dx}}, 'lag_votes': {}}
    }


def _consistent(obs_map):
    vals = list(obs_map.values())
    return vals.count(1) <= 1 and vals.count(-1) <= 1 and vals.count(0) <= 2


def _record_own(mem, subj, act, dx):
    cur = mem['own'].setdefault(subj, {})
    contradicts = (act in cur and cur[act] != dx)
    if not contradicts:
        trial = dict(cur)
        trial[act] = dx
        contradicts = not _consistent(trial)
    if contradicts:
        prev = mem['prev_own'].setdefault(subj, {})
        prev.update(cur)
        mem['own'][subj] = {act: dx}
    else:
        cur[act] = dx


def _extract_trace(events):
    """Extract (by_subj, by_sig, lag_votes) from a sequence of embody.step/wake events."""
    hist = {}       # subj -> list of (x, bet_act, sig)
    lag_votes = {}
    for ev in events:
        if not isinstance(ev, dict) or ev.get('name') not in ('embody.step', 'embody.wake'):
            continue
        p = ev.get('payload')
        if not isinstance(p, dict):
            continue
        st = p.get('state')
        if not isinstance(st, dict):
            continue
        subj, x = st.get('subject'), st.get('x')
        if not isinstance(subj, str) or type(x) is not int:
            continue
        bet = p.get('bet')
        act = bet.get('act') if isinstance(bet, dict) and bet.get('act') in ACTS else None
        sig = st.get('sig') if isinstance(st.get('sig'), str) else None
        h = hist.setdefault(subj, [])
        h.append((x, act, sig))

    # First pass: infer empirical lag from first non-zero dx offset after an act.
    for subj, h in hist.items():
        n = len(h)
        for i in range(n):
            x0, act, _ = h[i]
            if act is None:
                continue
            for d in range(1, min(MAX_SAFE_LAG + 1, n - i)):
                if d > 1 and h[i + d - 1][1] is not None:
                    break
                if h[i + d][0] != h[i + d - 1][0]:
                    lag_votes[d] = lag_votes.get(d, 0) + 1
                    break

    lag = max(lag_votes, key=lambda k: (lag_votes[k], -k)) if lag_votes else 2

    # Second pass: pair each act at i with outcome x[i + lag] - x[i].
    by_subj, by_sig = {}, {}
    for subj, h in hist.items():
        n = len(h)
        for i in range(n - lag):
            x0, act, sig = h[i]
            if act is None:
                continue
            # Skip if another act intervened before lag.
            if any(h[i + j][1] is not None for j in range(1, lag)):
                continue
            dx = h[i + lag][0] - x0
            if dx in (-1, 0, 1):
                cur = by_subj.setdefault(subj, {})
                if (act in cur and cur[act] != dx) or not _consistent({**cur, act: dx}):
                    by_subj[subj] = {act: dx}
                else:
                    cur[act] = dx
                if sig is not None:
                    sc = by_sig.setdefault(sig, {})
                    if (act in sc and sc[act] != dx) or not _consistent({**sc, act: dx}):
                        by_sig[sig] = {act: dx}
                    else:
                        sc[act] = dx
    return by_subj, by_sig, lag_votes


def _ingest_account(mem, payload, prefix=''):
    if not isinstance(payload, dict):
        return
    rec = payload.get('record')
    if not isinstance(rec, list):
        return
    src_from = str(payload.get('from', 'unknown'))
    # Direct events from this ancestor body (excluding nested account.received).
    own_recs = [e for e in rec if isinstance(e, dict) and e.get('via') != 'account']
    by_subj, by_sig, lag_votes = _extract_trace(own_recs)
    if by_subj or by_sig or lag_votes:
        mem['sources'].append({
            'id': f'{prefix}{src_from}#{len(mem["sources"])}',
            'subj': by_subj,
            'sig': by_sig,
            'lag_votes': lag_votes,
        })
    # Also unpack any nested accounts (multi-generation chains) as distinct prior sources.
    for e in rec:
        if isinstance(e, dict) and e.get('name') == 'account.received':
            _ingest_account(mem, e.get('payload'), prefix=f'{src_from}>')


def _infer_lag(mem):
    if mem['own_lag_votes']:
        return max(mem['own_lag_votes'], key=lambda k: (mem['own_lag_votes'][k], -k)), True
    combined = {}
    for src in mem['sources']:
        for k, v in src['lag_votes'].items():
            combined[k] = combined.get(k, 0) + v
    if combined:
        return max(combined, key=lambda k: (combined[k], -k)), True
    return MAX_SAFE_LAG, False


def _settle_own_step(mem, subj, x, act, sig, *, commit_obs=True):
    """Advance own history for subj with observation (x, act); update own_lag_votes and own[subj]."""
    if sig is not None:
        mem['own_sig'][subj] = sig
    h = mem['own_hist'].setdefault(subj, [])
    # Check if x changed from previous obs on subj -> empirical lag vote!
    if h and x != h[-1][0]:
        # Find most recent act within MAX_SAFE_LAG steps back.
        for d in range(1, min(MAX_SAFE_LAG, len(h)) + 1):
            if h[-d][1] is not None:
                mem['own_lag_votes'][d] = mem['own_lag_votes'].get(d, 0) + 1
                break

    lag, lag_known = _infer_lag(mem)
    # Settle an act issued `lag` steps ago (if no intervening act occurred).
    if len(h) >= lag:
        x0, prev_act, prev_within = h[-lag]
        if prev_act is not None and not any(h[-j][1] is not None for j in range(1, lag)):
            dx = x - x0
            if dx in (-1, 0, 1):
                # If lag wasn't known yet and dx == 0 while prev_within > lag, wait for full prev_within.
                if lag_known or dx != 0 or lag >= (prev_within or MAX_SAFE_LAG):
                    _record_own(mem, subj, prev_act, dx)

    if commit_obs:
        h.append((x, act, None))


def update(memory, event):
    if not isinstance(event, dict):
        return memory
    name = event.get('name')
    p = event.get('payload')
    if name == 'account.received':
        _ingest_account(memory, p)
        return memory
    # Strict provenance guard: foreign via='account' steps NEVER enter first-hand memory.
    if name in ('embody.step', 'embody.wake') and event.get('via') != 'account' and isinstance(p, dict):
        st = p.get('state')
        if not isinstance(st, dict):
            return memory
        subj, x = st.get('subject'), st.get('x')
        if not isinstance(subj, str) or type(x) is not int:
            return memory
        sig = st.get('sig') if isinstance(st.get('sig'), str) else None
        bet = p.get('bet')
        act = bet.get('act') if isinstance(bet, dict) and bet.get('act') in ACTS else None
        within = bet.get('within') if isinstance(bet, dict) and type(bet.get('within')) is int else None
        _settle_own_step(memory, subj, x, act, sig, commit_obs=False)
        memory['own_hist'].setdefault(subj, []).append((x, act, within))
    return memory


def _morph_map(src, kind, perm_name, sign, subj, sig):
    raw = src['subj'].get(subj) if kind == 'subj' else (src['sig'].get(sig) if sig else None)
    if not raw:
        return None
    perm = PERMS[perm_name]
    return {perm[a]: (v * sign) for a, v in raw.items()}


def _score_hypotheses(mem, own_now, sig_now):
    """Score (source, morphism) hypotheses against ALL first-hand evidence across ALL devices."""
    # Include pre-drift own experience as a virtual source (enables instant mid-episode flip/swap recovery!).
    sources = list(mem['sources'])
    if mem['prev_own']:
        sources.append({'id': '__prev_own__', 'subj': mem['prev_own'], 'sig': {}, 'lag_votes': {}})

    hyps = [(None, None, None, None, 0.35)]  # null (blind uniform) hypothesis
    for src in sources:
        is_self = src['id'] == '__prev_own__'
        for kind, perm_name, sign, base_prior in MORPHISMS:
            if is_self and (kind != 'subj' or perm_name != 'id' or sign != -1):
                continue
            prior = 0.80 if is_self else base_prior
            weight = prior
            used = False
            for s, obs_map in own_now.items():
                pred = _morph_map(src, kind, perm_name, sign, s, sig_now.get(s))
                if not pred:
                    continue
                for a, dx in obs_map.items():
                    if a in pred:
                        used = True
                        if pred[a] == dx:
                            weight *= (6.0 if dx != 0 else 2.5)
                        else:
                            weight *= 0.04
            # Only keep hypotheses that actually apply to at least one known subject/sig in this source.
            if used or src['subj'] or src['sig']:
                hyps.append((src, kind, perm_name, sign, weight))
    return hyps


def _choose_action(mem, own_now, sig_now, subj):
    cur_own = own_now.get(subj, {})
    for a in ACTS:
        if cur_own.get(a) == 1:
            return a, 1.0

    cur_sig = sig_now.get(subj)
    hyps = _score_hypotheses(mem, own_now, sig_now)

    # Compute exact posterior over all 12 valid (plus, minus, zero, zero) configurations consistent with own[subj].
    valid_cfgs = [cfg for cfg in CONFIGS if all(cfg[a] == dx for a, dx in cur_own.items())]
    if not valid_cfgs:
        valid_cfgs = list(CONFIGS)

    cfg_weights = [0.0] * len(valid_cfgs)
    for src, kind, perm_name, sign, hw in hyps:
        if hw <= 1e-12:
            continue
        pred = None if src is None else _morph_map(src, kind, perm_name, sign, subj, cur_sig)
        if not pred:
            # Uniform distribution over valid_cfgs
            u = hw / len(valid_cfgs)
            for idx in range(len(valid_cfgs)):
                cfg_weights[idx] += u
            continue
        local = []
        for cfg in valid_cfgs:
            w = 1.0
            for a, pv in pred.items():
                w *= (8.0 if cfg[a] == pv else 0.15)
            local.append(w)
        z = sum(local) or 1.0
        for idx, lw in enumerate(local):
            cfg_weights[idx] += hw * (lw / z)

    total = sum(cfg_weights) or 1.0
    p_plus = {a: 0.0 for a in ACTS}
    p_minus = {a: 0.0 for a in ACTS}
    for cfg, cw in zip(valid_cfgs, cfg_weights):
        prob = cw / total
        for a, v in cfg.items():
            if v == 1:
                p_plus[a] += prob
            elif v == -1:
                p_minus[a] += prob

    # Untried actuators with positive probability of being +1, maximizing expected immediate delta.
    cands = [a for a in ACTS if a not in cur_own and p_plus[a] > 1e-9] or list(ACTS)
    best = max(cands, key=lambda a: (round(p_plus[a] - p_minus[a], 9), round(p_plus[a], 9), -ACTS.index(a)))
    return best, max(0.1, min(1.0, p_plus[best]))


def answer(memory, args):
    st = json.loads(args[0])
    if st.get('done'):
        return None
    subj, x = st.get('subject'), st.get('x')
    if not isinstance(subj, str) or type(x) is not int:
        return None
    sig = st.get('sig') if isinstance(st.get('sig'), str) else None

    # Work on a shallow-copied view of mutable state so answer() stays 100% pure.
    sim = {
        'own': {k: dict(v) for k, v in memory['own'].items()},
        'prev_own': {k: dict(v) for k, v in memory['prev_own'].items()},
        'own_sig': dict(memory['own_sig']),
        'own_hist': {k: list(v) for k, v in memory['own_hist'].items()},
        'own_lag_votes': dict(memory['own_lag_votes']),
        'sources': memory['sources'],
    }
    _settle_own_step(sim, subj, x, None, sig, commit_obs=False)

    lag, _ = _infer_lag(sim)
    act, want = _choose_action(sim, sim['own'], sim['own_sig'], subj)
    return {f'{subj}:{act}': {'act': act, 'expect': {'x': x + 1}, 'within': lag, 'want': want}}
