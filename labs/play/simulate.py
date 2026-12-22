import sys
from pathlib import Path

import mujoco as mj
import numpy as np

lab, kind, base = Path(sys.argv.pop(1)), sys.argv.pop(1), int(sys.argv.pop(1))
sys.path.insert(0, str(lab / 'src'))
import trials
from conditions import FAILURES, exam, handicap
from physics import Rig

reset, step, start, launch, run = Rig.reset, Rig.step, trials.start, trials.launch, trials.run


def fresh(r):
    m = r.model
    if not hasattr(r, 'stock'):
        r.stock = m.body_mass.copy(), m.opt.gravity.copy(), m.dof_frictionloss.copy()
    m.body_mass[:], m.opt.gravity[:], m.dof_frictionloss[:] = r.stock
    r.delay, r.queue = 0, []


def new_reset(r, yaw=0., friction=1., strength=1., offsets=None):
    fresh(r)
    if kind == 'wide':
        h = handicap(r.seed)
        friction, strength = h['friction'], h['strength']
        offsets = offsets / .045 * h['pose']
    reset(r, yaw, friction, strength, offsets)
    if kind == 'exam':
        name, size = exam(r.seed - base)
        m = r.model
        if name == 'weak_leg':
            r.strength = np.full(43, strength)
            r.strength[:6] *= size
        elif name == 'backpack':
            m.body_mass[r.torso] += size
        elif name == 'delay':
            r.delay = int(size)
        elif name == 'sticky_knee':
            m.dof_frictionloss[r.va[9]] += size
        elif name == 'tilt':
            a = np.random.default_rng(r.seed).uniform(0, 2 * np.pi)
            g = 9.81
            m.opt.gravity[:] = g * np.sin(size) * np.cos(a), g * np.sin(size) * np.sin(a), -g * np.cos(size)
        mj.mj_forward(m, r.data)


def new_step(r, q, kp, kd):
    if r.delay:
        r.queue.append((q, kp, kd))
        q, kp, kd = r.queue.pop(0) if len(r.queue) > r.delay else r.queue[0]
    return step(r, q, kp, kd)


def new_start(r, seed):
    r.seed = seed
    prefix = list(start(r, seed))
    if kind == 'wide':
        prefix[4] = handicap(seed)['shove']
    r.saved = list(r.queue)
    return tuple(prefix)


def new_launch(r, *args, **kw):
    r.queue = list(r.saved)
    out = launch(r, *args, **kw)
    out.pop('demo', None)
    out.pop('future', None)
    return out


def new_run(seed):
    r = trials.rig
    if not hasattr(r, 'torso'):
        r.torso = next(i for i in range(r.model.nbody) if 'torso_link' in r.model.body(i).name)
    try:
        return run(seed)
    except ValueError as e:
        dead = dict(success=False, strict_s=0., invalid=True)
        return {'seed': seed, 'x': None, 'why': str(e), 'seconds': 0., 'results': {str(t): dead for t in trials.durations}}


Rig.reset, Rig.step = new_reset, new_step
trials.start, trials.launch, trials.run = new_start, new_launch, new_run
new_run.__name__ = new_run.__qualname__ = 'run'
new_run.__module__ = 'trials'
trials.BASE['dev'] = base
assert kind in ('wide', 'exam') and len(FAILURES) == 5
trials.main()
