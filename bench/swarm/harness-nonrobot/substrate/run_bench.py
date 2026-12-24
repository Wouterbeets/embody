#!/usr/bin/env python3
"""Run self_modifying_substrate against any hypothesis-harness checkout.

  run_bench.py --hh PATH [--reflex NAME] [--tasks a,b] [--seeds test|train|dev|fresh|1,2,3] [--reps N] --out FILE.json

PATH holds hh/self.py and hh/embody.py. NAME is a directory in reflexes/. Scores and timings come from the bench's
own referee in its own bwrap jail; a second, separate in-process run of each seed audits log replay."""
import argparse, json, shutil, statistics, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'bench'))
from mutable_runtime import check_contract_in_sandbox, evaluate_in_sandbox
from tasks import TASK_SPECS

SETS = {'dev': range(1000, 1200), 'fresh': range(5000, 5200)}


def seeds_for(task, arg):
    if arg in ('test', 'train'): return TASK_SPECS[task][f'{arg}_seeds']
    return list(SETS[arg]) if arg in SETS else [int(x) for x in arg.split(',')]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--hh', required=True); ap.add_argument('--reflex', default='clean')
    ap.add_argument('--tasks', default='all'); ap.add_argument('--seeds', default='test')
    ap.add_argument('--reps', type=int, default=1, help='timing repeats per seed')
    ap.add_argument('--workers', type=int, default=1); ap.add_argument('--no-audit', action='store_true')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    hh, names = Path(a.hh).resolve(), list(TASK_SPECS) if a.tasks == 'all' else a.tasks.split(',')
    out = {'hh': str(hh), 'reflex': a.reflex, 'seeds': a.seeds, 'reps': a.reps, 'tasks': {}}
    for task in names:
        src = HERE / 'reflexes' / a.reflex / f'{task}.py'
        if not src.exists(): continue
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for f in ('self.py', 'embody.py'): shutil.copy(hh / 'hh' / f, work / f)
            shutil.copy(src, work / 'propose.py')
            contract = check_contract_in_sandbox(work)

            def one(seed):
                runs = [evaluate_in_sandbox(work, task, seed, TASK_SPECS[task]['timeout_s'], HERE / 'bench/tasks.py')
                        for _ in range(a.reps)]
                ms = [r['elapsed_ms'] for r in runs]
                ep = {'seed': seed, 'score': statistics.mean(r['score'] for r in runs),
                      'score_min': min(r['score'] for r in runs), 'ms_median': statistics.median(ms),
                      'ms_max': max(ms), 'error': runs[0].get('error'), 'metrics': runs[-1].get('metrics')}
                if task == 'high_throughput_fold':
                    ep['budget_hits'] = sum(bool((r.get('metrics') or {}).get('budget_hit')) for r in runs)
                if not a.no_audit:
                    p = subprocess.run(['/usr/bin/python3.13', '-B', str(HERE / 'episode.py'), str(work), task, str(seed)],
                                       capture_output=True, text=True, timeout=300)
                    ep['audit'] = json.loads(p.stdout) if p.returncode == 0 else {'error': p.stderr[-600:]}
                return ep
            with ThreadPoolExecutor(a.workers) as ex: eps = list(ex.map(one, seeds_for(task, a.seeds)))
        mean = statistics.mean(e['score'] for e in eps)
        rec = {'contract': contract, 'mean': mean, 'ms_median': statistics.median(e['ms_median'] for e in eps), 'episodes': eps}
        out['tasks'][task] = rec
        au = [e['audit'] for e in eps if 'audit' in e]
        good = sum(bool(x.get('replay_full')) and not x['replay_cuts_bad'] and not x['resume_bad'] for x in au if 'error' not in x)
        m = eps[0]['metrics'] or {}
        print(f"{hh.name:14} {a.reflex:11} {task:21} contract={contract['ok']} mean={mean:.4f} ms={rec['ms_median']:.1f}"
              f" replay_ok={good}/{len(au)}"
              + (f" budget_hits={sum(e['budget_hits'] for e in eps)}/{len(eps)*a.reps}" if 'budget_hits' in eps[0] else '')
              + (f" tracked={m['tracked_completion_bets']} kept={m['kept_bets']} missed={m['missed_bets']}" if 'tracked_completion_bets' in m else '')
              + (f" wakes/ep={statistics.mean(sum(x.get('wakes', {}).values()) for x in au):.1f}" if au else '')
              + (f" ERR {eps[0]['error']}" if eps[0]['error'] else ''), flush=True)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1))


main()
