"""Offline recovery campaign: Self owns intents and work receipts, Embody chooses and settles."""
import argparse
import fcntl
import hashlib
import json
import multiprocessing as mp
import random
import subprocess
from itertools import pairwise
from pathlib import Path

import floor
import recovery as rec
from league import write
from workshop import Workshop, event

from embody import Loop


def first_pool(pose):
    old = rec.champions.get(pose, list(floor.FAST))
    plans = [rec.template('original', floor.TEACHER), rec.template('original', old),
             rec.template('original', floor.FAST, 'jepa')]
    for style in ('roll', 'mirror', 'tuck_roll', 'ball_shove', 'fast_side_shove'):
        p = rec.template(style, old, 'jepa' if style in ('roll', 'mirror') else 'fixed')
        if style in ('ball_shove', 'fast_side_shove'):
            p['escape'] = 430
        plans.append(p)
    return plans


def starts(pose, split, count, seed):
    if pose != 'trap':
        return [(seed+i, 0) for i in range(count)]
    # Split by the entire original fall, not by frame. Sample different falls in turn.
    groups = {}
    rng = random.Random(seed)
    for k, case in rec.cases.items():
        if case['split'] == split:
            groups.setdefault(case['fall'], []).append(k)
    for bucket in groups.values():
        rng.shuffle(bucket)
    selected = []
    while any(groups.values()) and len(selected) < count:
        for bucket in groups.values():
            if bucket and len(selected) < count:
                selected.append((seed+len(selected), bucket.pop()))
    if not selected:
        raise ValueError('missing fixture evidence')
    return selected


def utility(r):
    if r['invalid']:
        return -1.
    if r['success']:
        return 1. + .25 * (1 - r['first_s']/12)
    if any(e['event'] == 'launch' for e in r['events']):
        return .12
    return 0.


def summary(rows, circuit=False):
    n = len(rows)
    return {
        'n': n, 'success': sum(r['success'] for r in rows), 'invalid': sum(r['invalid'] for r in rows),
        'launched': sum(any(e['event'] == 'launch' for e in r['events']) for r in rows),
        'upright': sum(r['first_s'] is not None for r in rows),
        'cost_s': round(sum((r['seconds'] if circuit else r['first_s']) if r['success'] else
                            (90 if circuit else 15) for r in rows) / n, 4),
        'fitness': round(sum(utility(r) for r in rows) / n, 5),
    }


def verify(row):
    events = row['events']
    if events[0]['event'] != 'start' or events[-1]['event'] not in ('end', 'invalid'):
        raise ValueError('incomplete drill')
    if any(a['tick'] > b['tick'] for a, b in pairwise(events)):
        raise ValueError('clock reversal')
    if row['trace']:
        ticks = [e['tick'] for e in events if e['event'] == 'body']
        if ticks != list(range(125, events[-1]['tick'] + (0 if row['invalid'] else 1), 125)):
            raise ValueError('missing body samples')
    ledger = Loop()
    seen = set()
    for e in events:
        if not e['event'].startswith('embody.'):
            continue
        step = e['payload']
        subject = step['state']['subject']
        if step['bet']:
            if subject in seen:
                raise ValueError('overwritten attempt')
            seen.add(subject)
        if step['result']:
            seen.remove(subject)
        ledger.replay([json.dumps(event(e['event'], step))])
    if seen or ledger.pending or ledger.score['circuit'][0] - 1 != int(row['success'] and row['arrivals'] == 3):
        raise ValueError('unsettled drill or contradictory mission')


def worker(pair):
    key, job = pair
    row = rec.run(job)
    verify(row)
    return key, row


def batch(root, pool, act, starts_list, options, hold, stress, circuit=False, mine=False, forks=None):
    folder = root / 'trials' / act['job']
    folder.mkdir(parents=True, exist_ok=True)
    args = {'hold': hold, 'stress': stress, 'circuit': circuit, 'seconds': 60 if mine else 80 if circuit else 13,
            'pose': act['pose'], 'audit': circuit, 'mine': mine}
    forks = forks or {}
    spec = {'starts': starts_list, 'options': options, 'forks': forks, **args}
    file = folder / 'plan.json'
    if file.exists() and json.loads(file.read_text()) != json.loads(json.dumps(spec)):
        raise ValueError('refusing to mix trial plans')
    write(file, spec)
    jobs = [(f'{seed}-{name}', {**args, 'seed': seed, 'trap': trap, 'fork': forks.get(seed), **policy})
            for seed, trap in starts_list for name, policy in options.items()]
    todo = [(key, job) for key, job in jobs if not (folder / (key + '.json')).exists()]
    for i, (key, row) in enumerate(pool.imap_unordered(worker, todo), len(jobs)-len(todo)+1):
        write(folder / (key + '.json'), row)
        write(root / 'status.json', {**act, 'completed': i, 'total': len(jobs)})
    digest = hashlib.sha256(file.read_bytes())
    result = {name: [] for name in options}
    for key, job in jobs:
        raw = (folder / (key + '.json')).read_bytes()
        digest.update(raw)
        row = json.loads(raw)
        if (row['seed'], row['pose'], row['trap']) != (job['seed'], job['pose'], job['trap']):
            raise ValueError('changed start')
        verify(row)
        result[key.split('-', 1)[1]].append(row)
    if circuit:
        # Determinism check on an independent copy; never rewind the evaluated body.
        key, replay = pool.apply(worker, (jobs[0],))
        recorded = result[key.split('-', 1)[1]][0]
        if json.loads(json.dumps(replay, allow_nan=False)) != recorded:
            raise ValueError(f"physical replay diverged: {recorded['trace']} vs {replay['trace']}")
    return result, digest.hexdigest()


def singles(plans):
    return {str(i): {'plans': [p]} for i, p in enumerate(plans)}


def breed(root, act, generation, seed):
    p = act['pose']
    if not generation:
        return first_pool(p)
    old = json.loads((root / 'trials' / f'evo{generation-1:02}-{p}' / 'out.json').read_text())
    rng = random.Random(seed)
    elite = old['plans'][:3]
    sigma = .6 if old['stalled'] or act['focus'] else .24
    if old['stalled']:
        elite[-1] = rng.choice(first_pool(p)[3:])
    return elite + [rec.mutate(rng, rng.choice(elite), rng.choice(elite), sigma) for _ in range(5)]


def execute(root, pool, args, act, kind, generation, seed):
    pose = act['pose']
    folder = root / 'trials' / act['job']
    folder.mkdir(parents=True, exist_ok=True)
    if kind == 'evolve':
        plans = breed(root, act, generation, seed)
        cases = starts(pose, 'train', args.width + (4 if act['focus'] else 0), seed)
        forks = {}
        if generation >= 5:
            parent = generation // 5 * 5 - 1
            saved = json.loads((root / 'trials' / f'circuit{parent:02}-{pose}' / 'out.json').read_text())['forks']
            rng = random.Random(seed)
            for i, snap in enumerate(rng.sample(saved, min(len(saved), max(1, args.width//4)))):
                forks[seed+500+i] = snap
                cases.append((seed+500+i, 0))
        rows, digest = batch(root, pool, act, cases, singles(plans), 1, min(55, 12 + generation*2), forks=forks)
        board = {k: summary(v) for k, v in rows.items()}
        order = sorted(board, key=lambda k: -board[k]['fitness'])
        best = board[order[0]]
        ok = best['success'] >= .5 * len(cases) and not best['invalid']
        write(folder / 'out.json', {'plans': [plans[int(k)] for k in order], 'stats': board, 'stalled': not ok})
        return ok, {'best': best, 'rehearsals': len(forks), 'sha256': digest}
    prev = root / 'trials'
    if kind == 'circuit':
        plans = json.loads((prev / f'evo{generation:02}-{pose}/out.json').read_text())['plans'][:4]
        pairs = starts(pose, 'train', min(args.width, 4), seed)
        rows, digest = batch(root, pool, act, pairs, {'relay': {'plans': plans}}, 2, 40, circuit=True, mine=True)
        board = summary(rows['relay'], True)
        saved = [{**snap, 'source': act['job'], 'seed': r['seed']} for r in rows['relay'] for snap in r['forks']]
        write(folder / 'out.json', {'stats': board, 'forks': saved})
        return board['success'] == len(pairs), {'circuit': board, 'new_states': len(saved), 'sha256': digest}
    if kind == 'learn':
        plans = json.loads((prev / f'evo{args.generations-1:02}-{pose}/out.json').read_text())['plans'][:5]
        plans.append(rec.template('original', floor.TEACHER))
        paired = starts(pose, 'train', args.train, seed)
        rows, digest = batch(root, pool, act, paired, singles(plans), 1, 45)
        groups = [[{'x': r['x'], 'future': r['future'], 'invalid': r['invalid'], 'utility': utility(r)} for r in group]
                  for group in zip(*rows.values(), strict=True)]
        if any(any(r['x'] != group[0]['x'] for r in group) for group in groups):
            raise ValueError('unpaired observations')
        write(folder / 'data.json', groups)
        subprocess.run([args.fit, '-B', str(Path(__file__).with_name('coach.py')), str(folder / 'data.json'),
                        str(folder / 'nets.tmp')], check=True, timeout=150)
        nets = json.loads((folder / 'nets.tmp').read_text())
        policies = {'teacher': {'plans': [plans[-1]]}, 'elite': {'plans': plans},
                    **{k: {'plans': plans, 'net': net} for k, net in nets.items()}}
        write(folder/'out.json', policies)
        return bool(nets), {'selectors': list(nets), 'sha256': digest}
    policies = json.loads((prev / f'learn-{pose}/out.json').read_text())
    if kind == 'gate':
        pairs = starts(pose, 'gate', args.gate, seed)
        rows, digest = batch(root, pool, act, pairs, policies, 2, 45)
        board = {k: summary(v) for k, v in rows.items()}
        good = [k for k in board if board[k]['invalid'] <= board['teacher']['invalid']]
        pick = min(good, key=lambda k: (-board[k]['success'], board[k]['invalid'], board[k]['cost_s']))
        write(folder/'out.json', {'selected': pick, 'stats': board, 'policy': policies[pick]})
        return pick != 'teacher', {'winner': pick, 'stats': board[pick], 'sha256': digest}
    frozen = json.loads((prev / f'gate-{pose}/out.json').read_text())
    pairs = starts(pose, 'audit', args.audit, seed)
    options = {'teacher': policies['teacher'], 'challenger': frozen['policy']}
    rows, digest = batch(root, pool, act, pairs, options, 5, 55, circuit=True)
    base, new = (summary(rows[k], True) for k in options)
    passes = (len(pairs) >= 32 and new['success'] >= .8 * len(pairs) and not new['invalid']
              and new['success'] >= base['success'] and new['cost_s'] < base['cost_s'])
    verdict = {'policy': frozen['selected'], 'teacher': base, 'candidate': new, 'passed': passes,
               'sha256': digest, 'independent_falls': len({rec.cases[t]['fall'] for _, t in pairs}) if pose == 'trap' else None}
    if pose == 'trap':
        passes = False  # many samples, only two held-out recorded falls
        verdict['passed'] = False
    write(folder/'out.json', verdict)
    return passes, verdict


def run(root, args, home):
    rec.setup(root)
    groups = rec.GROUPS
    stages = []
    for g in range(args.generations):
        stages.append(('evolve', g, f'evo{g:02}'))
        if (g + 1) % 5 == 0 or g == args.generations - 1:
            stages.append(('circuit', g, f'circuit{g:02}'))
    stages.extend((k, 0, k) for k in ('learn', 'gate', 'audit'))
    with mp.get_context('fork').Pool(args.jobs) as pool:
        for stage, (kind, gen, tag) in enumerate(stages):
            while ready := [(tag+'-'+p, kind, p) for p in groups if tag+'-'+p not in home.receipts]:
                act = home.choose(ready)
                seed = args.seed + stage * 10000 + groups.index(act['pose'])*1000
                result = execute(root, pool, args, act, kind, gen, seed)
                home.settle(act, *result)
                print(act['job'], 'kept' if result[0] else 'wake', result[1], flush=True)
    verdict = {p: home.receipts['audit-'+p] for p in groups}
    write(root/'results.json', verdict)
    home.inbox()
    home.me.hear(event('practice.done', {'verdict': 'results.json', 'eligible': [p for p in groups if verdict[p]['passed']]}))
    if all(v['passed'] for v in verdict.values()):
        home.me.close('mission', 'verified')
    home.verify()
    write(root/'status.json', {'phase': 'complete', 'verified_log': True, 'report': 'results.json'})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('--fit', required=True)
    p.add_argument('--seed', type=int, default=6000000)
    p.add_argument('--generations', type=int, default=30)
    p.add_argument('--width', type=int, default=14)
    p.add_argument('--train', type=int, default=128)
    p.add_argument('--gate', type=int, default=24)
    p.add_argument('--audit', type=int, default=40)
    p.add_argument('-j', '--jobs', type=int, default=6)
    args = p.parse_args()
    if not (1 <= args.generations <= 60 and 1 <= args.jobs <= 8 and args.seed >= 4000000
            and all(1 <= v <= 480 for v in (args.width, args.train, args.gate, args.audit))):
        p.error('outside the bounded experiment')
    root = args.root.resolve()
    with (root/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        digests = {}
        for pattern in ('src/*.py', 'kernel/*.py', 'teacher/*.*', 'rig/*', 'traps.json', 'jepa.json', 'champions.json'):
            for file in root.glob(pattern):
                with file.open('rb') as f:
                    digests[str(file.relative_to(root))] = hashlib.file_digest(f, 'sha256').hexdigest()
        spec = {'inputs': digests, 'args': {k: str(v) for k, v in vars(args).items() if k not in ('root', 'jobs')}}
        if (root/'manifest.json').exists() and json.loads((root/'manifest.json').read_text()) != spec:
            raise ValueError('changed run inputs')
        write(root/'manifest.json', spec)
        source = json.loads((root/'traps.json').read_text())
        account = {'intent': 'recover from kitchen contact', 'from': source['meta']['source'],
                   'record': [event('trap.captured', {k: v for k, v in c.items() if k != 'state'}) for c in source['cases']]}
        home = Workshop(root, spec['args'], account)
        if (root/'results.json').exists() and any(e['name'] == 'practice.done' for e in home.me.history):
            home.verify()
            return
        try:
            run(root, args, home)
        except Exception as exc:
            home.me.hear(event('practice.error', {'error': str(exc)}))
            write(root/'status.json', {'phase': 'failed', 'error': str(exc)})
            raise


if __name__ == '__main__':
    main()
