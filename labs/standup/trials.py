"""Paired counterfactuals at the K1 -> K2 transition of a single supine kip-up."""
import argparse
import copy
import hashlib
import json
import math
import multiprocessing as mp
import sys
import time
from pathlib import Path

import numpy as np
from physics import HZ, Rig
from swing import features

# The first direct launch uses 320 ms. Residuals only change the second swing.
DURATIONS = (320, 300, 340, 280, 260, 240)
TEACHER = ['prim_spec', 'prim_interp', 'prim_balance_reflex', 'rung_kip_up', 'rung_balance']
ARMS = ('teacher', 'clone', 'fixed', 'residual', 'jepa', 'refined', 'distilled')
BASE = {'pilot': 100, 'train': 100000, 'dev': 200000, 'test': 300000}


def strict(z, up, support):
    left, right, other = support
    return z >= .65 and up >= .85 and min(left, right) >= 20 and left + right >= 150 and other < 5


def sense(r, ready):
    import prim_spec
    b, support = r.observe()
    state = {'body': b, 'motors': {'q': r.data.qpos[r.qa].round(4).tolist()}}
    d = state['derived'] = prim_spec.compute_derived(state)
    ready = ready + 1 if (d['upright'] > .58 and d['z'] > .28 and d['min_fn'] > 35 and d['sum_fn'] > 120) else 0
    d['squat_ready'] = ready >= 15
    return state, ready, support


def valid(r):
    d, i = r.data, r.bv
    return (not d.warning.number.any() and np.isfinite(d.qpos).all() and np.isfinite(d.qvel).all()
            and np.isfinite(d.qacc).all() and abs(d.qvel[i:i+3]).max() <= 12
            and abs(d.qvel[i+3:i+6]).max() <= 35 and abs(d.qpos[r.qa]).max() <= 2 * math.pi
            and -.2 <= d.qpos[r.bq+2] <= 2.2)


def start(r, seed):
    """Common setup through K1, followed by exact physics and controller copies."""
    from rung_kip_up import KipUpRung
    rng = np.random.default_rng(seed)
    yaw, friction, strength = rng.uniform(-.78, .78), rng.uniform(.83, 1.17), rng.uniform(.94, 1.)
    offsets = np.zeros(43)
    offsets[[1, 3, 7, 9, 15, 16, 22, 23]] = rng.uniform(-.045, .045, 8)
    push = float(rng.uniform(-22, 22))
    if seed == BASE['pilot']:
        yaw, friction, strength, offsets, push = 0., 1., 1., None, 0.
    r.reset(yaw, friction, strength, offsets)
    kip = KipUpRung(robot, lib)
    zero = np.zeros(43)
    for _ in range(100):
        r.step(zero, zero, zero)
    q = r.data.qpos[r.qa].round(4).tolist()
    ready = 0
    for i in range(2000):
        if not valid(r):
            raise ValueError(f'invalid start {seed} at step {i}')
        s, ready, _ = sense(r, ready)
        if kip.stage == 'K2':
            return kip, q, ready, features(s), push, i + 1
        act = kip.propose(s, q)['kip_up']['act']
        q = act['q']
        kip.on_handoff('kip_up', q, s)
        r.step(q, act['kp'], act['kd'])
    raise ValueError(f'seed {seed}: cannot reach K2')


def launch(r, prefix, duration, hold, clone=None, rise_rate=1., residual=None):
    from rung_balance import BalanceRung
    kip, q, ready, _, push, prefix_ticks = copy.deepcopy(prefix)
    kip.K2_DITHERS = (duration / 1000.,)
    balance = BalanceRung(robot)
    rise, stood, invalid = False, False, False
    streak = best = 0
    first = fall = None
    future = []
    demo = []
    peak = 0.
    # No retries. Only clean, continuous support counts. A push lasts 60 ms.
    for tick in range(4 * HZ + hold):
        s, ready, support = sense(r, ready)
        d = s['derived']
        if tick in (120, 230, 425):
            future.append(features(s))
        peak = max(peak, d['z'])
        streak = streak + 1 if strict(d['z'], d['upright'], support) else 0
        best = max(best, streak)
        if streak >= hold:
            first = (prefix_ticks + tick - hold + 1) / HZ
            break
        if d['z'] >= .65 and d['upright'] >= .85:
            stood = True
        if stood and (d['z'] < .45 or d['upright'] < .45):
            fall = tick
            break
        if tick > 950 and d['z'] < .25 and d['upright'] < .4:
            break
        rise = rise or d['squat_ready']
        if rise:
            options = balance.propose(s, q)
            if not options:
                break
            chosen = 'balance_stand' if 'balance_stand' in options else 'squat_rise'
            act = options[chosen]['act']
            q = act['q']
            if residual is not None:
                q = residual(s, q, balance.squat_s)
            previous = balance.squat_s
            advancing = chosen == balance.active == 'squat_rise'
            balance.on_handoff(chosen, q, s)
            if advancing and rise_rate != 1.:
                balance.squat_s = min(1., previous + rise_rate * (balance.squat_s - previous))
            kp, kd = act['kp'], act['kd']
        else:
            if clone is not None and kip.stage == 'K2':
                q = clone(kip.stage_t / kip.K2_DITHERS[0]).tolist()
                kp, kd = robot.kp_kf, robot.kd_kf
                if kip.stage_t >= kip.K2_DITHERS[0]:
                    kip._advance_stage('K3', q)
            else:
                q, kp, kd = kip._eval_active(s, q)
            kip.on_handoff('kip_up', q, s)
        if tick in (170, 200):
            r.data.xfrc_applied[r.pelvis, 0] = push if tick == 170 else 0.
        applied = r.step(q, kp, kd)
        if duration == 320 and tick <= 160 and policy is None:
            demo.append(applied.tolist())
        if not valid(r):
            invalid = True
            break
    return dict(duration=duration, success=first is not None, first_s=first, strict_s=best/HZ,
                fallen=fall is not None, invalid=invalid, squat=rise, peak_z=round(peak, 3), future=future,
                **({'demo': demo} if demo else {}))


def run(seed):
    r = rig
    begin = time.monotonic()
    prefix = start(r, seed)
    x = prefix[3]
    original = r.data
    results = {}
    choices = [(str(t), t) for t in durations]
    if policy is not None:
        choices = [('teacher', 320), ('clone', 320)]
        choices.extend((name, policy.choose(name, x)) for name in ARMS[2:-1])
        choices.append(('distilled', policy.choose('refined', x)))
    # Same saved state + same command sequence = one trajectory, not independent evidence.
    by_duration = {}
    try:
        for name, duration in choices:
            cloned = name in ('clone', 'distilled')
            key = (cloned, duration)
            if key not in by_duration:
                r.data = copy.copy(original)
                rec = launch(r, prefix, duration, hold_ticks, policy.clone if cloned else None)
                if policy is not None:
                    del rec['future']
                by_duration[key] = rec
            results[name] = by_duration[key]
    finally:
        r.data = original
    return {'seed': seed, 'x': x, 'results': results, 'seconds': round(time.monotonic() - begin, 3)}


def main():
    global rig, robot, lib, durations, hold_ticks, policy
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('rig', type=Path)
    p.add_argument('teacher', type=Path, help='trusted, frozen r034 controller directory')
    p.add_argument('out', type=Path)
    p.add_argument('--split', choices=BASE, default='pilot')
    p.add_argument('-n', type=int, default=8)
    p.add_argument('-j', type=int, default=4)
    p.add_argument('--hold', type=int, default=1, help='required consecutive seconds')
    p.add_argument('--policy', type=Path)
    p.add_argument('--durations', type=int, nargs='+', default=DURATIONS)
    args = p.parse_args()
    if not (1 <= args.n <= 10000 and args.hold >= 1 and args.j >= 1):
        p.error('invalid sample count, hold or workers')
    if args.split == 'test' and (not args.policy or args.hold < 5):
        p.error('test requires a frozen policy and at least a 5 s hold')
    if len(set(args.durations)) != len(args.durations) or not all(200 <= t <= 400 and t % 2 == 0 for t in args.durations):
        p.error('use distinct even millisecond durations from 200 to 400')
    durations, hold_ticks, policy = args.durations, args.hold * HZ, None
    sys.path.insert(1, str(args.teacher.resolve()))
    import prim_spec
    from prim_interp import build_floor_library
    prim_spec.load_spec = lambda: json.loads((args.rig / 'spec.json').read_text())
    robot = prim_spec.RobotModel()
    lib = build_floor_library(robot)
    rig = Rig(args.rig)
    if args.policy:
        from policy import Policy
        policy = Policy(args.policy)
        if 'refined_actions' not in policy.weights:
            p.error('run fit.py with --extra before the paired evaluation')
    hashes = {f: hashlib.sha256((args.teacher / (f + '.py')).read_bytes()).hexdigest() for f in TEACHER}
    if policy is not None:
        durations = policy.weights['refined_actions'].tolist()
        if not all(200 <= t <= 400 and t % 2 == 0 for t in durations):
            p.error('policy produced an invalid duration grid')
    meta = {
        'split': args.split, 'n': args.n, 'hold': args.hold, 'teacher': hashes,
        'sources': json.loads((args.rig / 'sources.json').read_text()), 'durations': list(durations),
        'policy': hashlib.sha256(args.policy.read_bytes()).hexdigest() if args.policy else None,
    }
    if policy is not None and json.loads(str(policy.weights['teacher'])) != hashes:
        p.error('policy was trained with a different teacher')
    begin = time.monotonic()
    with args.out.open('x') as f, mp.get_context('fork').Pool(args.j) as pool:
        print(json.dumps(meta), file=f, flush=True)
        for i, rec in enumerate(pool.imap(run, range(BASE[args.split], BASE[args.split] + args.n))):
            print(json.dumps(rec, allow_nan=False), file=f, flush=True)
            print(i+1, rec['seed'], {k: r['strict_s'] if not r['invalid'] else 'INVALID'
                                     for k, r in rec['results'].items()}, round(time.monotonic()-begin, 2), flush=True)


if __name__ == '__main__':
    main()
