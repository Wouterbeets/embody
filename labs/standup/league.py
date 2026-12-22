"""Bounded local evolution -> distillation -> paired gate -> one blind audit. No live I/O."""
import argparse
import fcntl
import hashlib
import json
import multiprocessing as mp
import os
import random
import statistics
import subprocess
from pathlib import Path

import floor
from floor import FAST, GRID, POSES, TEACHER
from report import compare

# Deliberately well separated from the original distillery's seeds and from setup tests.
PHASE = {'evolve': 0, 'collect': 100000, 'gate': 200000, 'audit': 300000}
FAILURE_SEC = 15.


def seeds(base, phase, pose, n, generation=0):
    first = base + PHASE[phase] + 10000 * POSES.index(pose) + 500 * generation
    return range(first, first+n)


def write(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    os.replace(tmp, path)


def stats(rows, key):
    records = [r['results'][key] for r in rows]
    times = [r['first_s'] for r in records if r['success']]
    return {
        'n': len(rows), 'stood': len(times), 'invalid': sum(r['invalid'] for r in records),
        'fell': sum(r['fallen'] for r in records),
        'launched': sum('duration' in r for r in records),
        'squat': sum(r.get('squat', False) for r in records),
        'median_s': statistics.median(times) if times else None,
        'penalized_s': round((sum(times) + FAILURE_SEC * (len(rows) - len(times))) / len(rows), 5),
    }


def rank(s):
    # A faster minority of wins must not beat a larger number of successes.
    return (-s['stood'], s['invalid'], s['penalized_s'], s['fell'], -s['squat'], -s['launched'])


def population(rng, elites):
    if not elites:
        return [TEACHER, FAST, (1, 100, 900, 650, 280, 115), (2, 95, 800, 620, 260, 120),
                (3, 100, 750, 650, 270, 135), (0, 105, 700, 590, 290, 145)]
    pool = list(elites)
    while len(pool) < 6:
        a, b = rng.choices(elites, k=2)
        child = [rng.choice(pair) for pair in zip(a, b)]
        for i in rng.sample(range(6), rng.randint(1, 3)):
            if i == 0:
                child[i] = rng.randrange(4)
            elif i == 4:
                child[i] = rng.choice(GRID)
            else:
                lo, hi, delta = {1: (80, 120, 5), 2: (650, 1150, 50), 3: (520, 720, 20), 5: (90, 170, 10)}[i]
                child[i] = min(hi, max(lo, child[i] + rng.choice((-2, -1, 1, 2)) * delta))
        if tuple(child) not in pool:
            pool.append(tuple(child))
    return pool


def choose(board):
    old = board['teacher']
    eligible = [k for k, s in board.items() if s['invalid'] <= old['invalid'] and s['stood'] >= old['stood']
                and s['penalized_s'] <= old['penalized_s'] and s['fell'] <= old['fell'] + 1]
    return min(eligible, key=lambda k: rank(board[k]))


def passed(board, frozen):
    s = board[frozen]
    baselines = [board[k] for k in ('teacher', 'fixed', 'previous')]
    return (frozen not in ('teacher', 'fixed', 'previous') and s['n'] >= 32 and s['stood'] / s['n'] >= .8
            and s['invalid'] == 0 and all(s['stood'] >= b['stood'] and s['penalized_s'] < b['penalized_s']
                                          for b in baselines))


def batch(root, pool, tag, jobs):
    # One atomic record per start: interrupted stages reuse only complete rows.
    path = root / 'cases' / tag
    path.mkdir(exist_ok=True, parents=True)
    todo = [job for job in jobs if not (path / f'{job[1]}.json').exists()]
    for i, row in enumerate(pool.imap_unordered(floor.run, todo), len(jobs)-len(todo)+1):
        write(path / f"{row['seed']}.json", row)
        write(root / 'status.json', {'phase': tag, 'complete': i, 'total': len(jobs)})
    rows = [json.loads((path / f'{job[1]}.json').read_text()) for job in jobs]
    for job, row in zip(jobs, rows):
        if (row['pose'], row['seed'], set(row['results'])) != (job[0], job[1], set(job[2])):
            raise RuntimeError('inconsistent checkpoint: ' + tag)
    return rows


def evolve(root, pool, args):
    elites = {p: [] for p in POSES}
    rng = random.Random(args.base)
    history = []
    for gen in range(args.generations):
        jobs = []
        for p in POSES:
            candidates = population(rng, elites[p])
            plans = {str(i): (g, None) for i, g in enumerate(candidates)}
            jobs.extend((p, seed, plans, 1, False) for seed in seeds(args.base, 'evolve', p, args.races, gen))
        rows = batch(root, pool, f'evolve-{gen:02}', jobs)
        by_pose = {}
        for p in POSES:
            plans = next(j[2] for j in jobs if j[0] == p)
            subset = [r for r in rows if r['pose'] == p]
            board = {k: stats(subset, k) for k in plans}
            order = sorted(plans, key=lambda k: rank(board[k]))
            elites[p] = [plans[k][0] for k in order[:2]]
            by_pose[p] = [{'genome': plans[k][0], **board[k]} for k in order]
        history.append(by_pose)
        write(root / 'evolution.json', history)
        print('Generation', gen, {p: by_pose[p][0]['stood'] for p in POSES}, 'of', args.races, flush=True)
    return {p: elites[p][0] for p in POSES}


def collect(root, pool, args, champions):
    jobs = []
    for p, g in champions.items():
        plans = {str(ms): ((*g[:4], ms, g[5]), None) for ms in GRID}
        jobs.extend((p, seed, plans, 1, True) for seed in seeds(args.base, 'collect', p, args.starts))
    rows = batch(root, pool, 'collect', jobs)
    # Timing nets only see states that reach the decision point. End-to-end scoring
    # below still counts every setup failure, including invalid roll trajectories.
    return {p: [r for r in rows if r['pose'] == p and 'x' in r] for p in POSES}


def race(root, pool, args, plans, phase):
    n, hold = (args.gate, 2) if phase == 'gate' else (args.audit, 5)
    jobs = [(p, seed, plans[p], hold, False) for p in POSES for seed in seeds(args.base, phase, p, n)]
    rows = batch(root, pool, phase, jobs)
    return {p: [r for r in rows if r['pose'] == p] for p in POSES}


def boards(plans, groups):
    return {p: {name: stats(groups[p], name) for name in plans[p]} for p in POSES}


def league(root, args):
    floor.setup(root)
    with mp.get_context('fork').Pool(args.jobs) as pool:
        champions = evolve(root, pool, args)
        write(root / 'champions.json', champions)
        groups = collect(root, pool, args, champions)
        print('Reached K2:', {p: len(v) for p, v in groups.items()}, flush=True)
        write(root / 'status.json', {'phase': 'train'})
        bank = root / 'bank'
        bank.mkdir(exist_ok=True)
        if not (bank / 'index.json').exists():
            subprocess.run([args.fit, '-B', str(Path(__file__).with_name('train_bank.py')), str(root)],
                           check=True, timeout=300)
        index = json.loads((bank / 'index.json').read_text())
        plans = {}
        for p, g in champions.items():
            options = {'teacher': (TEACHER, None), 'fixed': (FAST, None), 'previous': (TEACHER, str(root / 'jepa.json')),
                       'evolved': (g, None)}
            for key in ('all', p):
                for selector in index.get(key, []):
                    options[selector] = (g, str(bank / (selector + '.json')))
            plans[p] = options
        board = boards(plans, race(root, pool, args, plans, 'gate'))
        frozen = {p: choose(board[p]) for p in POSES}
        write(root / 'gate.json', {'stats': board, 'winner': frozen})
        print('Frozen before audit:', frozen, flush=True)
        audit = race(root, pool, args, plans, 'audit')
        summary = boards(plans, audit)
        verdict = {}
        for p, k in frozen.items():
            winner, teacher = summary[p][k], summary[p]['teacher']
            verdict[p] = {'candidate': k, 'genome': plans[p][k][0], 'candidate_stats': winner,
                          'teacher_stats': teacher, 'passed': passed(summary[p], k),
                          'paired': compare([s['results'] for s in audit[p]], k, 'teacher')}
        write(root / 'results.json', {'selected': verdict, 'all': summary})
        write(root / 'status.json', {'phase': 'complete', 'passed': [p for p in POSES if verdict[p]['passed']]})
        print(json.dumps(verdict, indent=2), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('--fit', required=True, help='PyTorch interpreter')
    p.add_argument('-j', '--jobs', type=int, default=6)
    p.add_argument('--base', type=int, default=2000000)
    p.add_argument('--generations', type=int, default=6)
    p.add_argument('--races', type=int, default=10)
    p.add_argument('--starts', type=int, default=96)
    p.add_argument('--gate', type=int, default=20)
    p.add_argument('--audit', type=int, default=40)
    args = p.parse_args()
    if not (1 <= args.jobs <= 10 and 1 <= args.generations <= 16 and args.base >= 1000000
            and all(1 <= n <= 400 for n in (args.races, args.starts, args.gate, args.audit))):
        p.error('check job, generation, base and sample limits')
    root = args.root.resolve()
    with (root / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        files = [*Path(__file__).parent.glob('*.py'), *(root / 'teacher').glob('*.py'),
                 *(root / 'rig').glob('*'), root / 'jepa.json']
        digests = {}
        for f in files:
            with f.open('rb') as stream:
                digests[str(f.resolve())] = hashlib.file_digest(stream, 'sha256').hexdigest()
        spec = {'params': {k: str(v) for k, v in vars(args).items() if k not in ('jobs', 'root')},
                'inputs': digests}
        manifest = root / 'manifest.json'
        if manifest.exists() and json.loads(manifest.read_text()) != spec:
            raise RuntimeError('inputs changed: use a new root and fresh seeds')
        write(manifest, spec)
        try:
            league(root, args)
        except Exception as exc:
            write(root / 'status.json', {'phase': 'failed', 'error': str(exc)})
            raise


if __name__ == '__main__':
    main()
