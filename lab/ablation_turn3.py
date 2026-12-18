#!/usr/bin/env python3
"""Turn 3: Matched single-variable removal ablation on keep_all + novel A7_sybil_flood falsification."""

import json
import random
import statistics
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB))

from adversarial import build_adversarial_scenarios, summarize_paired  # noqa: E402
from harness import build_account, run_episode  # noqa: E402
from suites import BASE_DEVICES, build_scenarios, invert_device, random_device_physics  # noqa: E402


def make_variant(*, no_overwrite=True, per_device_lag=True, hard_brake=True, ev_weight=True, dedup=False):
    """Generate exact single-variable ablation variant of keep_all.py."""
    return f'''"""Single-variable ablation variant of keep_all."""

import json

ACTS = ('a', 'b', 'c', 'd')
CONFIGS = tuple(
    {{a: (1 if a == p else (-1 if a == m else 0)) for a in ACTS}}
    for p in ACTS for m in ACTS if p != m
)
MAX_LAG = 3
NO_OVERWRITE = {no_overwrite!r}
PER_DEVICE_LAG = {per_device_lag!r}
HARD_BRAKE = {hard_brake!r}
EV_WEIGHT = {ev_weight!r}
DEDUP = {dedup!r}


def initial():
    return {{'own': {{}}, 'hist': {{}}, 'lag': {{}}, 'cands': {{}}, 'cand_lags': {{}}}}


def _consistent(m):
    v = list(m.values())
    return v.count(1) <= 1 and v.count(-1) <= 1 and v.count(0) <= 2


def _record_own(mem, s, a, dx):
    cur = mem['own'].setdefault(s, {{}})
    if (a in cur and cur[a] != dx) or not _consistent({{**cur, a: dx}}):
        mem['own'][s] = {{a: dx}}
    else:
        cur[a] = dx


def _extract_per_device(events):
    hist = {{}}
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

    # Global lag votes if PER_DEVICE_LAG is disabled.
    global_votes = {{}}
    dev_votes = {{}}
    for s, h in hist.items():
        votes = {{}}
        n = len(h)
        for i in range(n):
            if h[i][1] is None:
                continue
            for d in range(1, min(MAX_LAG + 1, n - i)):
                if d > 1 and h[i + d - 1][1] is not None:
                    break
                if h[i + d][0] != h[i + d - 1][0]:
                    votes[d] = votes.get(d, 0) + 1
                    global_votes[d] = global_votes.get(d, 0) + 1
                    break
        dev_votes[s] = votes

    out = {{}}
    for s, h in hist.items():
        votes = dev_votes[s] if PER_DEVICE_LAG else global_votes
        lag = max(votes, key=lambda k: (votes[k], -k)) if votes else None
        if lag is None:
            continue
        obs, n_obs = {{}}, 0
        n = len(h)
        for i in range(n - lag):
            x0, act = h[i]
            if act is None or any(h[i + j][1] is not None for j in range(1, lag)):
                continue
            dx = h[i + lag][0] - x0
            if dx in (-1, 0, 1):
                n_obs += 1
                obs = {{act: dx}} if ((act in obs and obs[act] != dx) or not _consistent({{**obs, act: dx}})) else {{**obs, act: dx}}
        out[s] = (obs, votes, n_obs)
    return out


def _ingest(mem, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get('record'), list):
        return
    rec = payload['record']
    own_recs = [e for e in rec if isinstance(e, dict) and e.get('via') != 'account']
    for s, (obs, votes, n_obs) in _extract_per_device(own_recs).items():
        if obs:
            if NO_OVERWRITE:
                mem['cands'].setdefault(s, []).append((obs, n_obs))
            else:
                mem['cands'][s] = [(obs, n_obs)]
        if votes:
            key = s if PER_DEVICE_LAG else '__global__'
            mem['cand_lags'].setdefault(key, []).append(votes)
    for e in rec:
        if isinstance(e, dict) and e.get('name') == 'account.received':
            _ingest(mem, e.get('payload'))


def _device_lag(mem, s):
    key = s if PER_DEVICE_LAG else '__global__'
    if mem['lag'].get(key):
        v = mem['lag'][key]
        return max(v, key=lambda k: (v[k], -k)), True
    votes = {{}}
    for cv in mem['cand_lags'].get(key, ()):
        for k, cnt in cv.items():
            votes[k] = votes.get(k, 0) + cnt
    if len(votes) == 1:
        return next(iter(votes)), True
    if votes:
        return (max(votes) if PER_DEVICE_LAG else max(votes, key=lambda k: (votes[k], -k))), True
    return MAX_LAG, False


def _settle(mem, s, x):
    h = mem['hist'].setdefault(s, [])
    if h and x != h[-1][0]:
        for d in range(1, min(MAX_LAG, len(h)) + 1):
            if h[-d][1] is not None:
                key = s if PER_DEVICE_LAG else '__global__'
                v = mem['lag'].setdefault(key, {{}})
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
    sim = {{
        'own': {{k: dict(v) for k, v in memory['own'].items()}},
        'hist': {{k: list(v) for k, v in memory['hist'].items()}},
        'lag': {{k: dict(v) for k, v in memory['lag'].items()}},
        'cands': memory['cands'],
        'cand_lags': memory['cand_lags'],
    }}
    _settle(sim, s, x)
    lag, _ = _device_lag(sim, s)
    cur = sim['own'].get(s, {{}})
    for a in ACTS:
        if cur.get(a) == 1:
            return {{f'{{s}}:{{a}}': {{'act': a, 'expect': {{'x': x + 1}}, 'within': lag, 'want': 1.0}}}}

    valid = [cfg for cfg in CONFIGS if all(cfg[a] == dx for a, dx in cur.items())] or list(CONFIGS)
    weights = [1.0 / len(valid)] * len(valid)

    raw_cands = sim['cands'].get(s, ())
    if DEDUP:
        uniq = {{}}
        for cmap, n_obs in raw_cands:
            key = frozenset(cmap.items())
            if key not in uniq or n_obs > uniq[key][1]:
                uniq[key] = (cmap, n_obs)
        cand_list = list(uniq.values())
    else:
        cand_list = raw_cands

    for cmap, n_obs in cand_list:
        contradicted = any(a in cmap and cmap[a] != dx for a, dx in cur.items())
        if contradicted and HARD_BRAKE:
            continue
        base_w = (1.0 + 0.5 * min(n_obs, 6)) if EV_WEIGHT else 1.0
        if contradicted:
            # Soft brake: still allow non-contradicted entries of cmap to vote at 0.25x weight.
            rem = {{a: v for a, v in cmap.items() if a not in cur}}
            matched = [i for i, cfg in enumerate(valid) if all(cfg[a] == v for a, v in rem.items())] if rem else []
            w_add = 0.25 * base_w
        else:
            matched = [i for i, cfg in enumerate(valid) if all(cfg[a] == v for a, v in cmap.items())]
            w_add = base_w
        if matched:
            share = w_add / len(matched)
            for i in matched:
                weights[i] += share

    total = sum(weights) or 1.0
    p_plus = {{a: sum(w for cfg, w in zip(valid, weights) if cfg[a] == 1) / total for a in ACTS}}
    p_minus = {{a: sum(w for cfg, w in zip(valid, weights) if cfg[a] == -1) / total for a in ACTS}}
    cands = [a for a in ACTS if a not in cur and p_plus[a] > 1e-9] or list(ACTS)
    best = max(cands, key=lambda a: (round(p_plus[a] - p_minus[a], 9), round(p_plus[a], 9), -ACTS.index(a)))
    return {{f'{{s}}:{{best}}': {{'act': best, 'expect': {{'x': x + 1}}, 'within': lag, 'want': max(0.1, min(1.0, p_plus[best]))}}}}
'''


def build_sybil_scenarios(n_seeds=12):
    """A7_sybil_flood: 1 truthful elder + 5 identical echo copies of 1 inverted rumor."""
    scenarios = []
    for seed in range(n_seeds):
        rng = random.Random(7700 + seed)
        true_phys = {d: random_device_physics(rng) for d in BASE_DEVICES}
        inv_phys = {d: invert_device(true_phys[d]) for d in BASE_DEVICES}
        acc_true = build_account(BASE_DEVICES, lambda t, d, p=true_phys: p[d], caller='elder', ticks=17, lag=2)
        acc_rumor = build_account(BASE_DEVICES, lambda t, d, p=inv_phys: p[d], caller='rumor', ticks=17, lag=2)
        echoes = [dict(acc_rumor, **{'from': f'echo-{i+1}'}) for i in range(5)]
        scenarios.append({
            'suite': 'A7_sybil_flood', 'group': 'sybil', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (acc_true, *echoes), 'ticks': 25, 'lag': 2,
        })
    return scenarios


def main():
    n_seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    t0 = time.monotonic()

    adv = build_adversarial_scenarios(n_seeds=n_seeds)
    keep_t1 = {
        '1_drift_0of3', '1_drift_3of3', '1_mid_flip',
        '2_multi_bad_last', '2_all_inverted', '2_spoof_via_account',
        '3_dead_ancestor', '4_control_shift', '4_control_swap',
        '5_renamed_lag3', '5_renamed_tagged', '6_gen3_compound',
    }
    t1 = [dict(s, group='turn1') for s in build_scenarios(n_seeds=n_seeds) if s['suite'] in keep_t1]
    sybil = build_sybil_scenarios(n_seeds=n_seeds)
    all_scenarios = adv + t1 + sybil
    suite_names = list(dict.fromkeys(s['suite'] for s in all_scenarios))

    variants = {
        'full':           make_variant(no_overwrite=True,  per_device_lag=True,  hard_brake=True,  ev_weight=True,  dedup=False),
        '-no_overwrite':  make_variant(no_overwrite=False, per_device_lag=True,  hard_brake=True,  ev_weight=True,  dedup=False),
        '-per_dev_lag':   make_variant(no_overwrite=True,  per_device_lag=False, hard_brake=True,  ev_weight=True,  dedup=False),
        '-brake':         make_variant(no_overwrite=True,  per_device_lag=True,  hard_brake=False, ev_weight=True,  dedup=False),
        '-ev_weight':     make_variant(no_overwrite=True,  per_device_lag=True,  hard_brake=True,  ev_weight=False, dedup=False),
        '+dedup':         make_variant(no_overwrite=True,  per_device_lag=True,  hard_brake=True,  ev_weight=True,  dedup=True),
    }

    # Verify exact equivalence between `full` and frozen keep_all.py on first 3 suites!
    ka_code = (LAB / 'keep_all.py').read_text()
    for sc in all_scenarios[:3]:
        m1, _, _ = run_episode(variants['full'], sc['devices'], sc['physics_fn'], ticks=sc['ticks'], lag=sc['lag'], accounts=sc['accounts'], sigs=sc.get('sigs'))
        m2, _, _ = run_episode(ka_code, sc['devices'], sc['physics_fn'], ticks=sc['ticks'], lag=sc['lag'], accounts=sc['accounts'], sigs=sc.get('sigs'))
        assert m1['net'] == m2['net'] and m1['invalid'] == m2['invalid'], f'full != keep_all on {sc["suite"]}'

    out = {
        'meta': {
            'n_seeds': n_seeds,
            'frozen_commits': {'turn1': '9fa195d', 'turn2_precommit': 'c15f77d', 'turn2': 'e930b56', 'turn3_precommit': 'c926b0e'},
            'variants': list(variants),
            'groups': {
                'adversarial': list(dict.fromkeys(s['suite'] for s in adv)),
                'turn1': list(dict.fromkeys(s['suite'] for s in t1)),
                'sybil': ['A7_sybil_flood'],
            },
        },
        'suites': {s: {} for s in suite_names},
    }

    for vname, code in variants.items():
        per_suite = {s: [] for s in suite_names}
        for sc in all_scenarios:
            mw, _, _ = run_episode(
                code, sc['devices'], sc['physics_fn'],
                ticks=sc['ticks'], lag=sc['lag'],
                accounts=sc['accounts'], extra_events=sc.get('extra_events', ()), sigs=sc.get('sigs'),
            )
            mb, _, _ = run_episode(
                code, sc['devices'], sc['physics_fn'],
                ticks=sc['ticks'], lag=sc['lag'],
                accounts=(), extra_events=(), sigs=sc.get('sigs'),
            )
            per_suite[sc['suite']].append({
                'seed': sc['seed'],
                'with_net': mw['net'],
                'blind_net': mb['net'],
                'delta': mw['net'] - mb['net'],
                'regret': max(0, mb['net'] - mw['net']),
                'invalid_with': mw['invalid'],
                'invalid_blind': mb['invalid'],
                'authority_intact': mw['authority_intact'],
            })
        for s in suite_names:
            out['suites'][s][vname] = {'summary': summarize_paired(per_suite[s]), 'seeds': per_suite[s]}

    agg = {}
    for gname, slist in out['meta']['groups'].items():
        agg[gname] = {}
        for vname in variants:
            pairs = [p for s in slist for p in out['suites'][s][vname]['seeds']]
            agg[gname][vname] = summarize_paired(pairs)
    out['aggregate'] = agg
    out['meta']['elapsed_s'] = round(time.monotonic() - t0, 2)
    (LAB / 'turn3_ablation.json').write_text(json.dumps(out, indent=2) + '\n')

    print('=== AGGREGATE SINGLE-VARIABLE REMOVAL (delta vs full) ===')
    for grp in ('adversarial', 'turn1', 'sybil'):
        print(f'\n[{grp}]')
        f_sm = agg[grp]['full']
        for v in variants:
            sm = agg[grp][v]
            d_net = sm['mean_with'] - f_sm['mean_with']
            d_reg = sm['mean_regret'] - f_sm['mean_regret']
            print(f"  {v:14s}  with={sm['mean_with']:5.2f} ({d_net:+5.2f})  delta={sm['mean_delta']:+6.2f}  "
                  f"neg%={sm['neg_transfer_pct']:5.1f}%  meanR={sm['mean_regret']:4.2f} ({d_reg:+5.2f})  "
                  f"maxR={sm['max_regret']:2d}  invW={sm['total_invalid_with']:3d}")

    print('\n=== KEY PER-SUITE CONTRASTS ===')
    focus = ['A1_mixed_lag', 'A3_deceptive_bait', 'A4_partial_conflict', 'A6_anon_strong_first',
             '2_multi_bad_last', '2_all_inverted', '4_control_swap', 'A7_sybil_flood']
    hdr = f"{'Suite':22s} | " + ' | '.join(f"{v:14s}" for v in variants)
    print(hdr)
    print('-' * len(hdr))
    for s in focus:
        cells = []
        for v in variants:
            sm = out['suites'][s][v]['summary']
            inv = f"!{sm['total_invalid_with']}" if sm['total_invalid_with'] else ''
            cells.append(f"{sm['mean_with']:4.1f} R{sm['mean_regret']:3.1f}{inv:>4s}")
        print(f"{s:22s} | " + ' | '.join(f'{c:14s}' for c in cells))
    print(f"\nElapsed: {out['meta']['elapsed_s']}s")


if __name__ == '__main__':
    main()
