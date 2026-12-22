"""Qualify a single recovery controller across fresh poses. No intervention between misses."""
import argparse
import fcntl
import hashlib
import json
import multiprocessing as mp
from pathlib import Path

import allpose
import campaign
import recovery
import trials
from league import write
from report import compare
from workshop import Workshop, event

POSES = ('left', 'right', 'prone', 'back', 'folded', 'mixed', 'trap')


def library(rolls, robot):
    # On a separate 24-start CPU calibration, reflection reduced invalid right-side
    # trials from 4 to 2. Keep the unreflected programs available for retries.
    left = rolls['left'][0]['motion']
    right = left[:2] + robot.mirror_pose(left[2:45]) + robot.mirror_pose(left[45:])
    return {**rolls, 'right': [{'motion': right, 'source': 'mirror-left'}, *rolls['right']]}


def stats(rows, deadline):
    # A five-second hold uses part of the deadline; failures cost the full budget.
    return {
        'n': len(rows), 'stood': sum(r['success'] for r in rows),
        'first_attempt': sum(r['success'] and r['attempts'] == 1 for r in rows),
        'invalid': sum(r['invalid'] for r in rows),
        'cost': round(sum(r['first_s'] if r['success'] else deadline for r in rows)/len(rows), 4),
        'settled_roll': sum(any(e.get('aligned') for e in r['events']) for r in rows),
        'rolled': sum(any(e['event'] == 'roll' for e in r['events']) for r in rows),
    }


def qualified(report, pose):
    a, b = report['candidate'], report['teacher']
    return (pose != 'trap' and a['n'] >= 40 and a['stood'] >= .95*a['n'] and a['invalid'] == 0
            and a['stood'] >= b['stood'] and a['cost'] < b['cost'])


def worker(item):
    key, job = item
    row = allpose.run(job)
    campaign.verify(row)
    return key, row


def race(root, pool, act, pairs, arms, seconds, rolls):
    folder = root / 'trials' / act['job']
    folder.mkdir(exist_ok=True, parents=True)
    spec = {'starts': pairs, 'options': arms, 'pose': act['pose'], 'seconds': seconds, 'hold': 5,
            'rolls': hashlib.sha256((root/'frozen-rolls.json').read_bytes()).hexdigest()}
    plan = folder/'plan.json'
    if plan.exists() and json.loads(plan.read_text()) != json.loads(json.dumps(spec)):
        raise ValueError('refusing to overwrite a different plan')
    write(plan, spec)
    jobs = [(f'{seed}-{name}', {'seed': seed, 'trap': tick, 'pose': act['pose'], 'audit': True,
                               'rolls': rolls, 'hold': 5, 'mode': mode, 'seconds': seconds})
            for seed, tick in pairs for name, mode in arms.items()]
    todo = [j for j in jobs if not (folder / (j[0]+'.json')).exists()]
    for i, (key, row) in enumerate(pool.imap_unordered(worker, todo), 1+len(jobs)-len(todo)):
        write(folder/(key+'.json'), row)
        write(root/'status.json', {**act, 'completed': i, 'total': len(jobs)})
    outcomes = {k: [] for k in arms}
    digest = hashlib.sha256(plan.read_bytes())
    for key, job in jobs:
        raw = (folder/(key+'.json')).read_bytes()
        digest.update(raw)
        row = json.loads(raw)
        campaign.verify(row)
        outcomes[key.split('-', 1)[1]].append(row)
    for group in zip(*outcomes.values(), strict=True):
        if len({(r['seed'], r['events'][0]['state']) for r in group}) != 1:
            raise ValueError('unpaired initial physics')
    return outcomes, digest.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('--gate', type=int, default=10)
    p.add_argument('--audit', type=int, default=40)
    p.add_argument('--base', type=int, default=13000000)
    p.add_argument('-j', type=int, default=5)
    args = p.parse_args()
    root = args.root.resolve()
    if not 1 <= args.j <= 8 or max(args.audit, args.gate) > 200 or min(args.audit, args.gate) < 1:
        p.error('invalid budget')
    lock = (root/'lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    hashes = {}
    for pattern in ('src/*.py', 'kernel/*.py', 'teacher/*.*', 'rig/*', 'traps.json', 'jepa.json', 'rolls.json'):
        for f in root.glob(pattern):
            with f.open('rb') as stream:
                hashes[str(f.relative_to(root))] = hashlib.file_digest(stream, 'sha256').hexdigest()
    manifest = {'inputs': hashes, 'gate': args.gate, 'audit': args.audit, 'base': args.base}
    if (root/'manifest.json').exists() and json.loads((root/'manifest.json').read_text()) != manifest:
        raise ValueError('changed experiment')
    write(root/'manifest.json', manifest)
    recovery.setup(root)
    rolls = library(json.loads((root/'rolls.json').read_text()), trials.robot)
    write(root/'frozen-rolls.json', rolls)
    home = Workshop(root, manifest, {'from': 'GPU roll search', 'intent': 'righting',
                                     'record': [event('roll.library', rolls)]})
    if 'stand' not in home.me.intents and not home.receipts:
        # The generic workshop seeds a return-walk mission. These drills test a prerequisite only.
        home.me.close('mission', 'superseded', 'The walking mission remains in the separate endurance body.')
        home.me.want('stand', 'Five seconds of continuous feet-only support by 25 s across all tested starts')
    elif (root/'results.json').is_file():
        home.verify()
        return
    with mp.get_context('fork').Pool(args.j) as pool:
        for phase in ('gate', 'audit'):
            # Freeze one policy across poses. No using the simulator family label as a routing hint.
            if phase == 'audit':
                combined = {}
                for arm in ('adaptive', 'smooth', 'patient'):
                    summaries = [home.receipts['gate-'+pose]['stats'][arm] for pose in POSES]
                    combined[arm] = (sum(s['invalid'] for s in summaries), -sum(s['stood'] for s in summaries),
                                     sum(s['cost'] for s in summaries))
                pick = min(combined, key=combined.get)
                write(root/'frozen.json', {'selected': pick, 'rank': combined,
                                          'rolls': hashlib.sha256((root/'frozen-rolls.json').read_bytes()).hexdigest()})
            while slate := [(phase+'-'+pose, phase, pose) for pose in POSES
                            if phase+'-'+pose not in home.receipts]:
                act = home.choose(slate)
                pose = act['pose']
                seed = args.base + 1000*POSES.index(pose) + (100000 if phase == 'audit' else 0)
                n = args.gate if phase == 'gate' else args.audit
                pairs = campaign.starts(pose, phase, n, seed)
                if phase == 'gate':
                    arms = {k: k for k in ('adaptive', 'smooth', 'patient')}
                    rows, digest = race(root, pool, act, pairs, arms, 18, rolls)
                    board = {k: stats(v, 18) for k, v in rows.items()}
                    ok = any(s['stood'] >= .8*s['n'] and not s['invalid'] for s in board.values())
                    home.settle(act, ok, {'stats': board, 'sha256': digest})
                else:
                    arms = {'teacher': 'teacher', 'candidate': pick}
                    rows, digest = race(root, pool, act, pairs, arms, 25, rolls)
                    board = {k: stats(v, 25) for k, v in rows.items()}
                    matched = [{k: rows[k][i] for k in arms} for i in range(len(pairs))]
                    report = {'stats': board, 'sha256': digest, 'selected': pick,
                              'paired': compare(matched, 'candidate', 'teacher')}
                    home.settle(act, qualified(board, pose), report)
                print(act['job'], board, flush=True)
    report = {p: home.receipts['audit-'+p] for p in POSES}
    write(root/'results.json', report)
    if all(r['verified'] for r in report.values()):
        home.me.close('stand', 'observed')
    home.me.hear(event('practice.done', {'report': 'results.json', 'passed': [k for k, r in report.items() if r['verified']]}))
    home.verify()
    write(root/'status.json', {'phase': 'complete'})


if __name__ == '__main__':
    main()
