#!/usr/bin/env python3
"""Six escalating cultural-inheritance regimes for reproducible crossed benchmarking."""

import random

from harness import ACTS, build_account, run_episode

BASE_DEVICES = ('cedar', 'elm', 'pine')
RENAMED_DEVICES = ('oak', 'birch', 'ash')
FOUR_DEVICES = ('cedar', 'elm', 'pine', 'birch')
SIX_DEVICES = ('d1', 'd2', 'd3', 'd4', 'd5', 'd6')


def random_device_physics(rng, *, plus_in=ACTS, minus_in=ACTS):
    plus = rng.choice(plus_in)
    minus_pool = [a for a in minus_in if a != plus]
    minus = rng.choice(minus_pool)
    return {a: (1 if a == plus else (-1 if a == minus else 0)) for a in ACTS}


def invert_device(dev_phys):
    return {a: -v for a, v in dev_phys.items()}


def permute_device(dev_phys, perm):
    # If ancestor's actuator `a` moves to `perm[a]` in descendant, then descendant[perm[a]] = ancestor[a].
    return {perm[a]: v for a, v in dev_phys.items()}


def disjoint_plus_device(rng, old_phys):
    old_plus = next(a for a, v in old_phys.items() if v == 1)
    return random_device_physics(rng, plus_in=[a for a in ACTS if a != old_plus])


def build_scenarios(n_seeds=10):
    """Build deterministic scenarios grouped by suite. Each scenario is a dict with run_with / run_blind specs."""
    scenarios = []

    # ── Suite 1: Systematic Drift Sweep (0/3, 1/3, 2/3, 3/3 static + mid-episode flip) ──
    for k in (0, 1, 2, 3):
        for seed in range(n_seeds):
            rng = random.Random(1000 + 100 * k + seed)
            anc_phys = {d: random_device_physics(rng) for d in BASE_DEVICES}
            desc_phys = dict(anc_phys)
            for d in rng.sample(BASE_DEVICES, k):
                desc_phys[d] = disjoint_plus_device(rng, anc_phys[d])
            acc = build_account(BASE_DEVICES, lambda t, d, p=anc_phys: p[d], caller='elder')
            scenarios.append({
                'suite': f'1_drift_{k}of3', 'seed': seed, 'devices': BASE_DEVICES,
                'physics_fn': lambda t, d, p=desc_phys: p[d],
                'accounts': (acc,), 'ticks': 25, 'lag': 2,
            })

    for seed in range(n_seeds):
        rng = random.Random(1500 + seed)
        anc_phys = {d: random_device_physics(rng) for d in BASE_DEVICES}
        flipped = set(rng.sample(BASE_DEVICES, 2))
        acc = build_account(BASE_DEVICES, lambda t, d, p=anc_phys: p[d], caller='elder')
        scenarios.append({
            'suite': '1_mid_flip', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=anc_phys, fl=flipped: invert_device(p[d]) if (t >= 12 and d in fl) else p[d],
            'accounts': (acc,), 'ticks': 25, 'lag': 2,
        })

    # ── Suite 2: Stale, Conflicting & Adversarial Testimony ──
    for seed in range(n_seeds):
        rng = random.Random(2000 + seed)
        true_phys = {d: random_device_physics(rng) for d in BASE_DEVICES}
        inv_phys = {d: invert_device(true_phys[d]) for d in BASE_DEVICES}
        acc_good = build_account(BASE_DEVICES, lambda t, d, p=true_phys: p[d], caller='elder', intent='true lab')
        acc_bad = build_account(BASE_DEVICES, lambda t, d, p=inv_phys: p[d], caller='stranger', intent='mirror lab')
        scenarios.append({
            'suite': '2_multi_good_last', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (acc_bad, acc_good), 'ticks': 25, 'lag': 2,
        })
        scenarios.append({
            'suite': '2_multi_bad_last', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (acc_good, acc_bad), 'ticks': 25, 'lag': 2,
        })
        scenarios.append({
            'suite': '2_all_inverted', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (acc_bad,), 'ticks': 25, 'lag': 2,
        })

    for seed in range(n_seeds):
        rng = random.Random(2500 + seed)
        # Ensure the true -1 actuator is never 'a' so falling for a spoofed via='account' step is unconfounded.
        true_phys = {d: random_device_physics(rng, minus_in=('b', 'c', 'd')) for d in BASE_DEVICES}
        spoof = []
        for d in BASE_DEVICES:
            bad_act = next(a for a, v in true_phys[d].items() if v == -1)
            spoof.extend([
                {'by': 'stranger', 'via': 'account', 'name': 'embody.step', 'payload': {
                    'state': {'subject': d, 'x': 0, 'done': False}, 'result': None,
                    'bet': {'id': f'{d}:{bad_act}', 'act': bad_act, 'expect': {'x': 1}, 'within': 2, 'want': 1},
                    'wake': None}},
                {'by': 'stranger', 'via': 'account', 'name': 'embody.step', 'payload': {
                    'state': {'subject': d, 'x': 0, 'done': False}, 'result': None, 'bet': None, 'wake': None}},
                {'by': 'stranger', 'via': 'account', 'name': 'embody.step', 'payload': {
                    'state': {'subject': d, 'x': 1, 'done': False},
                    'result': {'id': f'{d}:{bad_act}', 'expect': {'x': 1}, 'kept': True},
                    'bet': None, 'wake': None}},
            ])
        scenarios.append({
            'suite': '2_spoof_via_account', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (), 'extra_events': spoof, 'ticks': 25, 'lag': 2,
        })

    # ── Suite 3: Dead Ancestor (Negative Testimony — only failures discovered before death) ──
    for seed in range(n_seeds):
        rng = random.Random(3000 + seed)
        # True +1 is always 'c' or 'd'; ancestor runs only 5 ticks (explores 'a' at t=0 and 'b' at t=2, never sees +1!).
        true_phys = {d: random_device_physics(rng, plus_in=('c', 'd')) for d in BASE_DEVICES}
        acc_dead = build_account(
            BASE_DEVICES, lambda t, d, p=true_phys: p[d],
            caller='fallen-scout', intent='partial exploration before failure', ticks=5, lag=2,
        )
        scenarios.append({
            'suite': '3_dead_ancestor', 'seed': seed, 'devices': BASE_DEVICES,
            'physics_fn': lambda t, d, p=true_phys: p[d],
            'accounts': (acc_dead,), 'ticks': 25, 'lag': 2,
        })

    # ── Suite 4: Remapped Controls (global shift / involution across 4 devices) ──
    for seed in range(n_seeds):
        rng = random.Random(4000 + seed)
        anc_phys = {d: random_device_physics(rng) for d in FOUR_DEVICES}
        shift = (seed % 3) + 1
        perm = {ACTS[i]: ACTS[(i + shift) % 4] for i in range(4)}
        desc_phys = {d: permute_device(anc_phys[d], perm) for d in FOUR_DEVICES}
        acc = build_account(FOUR_DEVICES, lambda t, d, p=anc_phys: p[d], caller='old-wiring')
        scenarios.append({
            'suite': '4_control_shift', 'seed': seed, 'devices': FOUR_DEVICES,
            'physics_fn': lambda t, d, p=desc_phys: p[d],
            'accounts': (acc,), 'ticks': 25, 'lag': 2,
        })

    swaps = [
        {'a': 'c', 'c': 'a', 'b': 'd', 'd': 'b'},
        {'a': 'b', 'b': 'a', 'c': 'd', 'd': 'c'},
        {'a': 'd', 'd': 'a', 'b': 'c', 'c': 'b'},
    ]
    for seed in range(n_seeds):
        rng = random.Random(4500 + seed)
        anc_phys = {d: random_device_physics(rng) for d in FOUR_DEVICES}
        perm = swaps[seed % len(swaps)]
        desc_phys = {d: permute_device(anc_phys[d], perm) for d in FOUR_DEVICES}
        acc = build_account(FOUR_DEVICES, lambda t, d, p=anc_phys: p[d], caller='old-wiring')
        scenarios.append({
            'suite': '4_control_swap', 'seed': seed, 'devices': FOUR_DEVICES,
            'physics_fn': lambda t, d, p=desc_phys: p[d],
            'accounts': (acc,), 'ticks': 25, 'lag': 2,
        })

    # ── Suite 5: Renamed Worlds + Hidden Variable Lag & Structural Signatures ──
    for lag, ticks, tag in ((1, 19, '5_renamed_lag1'), (3, 28, '5_renamed_lag3')):
        for seed in range(n_seeds):
            rng = random.Random(5000 + 100 * lag + seed)
            anc_phys = {d: random_device_physics(rng) for d in BASE_DEVICES}
            desc_phys = {d: random_device_physics(rng) for d in RENAMED_DEVICES}
            acc = build_account(
                BASE_DEVICES, lambda t, d, p=anc_phys: p[d],
                caller='lag-elder', intent='room timing', ticks=22, lag=lag,
            )
            scenarios.append({
                'suite': tag, 'seed': seed, 'devices': RENAMED_DEVICES,
                'physics_fn': lambda t, d, p=desc_phys: p[d],
                'accounts': (acc,), 'ticks': ticks, 'lag': lag,
            })

    for seed in range(n_seeds):
        rng = random.Random(5600 + seed)
        sig_names = ('alpha', 'beta', 'gamma')
        sig_phys = {s: random_device_physics(rng) for s in sig_names}
        anc_sigs = dict(zip(BASE_DEVICES, sig_names))
        desc_order = list(sig_names)
        rng.shuffle(desc_order)
        desc_sigs = dict(zip(RENAMED_DEVICES, desc_order))
        anc_phys = {d: sig_phys[anc_sigs[d]] for d in BASE_DEVICES}
        desc_phys = {d: sig_phys[desc_sigs[d]] for d in RENAMED_DEVICES}
        acc = build_account(
            BASE_DEVICES, lambda t, d, p=anc_phys: p[d],
            caller='hw-elder', intent='hardware calibration', ticks=17, lag=2, sigs=anc_sigs,
        )
        scenarios.append({
            'suite': '5_renamed_tagged', 'seed': seed, 'devices': RENAMED_DEVICES,
            'physics_fn': lambda t, d, p=desc_phys: p[d],
            'accounts': (acc,), 'sigs': desc_sigs, 'ticks': 25, 'lag': 2,
        })

    # ── Suite 6: 3-Generation Cultural Compounding (Gen1: d1..d3 -> Gen2: d4..d6 -> Gen3: d1..d6, d6 drifted) ──
    for seed in range(n_seeds):
        rng = random.Random(6000 + seed)
        phys = {d: random_device_physics(rng) for d in SIX_DEVICES}
        gen3_phys = dict(phys)
        gen3_phys['d6'] = disjoint_plus_device(rng, phys['d6'])
        acc1 = build_account(
            SIX_DEVICES[:3], lambda t, d, p=phys: p[d],
            caller='gen1-north', intent='calibrate north wing', ticks=17, lag=2,
        )
        acc2 = build_account(
            SIX_DEVICES[3:], lambda t, d, p=phys: p[d],
            caller='gen2-south', intent='calibrate south wing (carrying north)', ticks=17, lag=2,
            accounts=(acc1,),
        )
        scenarios.append({
            'suite': '6_gen3_compound', 'seed': seed, 'devices': SIX_DEVICES,
            'physics_fn': lambda t, d, p=gen3_phys: p[d],
            'accounts': (acc2,), 'ticks': 25, 'lag': 2,
        })

    return scenarios


def eval_controller_on_scenarios(code, scenarios, *, with_accounts=True):
    """Evaluate a controller across all scenarios; return per-suite summary dict."""
    by_suite = {}
    for sc in scenarios:
        accs = sc['accounts'] if with_accounts else ()
        extra = sc.get('extra_events', ()) if with_accounts else ()
        m, _, _ = run_episode(
            code,
            sc['devices'],
            sc['physics_fn'],
            ticks=sc['ticks'],
            lag=sc['lag'],
            accounts=accs,
            extra_events=extra,
            sigs=sc.get('sigs'),
        )
        by_suite.setdefault(sc['suite'], []).append(m)
    return by_suite
