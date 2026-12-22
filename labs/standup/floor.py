"""Multi-pose recovery drill. All resets happen in the offline kitchen, before the clock starts."""
import copy
import json
import math
import sys
from pathlib import Path

import numpy as np
import trials
from physics import HZ, Rig, mj
from swing import Swing, features

POSES = ('back', 'folded', 'prone', 'left', 'right')
ROLLS = ('roll_supine_pos', 'roll_supine_neg', 'roll_supine_tuck', 'roll_supine_collapse')
GRID = (240, 260, 270, 280, 300, 320, 340)
# roll primitive, roll clock %, minimum settle ms, first keyframe ms, swing ms, rise clock %
TEACHER = (0, 100, 1150, 650, 320, 100)
FAST = (0, 100, 1150, 650, 270, 100)


def setup(root):
    global rig
    root = Path(root)
    sys.path.insert(1, str(root / 'teacher'))
    import prim_spec
    from prim_interp import build_floor_library
    prim_spec.load_spec = lambda: json.loads((root / 'rig/spec.json').read_text())
    trials.robot = prim_spec.RobotModel()
    trials.lib = build_floor_library(trials.robot)
    trials.policy = False  # don't collect the previous experiment's K2 imitation targets
    rig = Rig(root / 'rig')


def classify(s):
    """No seed, simulator parameters or requested pose in the routing decision."""
    d, q = s['derived'], s['motors']['q']
    if d['xfz'] >= .8:
        return 'folded' if q[3] + q[9] > 1.2 else 'back'
    if d['xfz'] <= -.8:
        return 'prone'
    return 'left' if d['ylz'] < 0 else 'right'


def spawn(r, family, seed):
    rng = np.random.default_rng(seed)
    angle = {'back': 0, 'folded': 0, 'prone': math.pi, 'left': math.pi/2, 'right': -math.pi/2,
             'mixed': None}[family]
    zeros = np.zeros(43)
    d, i = r.data, r.bq
    for draw in range(1, 13):
        yaw = rng.uniform(-math.pi, math.pi)
        offsets = rng.uniform(-.08, .08, 43)
        offsets[29:] = 0
        offsets[[15, 22]] = rng.uniform(-.45, .45, 2)
        if family == 'folded':
            offsets[[0, 6]] = rng.uniform(-1.4, -.95, 2)
            offsets[[3, 9]] = rng.uniform(1.55, 2.2, 2)
        if family == 'mixed':
            offsets[:29] += rng.uniform(-.28, .28, 29)
            offsets[[0, 6]] = rng.uniform(-1.45, .15, 2)
            offsets[[3, 9]] = rng.uniform(.05, 2.15, 2)
            offsets[[15, 22]] = rng.uniform(-1.9, 1.25, 2)
        r.reset(yaw, rng.uniform(.83, 1.17), rng.uniform(.94, 1.), offsets)
        phi = rng.uniform(-math.pi, math.pi) if angle is None else angle + rng.uniform(-.20, .20)
        rot = np.array([math.cos(phi/2), 0., 0., math.sin(phi/2)])
        q = d.qpos[i+3:i+7]
        mj.mju_mulQuat(q, q.copy(), rot)
        if family == 'mixed':
            theta = rng.uniform(-.3, .3)
            mj.mju_mulQuat(q, q.copy(), np.array([math.cos(theta/2), 0., math.sin(theta/2), 0.]))
            d.qvel[r.bv:r.bv+2] = rng.uniform(-.2, .2, 2)
        d.qpos[i:i+2] = [rng.uniform(1.4, 3.95), rng.uniform(-2., -1.55)]
        # Lower the rotated body onto the floor from above; don't spawn in a fixture.
        d.qpos[i+2] = .85
        mj.mj_forward(r.model, d)
        gap = min(mj.mj_geomDistance(r.model, d, int(g), int(r.floor[0]), 2., None)
                  for g in r.robot if r.model.geom_contype[g])
        d.qpos[i+2] += .008 - gap
        mj.mj_forward(r.model, d)
        if any(c.dist < -.005 and (r.part[c.geom1] < 0) != (r.part[c.geom2] < 0) for c in d.contact):
            continue
        for _ in range(80):
            r.step(zeros, zeros, zeros)
        s, _, _ = trials.sense(r, 0)
        if trials.valid(r) and s['derived']['z'] < .35 and (family == 'mixed' or classify(s) == family):
            return s, float(rng.uniform(-22, 22)), draw
    raise RuntimeError(f'cannot generate physical {family} start for {seed}')


def prefix(r, initial, push, genome, *, motion=None, target=None):
    from rung_kip_up import KipUpRung
    from rung_roll_supine import RollSupineRung
    roll_id, speed, settle, k1, _, _ = genome
    roll = RollSupineRung(trials.robot, trials.lib)
    kip = KipUpRung(trials.robot, trials.lib)
    kip.kip_durs = [k1/1000, *kip.kip_durs[1:]]
    s, ready = initial, 0
    q = initial['motors']['q'] if target is None else target
    route = ROLLS[roll_id]
    if motion is not None:
        kip.kip_poses = motion['kip']
        if motion['entry']:
            roll.p_pos = motion['entry']
            roll.d1, roll.d2 = motion['times']
            roll.flop_pos, roll.flop_neg = motion['finish'], trials.robot.mirror_pose(motion['finish'])
            route = 'roll_supine_pos'
    rolling = True
    shortened = False
    for tick in range(4000):
        d = s['derived']
        if rolling and d['xfz'] >= .82 and d['z'] <= .16 and (not motion or tick >= motion['escape']):
            rolling = False
        if rolling:
            if tick >= 1750:
                return None, 'roll_timeout'
            if route == 'roll_supine_tuck':
                q, kp, kd = roll._eval_tuck(s, q)
            elif route == 'roll_supine_collapse':
                q, kp, kd = roll._eval_collapse(q)
            else:
                q, kp, kd = roll._eval_side(route, 1 if roll_id == 0 else -1, q)
            prev = roll.t
            roll.on_handoff(route, q, s)
            if motion and tick < motion['escape']:
                roll.flopped = False
            roll.t = prev + (roll.t - prev) * speed/100
        else:
            if kip.stage == 'K2':
                return (kip, q, ready, features(s), push, tick), 'launch'
            # Change the wait after the original 650 ms settling trajectory, not the trajectory.
            if not shortened and kip.stage == 'SETTLE' and kip.stage_t >= .65:
                kip.stage_t += (1150 - settle) / 1000
                shortened = True
            action = kip.propose(s, q).get('kip_up')
            if not action:
                return None, 'lost_back'
            act = action['act']
            q, kp, kd = act['q'], act['kp'], act['kd']
            kip.on_handoff('kip_up', q, s)
        r.step(q, kp, kd)
        if not trials.valid(r):
            return None, 'invalid'
        s, ready, _ = trials.sense(r, ready)
    return None, 'setup_timeout'


def run(job):
    """One initial state per job. Share physics only before two policies diverge."""
    family, seed, plans, hold, collect = job
    r = rig
    start, push, draw = spawn(r, family, seed)
    origin = r.data
    results, cache = {}, {}
    try:
        for name, (genome, selector) in plans.items():
            key = tuple(genome[:4])
            if key not in cache:
                r.data = copy.copy(origin)
                pre, reason = prefix(r, start, push, genome)
                cache[key] = pre, reason, r.data, {}
            pre, reason, state, branches = cache[key]
            if pre is None:
                results[name] = {'success': False, 'invalid': reason == 'invalid', 'fallen': False,
                                 'first_s': None, 'reason': reason, 'strict_s': 0.}
                continue
            duration = genome[4]
            if selector:
                net = Swing(selector)
                # The previous model only saw a narrow band of orientations.
                if name != 'previous' or all(abs(a - b) <= 3.5 * c for a, b, c in
                                             zip(pre[3], net.mean, net.scale, strict=True)):
                    duration = net.choose(pre[3])
            action = duration, genome[5]
            if action not in branches:
                r.data = copy.copy(state)
                row = trials.launch(r, pre, duration, hold * HZ, rise_rate=genome[5]/100)
                if not collect:
                    del row['future']
                branches[action] = row
            results[name] = branches[action]
        rec = {'seed': seed, 'pose': classify(start), 'draws': draw, 'start': features(start), 'results': results}
        if collect and pre is not None:
            rec['x'] = pre[3]
        return rec
    finally:
        r.data = origin
