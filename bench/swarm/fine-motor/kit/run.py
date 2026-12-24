"""Run a body on a world with the 95-line bet loop, and score it.

  python run.py body.py hammer_nail                          20 development seeds
  python run.py body.py hammer_nail --confirm                three blocks of 50 fresh seeds, once, body frozen
  python run.py body.py hammer_nail --eyes camera --touch    choose the sensors
  python run.py body.py hammer_nail --clip out.mp4 --seeds 3 film one seed

body.py defines class Body with
  reset(obs, world)      world has .dt, .limit, .task only
  sense(obs) -> dict     the state bets are judged on; use bools, ints and strings, because equality is exact
  propose(state) -> {name: {act, expect, within, want, until, void}} or None when nothing is left to do
  move(obs, bet) -> action   called every tick with the bet in force (or None)
The mind does not run here. Every missed bet is written down as a wake for whoever rewrites the body next.
"""
import argparse
import gc
import hashlib
import importlib.util
import json
import os
import sys
import time
import traceback
from collections import Counter
from multiprocessing import get_context
from pathlib import Path
from types import SimpleNamespace

for v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(v, '1')
os.environ.setdefault('MUJOCO_GL', 'egl')
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
from embody import Loop  # noqa: E402
from worlds import make  # noqa: E402

DEV, CONFIRM = 0, (1_000_000, 2_000_000, 3_000_000)


def plain(x):
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [plain(v) for v in x]
    return x.item() if isinstance(x, np.generic) else x


def load(path):
    sys.path.insert(0, str(Path(path).resolve().parent))
    spec = importlib.util.spec_from_file_location('body_under_test', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Body


def episode(job):
    path, task, kw, seed, clip = job
    gc.collect()  # the last episode's model sits in a reference cycle, up to 250 MB each
    world = make(task, **kw)
    body, loop, frames, wakes, bets = load(path)(), Loop(), [], [], Counter()
    out = {'seed': seed, 'success': False, 'error': None}
    try:
        obs = world.reset(seed)
        body.reset(obs, SimpleNamespace(dt=world.dt, limit=world.limit, task=task))
        done = False
        while not done:
            state = plain(body.sense(obs))
            tick = loop.tick(state, body.propose)
            if tick['result']:
                bets[tick['result']['id'], tick['result']['kept']] += 1
            if tick['wake'] and (not wakes or wakes[-1]['state'] != state):
                wakes.append({'t': world.t, 'why': tick['wake'], 'bet': plain(tick['result']), 'state': state})
            bet = loop.pending.get(state.get('subject', ''))
            obs, done, win = world.step(body.move(obs, bet))
            out['success'] |= win
            if clip and world.t % 4 == 0:
                frames.append(world.frame(world.camera))
        out['info'] = plain({k: v for k, v in world.info.items() if isinstance(v, (int, float, str, bool, np.generic))})
    except Exception:
        out['error'] = traceback.format_exc()
    out |= {'steps': world.t, 'wakes': len(wakes), 'first_wakes': wakes[:6], 'last_wakes': wakes[6:][-3:],
            'bets': {f'{k}:{"kept" if ok else "missed"}': n for (k, ok), n in bets.items()}}
    if clip:
        import imageio
        imageio.mimwrite(clip, frames, fps=max(1, round(.25 / world.dt)), quality=7)
    return out


def main():
    os.environ.pop('FM_SHADOW', None)           # scores use the benchmark's full pictures
    a = argparse.ArgumentParser()
    a.add_argument('body')
    a.add_argument('task')
    a.add_argument('--eyes', default='exact', choices=['exact', 'camera', 'covered', 'pixels'])
    a.add_argument('--touch', action='store_true')
    a.add_argument('--dynamics', action='store_true', help='DexJoCo rand-dynamics')
    a.add_argument('--full', action='store_true', help='DexJoCo rand-full: one camera moved, lights and table top changed')
    a.add_argument('--hold', action='store_true', help='ALOHA: the stricter rule in worlds.py, done and still done for 0.5 s')
    a.add_argument('--hinges', action='store_true', help='joint angles of objects go through the camera tier too (DexJoCo)')
    a.add_argument('--every', type=int, default=6, help='pixels: ticks of 20 ms between sets of pictures')
    a.add_argument('--blur', type=float, default=1.0, help='multiplies camera bias and jitter')
    a.add_argument('--confirm', action='store_true')
    a.add_argument('--seeds', help='comma list or a:b')
    a.add_argument('--jobs', type=int, default=os.cpu_count())
    a.add_argument('--out')
    a.add_argument('--clip')
    a = a.parse_args()
    if a.seeds:
        lo, _, hi = a.seeds.partition(':')
        seeds = list(range(int(lo), int(hi))) if hi else [int(s) for s in a.seeds.split(',')]
    else:
        seeds = [b + i for b in CONFIRM for i in range(50)] if a.confirm else list(range(DEV, DEV + 20))
    kw = {'eyes': a.eyes, 'touch': a.touch} | ({'dynamics': True} if a.dynamics else {}) \
        | ({'hold': True} if a.hold else {}) | ({'full': True} if a.full else {}) | ({'hinges': True} if a.hinges else {}) | ({'blur': a.blur} if a.blur != 1 else {}) \
        | ({'every': a.every} if a.every != 6 else {})
    jobs = [(a.body, a.task, kw, s, a.clip if s == seeds[0] else None) for s in seeds]
    began = time.time()
    with get_context('spawn').Pool(min(a.jobs, len(jobs))) as pool:
        rows = []
        for r in pool.imap(episode, jobs):
            rows.append(r)
            print(r['seed'], 'OK  ' if r['success'] else 'FAIL', r['steps'], 'wakes', r['wakes'],
                  '' if r['success'] else (r['error'] or json.dumps((r['first_wakes'] + r['last_wakes'])[-1:]))[-600:], flush=True)
    rate = [np.mean([r['success'] for r in rows[i:i + 50]]) * 100 for i in range(0, len(rows), 50)]
    report = {'task': a.task, 'sensors': kw, 'kind': 'confirm' if a.confirm else 'dev', 'episodes': len(rows),
              'success_pct': round(float(np.mean([r['success'] for r in rows]) * 100), 1),
              'block_std': round(float(np.std(rate)), 1), 'errors': sum(bool(r['error']) for r in rows),
              'median_steps_when_won': float(np.median([r['steps'] for r in rows if r['success']] or [0])),
              'body_sha256': hashlib.sha256(Path(a.body).read_bytes()).hexdigest(),
              'wall_s': round(time.time() - began, 1), 'rows': rows}
    held = [r['info']['goal_steps'] for r in rows if 'goal_steps' in r.get('info', {})]
    if held:  # Adroit: also score "in the goal for more than 25 of the 200 steps" (20 for the pen)
        need = 20 if 'Pen' in a.task else 25
        report['held_pct'] = round(100 * sum(h > need for h in held) / len(rows), 1)
        report['median_first_win'] = float(np.median([r['info']['first_win'] for r in rows if r['success']] or [0]))
    print({k: v for k, v in report.items() if k != 'rows'})
    if a.out:
        Path(a.out).write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
