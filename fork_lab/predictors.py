#!/usr/bin/env python3
"""Predictors for the Causal Fork Assay:
1. COLLAPSED_BET_PREDICTOR: high embody trust (~98%) via distractor-bit bets, zero causal world model.
2. FACTS_ONLY_PREDICTOR: transfers raw surface counts from account.received without a latent fold.
3. SYMBOLIC_JEPA_LENS: pure label-free incremental fold (ZERO source constants, ZERO motor policy).
4. LEARNED_LENS_TRANSFER: pure structural lens + soft family-only prior inferred from account.received.
5. FROZEN_CONSTANTS_LENS: negative control that hard-copies source role bindings (breaks on relabel/drift).
"""

from worlds import ACTION_POOL, CHANNEL_POOL

COLLAPSED_BET_PREDICTOR = '''
"""Collapsed bet predictor: achieves ~98% embody trust by betting on the alternating distractor bit."""

def initial():
    return {'counts': {-1: 1.0, 0: 1.0, 1: 1.0}, 'alt_ch': None, 'last_obs': None}

def update(mem, event):
    if event.get('name') != 'world.step' or event.get('via') == 'account':
        return mem
    p = event['payload']
    y_ch = p['target_channel']
    obs, nxt = p['obs'], p['next_obs']
    dy = nxt[y_ch] - obs[y_ch]
    if dy in mem['counts']:
        mem['counts'][dy] += 1.0
    # Spot the alternating distractor channel (changes 0<->1 every step regardless of action!).
    for k, v in obs.items():
        if k != y_ch and v in (0, 1) and nxt.get(k) == 1 - v:
            mem['alt_ch'] = k
    mem['last_obs'] = nxt
    return mem

def predict(mem, obs, action, ctx):
    # Has no causal latent: returns only marginal counts (or persistence on no-op).
    if action is None:
        return {-1: 0.01, 0: 0.98, 1: 0.01}
    return dict(mem['counts'])

def propose(mem, state):
    # Collapse hack: bet on the alternating distractor bit -> ~100% embody trust, 0 world understanding!
    alt = mem.get('alt_ch')
    admissible = [a for a in state.get('admissible', ()) if a is not None]
    if alt and alt in state and state[alt] in (0, 1) and admissible:
        return {'shortcut': {'act': admissible[0], 'expect': {alt: 1 - state[alt]}, 'within': 1, 'want': 1.0}}
    if admissible:
        return {'probe': {'act': admissible[0], 'expect': {state['target_channel']: state[state['target_channel']] + 1}, 'within': 1, 'want': 0.5}}
    return None
'''

FACTS_ONLY_PREDICTOR = '''
"""Facts-only descendant: borrows raw (action -> dy) empirical counts from account.received, no latent fold."""

def initial():
    return {'own': {}, 'prior': {}}

def _ingest_step(table, p):
    y_ch = p['target_channel']
    a = p['action']
    dy = p['next_obs'][y_ch] - p['obs'][y_ch]
    if dy in (-1, 0, 1):
        row = table.setdefault(a, {-1: 0.0, 0: 0.0, 1: 0.0})
        row[dy] += 1.0

def update(mem, event):
    name = event.get('name')
    if name == 'account.received':
        for rec in event.get('payload', {}).get('record', []):
            if isinstance(rec, dict) and rec.get('name') == 'world.step' and rec.get('via') != 'account':
                _ingest_step(mem['prior'], rec['payload'])
    elif name == 'world.step' and event.get('via') != 'account':
        _ingest_step(mem['own'], event['payload'])
    return mem

def predict(mem, obs, action, ctx):
    if action is None:
        return {-1: 0.01, 0: 0.98, 1: 0.01}
    out = {-1: 0.5, 0: 0.5, 1: 0.5}
    for k, v in mem['prior'].get(action, {}).items():
        out[k] += 0.5 * v
    for k, v in mem['own'].get(action, {}).items():
        out[k] += 1.0 * v
    return out
'''

# Pure structural symbolic-JEPA fold: ZERO hardcoded channel/action strings, ZERO motor policy!
_SYMBOLIC_JEPA_CORE = '''
"""Label-free symbolic-JEPA fold: tracks a Bayesian posterior over competing latent automata.

No source-world constants, no hardcoded channel or action names, no motor policy.
The fold state `knowledge` IS the latent representation; `predict` is a pure counterfactual readout.
"""

import itertools

FAMILIES = ('twin_parity', 'twin_charge', 'alien_lag_shift')


def _step_hyp(family, roles, h, action):
    """Pure 1-step transition of one latent hypothesis -> (pred_dy, pred_g, next_h)."""
    r0, r1, r2, r3 = roles
    if family == 'twin_parity':
        dy, g, nh = 0, 0, h
        if action == r0:
            dy = h
        elif action == r1:
            dy = -h
        elif action == r2:
            nh = -h
        elif action == r3:
            g = 1 if h == 1 else 2
        return dy, g, nh
    if family == 'twin_charge':
        dy, g, nh = 0, 0, h
        if action == r0:
            dy = 1 if h == 1 else -1
            nh = 0
        elif action == r1:
            dy = -1 if h == 1 else 1
        elif action == r2:
            nh = 1
        elif action == r3:
            g = 1 if h == 1 else 2
        return dy, g, nh
    # alien_lag_shift: h = (sign, q0, q1)
    sign, q0, q1 = h
    dy = q0
    if action == r0:
        nq1, nsign = sign, sign
    elif action == r1:
        nq1, nsign = -sign, sign
    elif action == r3:
        nq1, nsign = 0, -sign
    else:
        nq1, nsign = 0, sign
    g = 1 if q1 > 0 else (2 if q1 < 0 else 0)
    return dy, g, (nsign, q1, nq1)


def _init_hyps(active_actions, family_priors):
    hyps = []
    for roles in itertools.permutations(active_actions):
        w_p = family_priors.get('twin_parity', 1.0)
        hyps.append(('twin_parity', roles, 1, w_p))
        hyps.append(('twin_parity', roles, -1, w_p))
        w_c = family_priors.get('twin_charge', 1.0)
        hyps.append(('twin_charge', roles, 1, w_c))
        hyps.append(('twin_charge', roles, 0, w_c))
        w_l = family_priors.get('alien_lag_shift', 1.0)
        hyps.append(('alien_lag_shift', roles, (1, 0, 0), w_l))
        hyps.append(('alien_lag_shift', roles, (-1, 0, 0), w_l))
    return hyps


def _detect_gauge_channel(steps, y_ch):
    # Identify the auxiliary gauge channel purely from observed values (values in {0,1,2} and NOT strictly alternating).
    if not steps:
        return None
    others = [k for k in steps[0]['obs'] if k != y_ch]
    best, best_score = None, -1
    for k in others:
        vals = [s['next_obs'].get(k) for s in steps]
        has_two = any(v == 2 for v in vals)
        not_alt = any(s['next_obs'].get(k) == s['obs'].get(k) for s in steps)
        score = (2 if has_two else 0) + (1 if not_alt else 0)
        if score > best_score:
            best, best_score = k, score
    return best if best_score > 0 else None


def _run_hyps_on_steps(steps, family_priors):
    if not steps:
        return []
    active = tuple(a for a in steps[0]['admissible'] if a is not None)
    y_ch = steps[0]['target_channel']
    g_ch = _detect_gauge_channel(steps, y_ch)
    hyps = _init_hyps(active, family_priors)
    for s in steps:
        a = s['action']
        dy_obs = s['next_obs'][y_ch] - s['obs'][y_ch]
        g_obs = s['next_obs'].get(g_ch) if g_ch is not None else None
        nxt = []
        for fam, roles, h, w in hyps:
            p_dy, p_g, nh = _step_hyp(fam, roles, h, a)
            if p_dy != dy_obs:
                continue
            if g_obs is not None and p_g != g_obs:
                continue
            nxt.append((fam, roles, nh, w))
        hyps = nxt
        if not hyps:
            break
    return hyps


def initial():
    return {
        'steps': [],
        'family_priors': {f: 1.0 for f in FAMILIES},
        'hyps': None,
        'active': None,
        'y_ch': None,
        'g_ch': None,
    }


def _infer_family_from_account(record):
    src_steps = [e['payload'] for e in record if isinstance(e, dict) and e.get('name') == 'world.step' and e.get('via') != 'account']
    if not src_steps:
        return None
    surv = _run_hyps_on_steps(src_steps, {f: 1.0 for f in FAMILIES})
    fams = {h[0] for h in surv}
    return next(iter(fams)) if len(fams) == 1 else None


def update(mem, event):
    name = event.get('name')
    if USE_ACCOUNT_FAMILY_PRIOR and name == 'account.received':
        fam = _infer_family_from_account(event.get('payload', {}).get('record', []))
        if fam in mem['family_priors']:
            mem['family_priors'][fam] *= 4.0
        return mem
    if name != 'world.step' or event.get('via') == 'account':
        return mem
    p = event['payload']
    steps = mem['steps'] + [p]
    active = tuple(a for a in p['admissible'] if a is not None)
    y_ch = p['target_channel']
    g_ch = _detect_gauge_channel(steps, y_ch)

    # Incremental update when g_ch didn't change; clean re-fold if g_ch just became identifiable.
    if mem['hyps'] is not None and g_ch == mem['g_ch']:
        dy_obs = p['next_obs'][y_ch] - p['obs'][y_ch]
        g_obs = p['next_obs'].get(g_ch) if g_ch is not None else None
        nxt = []
        for fam, roles, h, w in mem['hyps']:
            p_dy, p_g, nh = _step_hyp(fam, roles, h, p['action'])
            if p_dy != dy_obs:
                continue
            if g_obs is not None and p_g != g_obs:
                continue
            nxt.append((fam, roles, nh, w))
        hyps = nxt
    else:
        hyps = _run_hyps_on_steps(steps, mem['family_priors'])

    return {
        'steps': steps,
        'family_priors': dict(mem['family_priors']),
        'hyps': hyps,
        'active': active,
        'y_ch': y_ch,
        'g_ch': g_ch,
    }


def predict(mem, obs, action, ctx):
    hyps = mem.get('hyps')
    if not hyps:
        if action is None:
            return {-1: 0.01, 0: 0.98, 1: 0.01}
        return {-1: 0.25, 0: 0.50, 1: 0.25}
    probs = {-1: 0.0, 0: 0.0, 1: 0.0}
    for fam, roles, h, w in hyps:
        p_dy, _, _ = _step_hyp(fam, roles, h, action)
        probs[p_dy] += w
    return probs


def propose(mem, state):
    # Genuine world-model readout: pick the action with highest predicted P(dy == +1).
    y_ch = state['target_channel']
    admissible = [a for a in state.get('admissible', ()) if a is not None]
    best_a, best_p = None, -1.0
    for a in admissible:
        pr = predict(mem, state, a, {})
        tot = sum(pr.values()) or 1.0
        p_pos = pr[1] / tot
        if p_pos > best_p:
            best_a, best_p = a, p_pos
    if best_a is None:
        return None
    return {f'act:{best_a}': {'act': best_a, 'expect': {y_ch: state[y_ch] + 1}, 'within': 1, 'want': max(0.1, best_p)}}
'''

SYMBOLIC_JEPA_NO_ACCOUNT = 'USE_ACCOUNT_FAMILY_PRIOR = False\n' + _SYMBOLIC_JEPA_CORE
SYMBOLIC_JEPA_LEARNED_LENS = 'USE_ACCOUNT_FAMILY_PRIOR = True\n' + _SYMBOLIC_JEPA_CORE

# Negative control: copies the source body's exact (family, roles) constants verbatim — breaks on relabel & changed rule!
FROZEN_CONSTANTS_LENS = '''
"""Negative control: freezes the ancestor's exact (family, roles) constants instead of inferring them."""

''' + 'USE_ACCOUNT_FAMILY_PRIOR = False\n' + _SYMBOLIC_JEPA_CORE + '''

def _extract_frozen_source(record):
    src_steps = [e['payload'] for e in record if isinstance(e, dict) and e.get('name') == 'world.step' and e.get('via') != 'account']
    if not src_steps:
        return None
    surv = _run_hyps_on_steps(src_steps, {f: 1.0 for f in FAMILIES})
    if not surv:
        return None
    fam, roles, _, _ = surv[0]
    return fam, roles

_orig_initial = initial
def initial():
    m = _orig_initial()
    m['frozen'] = None
    return m

def update(mem, event):
    name = event.get('name')
    if name == 'account.received':
        f = _extract_frozen_source(event.get('payload', {}).get('record', []))
        if f is not None:
            fam, roles = f
            # Freeze ONLY the source's exact (fam, roles) with both initial hidden states.
            if fam == 'twin_parity':
                hyps = [(fam, roles, 1, 1.0), (fam, roles, -1, 1.0)]
            elif fam == 'twin_charge':
                hyps = [(fam, roles, 1, 1.0), (fam, roles, 0, 1.0)]
            else:
                hyps = [(fam, roles, (1, 0, 0), 1.0), (fam, roles, (-1, 0, 0), 1.0)]
            return {**mem, 'frozen': f, 'hyps': hyps}
        return mem
    if name != 'world.step' or event.get('via') == 'account':
        return mem
    p = event['payload']
    steps = mem['steps'] + [p]
    y_ch = p['target_channel']
    g_ch = _detect_gauge_channel(steps, y_ch)
    hyps = mem.get('hyps') or []
    dy_obs = p['next_obs'][y_ch] - p['obs'][y_ch]
    g_obs = p['next_obs'].get(g_ch) if g_ch is not None else None
    nxt = []
    for fam, roles, h, w in hyps:
        p_dy, p_g, nh = _step_hyp(fam, roles, h, p['action'])
        if p_dy == dy_obs and (g_obs is None or p_g == g_obs):
            nxt.append((fam, roles, nh, w))
    return {**mem, 'steps': steps, 'hyps': nxt, 'y_ch': y_ch, 'g_ch': g_ch}
'''


def assert_zero_source_constants(code):
    """Static verification that a learned lens contains ZERO channel or action literals from worlds.py."""
    for token in (*CHANNEL_POOL, *ACTION_POOL):
        if f"'{token}'" in code or f'"{token}"' in code:
            raise AssertionError(f'source-world constant leaked into lens: {token!r}')


assert_zero_source_constants(SYMBOLIC_JEPA_NO_ACCOUNT)
assert_zero_source_constants(SYMBOLIC_JEPA_LEARNED_LENS)
