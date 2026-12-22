"""Closed-loop recovery: reclassify after each failure, on the same unreset body."""
import math

import floor
import numpy as np
import recovery as rec
import trials
from physics import HZ

from embody import Loop


def swing_choice(x, prior, default):
    # The K2 teacher saw headings around +Y. A quarter turn preserves the
    # pyramidal cone, body-frame features and the fourfold heading feature.
    x = list(x)
    vx, vy = x[8:10]
    x[8], x[9] = max(((vx, vy), (-vy, vx), (-vx, -vy), (vy, -vx)), key=lambda v: v[1])
    if not all(math.isfinite(v) and abs(v-m) <= 4*s for v, m, s in zip(x, prior.mean, prior.scale, strict=True)):
        return default
    return prior.choose(x, default)


def turn(r, motion):
    from prim_interp import smoothstep_q
    first, second = map(int, motion[:2])
    a, b = motion[2:45], motion[45:]
    if not (len(b) == 43 and 120 <= first <= 250 and 120 <= second <= 250):
        raise ValueError('unexpected roll trajectory')
    old = r.data.qpos[r.qa].tolist()
    for frames, q in ((first, a), (second, b), (200, trials.lib['supine_ready'])):
        for i in range(1, frames+1):
            r.step(smoothstep_q(old, q, i, frames), trials.robot.kp_roll, trials.robot.kd_roll)
        old = q
    for _ in range(760-first-second-200):
        r.step(old, trials.robot.kp_roll, trials.robot.kd_roll)
    s = trials.sense(r, 0)[0]
    d = s['derived']
    ok = (d['xfz'] >= .88 and d['z'] < .15 and math.hypot(*s['body']['pelvis_vel']) < .25
          and math.hypot(*s['body']['pelvis_angvel']) < 1.5)
    r.sample('roll_result', aligned=ok, facing=d['xfz'])
    return s


class SmoothRise:
    """Keep the squat manifold continuous instead of snapping to full leg extension at 65 cm."""
    def __init__(self, r):
        self.body = r
        self.progress = None

    def __call__(self, state, old_target, squat):
        from prim_balance_reflex import balance_reflex, squat_manifold
        d = state['derived']
        if self.progress is None:
            if d['z'] < .60:
                return old_target
            knees = state['motors']['q']
            measured = (2.45 - .5*(knees[3]+knees[9])) / 1.8
            self.progress = min(1., max(.6, squat, measured))
        if d['upright'] > .88 and d['min_fn'] >= 35:
            self.progress = min(1., self.progress + .00052)
        base = squat_manifold(trials.robot, self.progress, tuck_arms=d['py'] > -.98)
        goal = balance_reflex(trials.robot, base, state['body'], d, squat_s=self.progress)
        return trials.robot.slew(self.body.target, goal, max_rate=3.5)


def stabilize(r, hold):
    from rung_balance import BalanceRung
    ctrl = BalanceRung(trials.robot)
    ready = 15
    streak = 0
    for _ in range(HZ*4 + hold):
        s, ready, support = trials.sense(r, ready)
        d = s['derived']
        streak = streak+1 if trials.strict(d['z'], d['upright'], support) else 0
        if streak >= hold:
            return True
        choices = ctrl.propose(s, r.target)
        if not choices:
            return False
        name = 'balance_stand' if 'balance_stand' in choices else 'squat_rise'
        act = choices[name]['act']
        ctrl.on_handoff(name, act['q'], s)
        r.step(act['q'], act['kp'], act['kd'])
    return False


def regroup(r, failures):
    """Dissipate energy after a miss; if stuck in the same pose, try to change the setup."""
    from prim_interp import smoothstep_q
    if failures % 3 == 0:
        style = ('ball_shove', 'heel_scoot', 'wall_kick')[(failures//3-1) % 3]
        frames, times = trials.lib[style]
        r.sample('reposition', style=style)
        for pose, seconds in zip(frames, times, strict=True):
            old = r.target
            for tick in range(1, int(seconds*HZ)+1):
                target = smoothstep_q(old, pose, tick/HZ, seconds)
                r.step(target, trials.robot.kp_kf, trials.robot.kd_kf)
    r.sample('settle')
    off = [0.] * 43
    for _ in range(125):
        r.step(off, off, trials.robot.kd_damp)
    # Restart interpolation from the measured joints, not a stale target.
    r.target = r.data.qpos[r.qa].round(4).tolist()


def recover(r, state, rolls, roll_idx, launch_idx, push, hold, mode):
    d = state['derived']
    if mode == 'teacher':
        plan = rec.template('original', floor.TEACHER)
        return rec.attempt(r, plan, push, hold//HZ)
    if d['z'] >= .29 and d['upright'] > .67 and d['min_fn'] > 35 and d['sum_fn'] > 120:
        return {'success': stabilize(r, hold), 'action': 'finish_rise'}
    pose = floor.classify(state)
    if pose in rolls:
        options = rolls[pose]
        entry = options[roll_idx % len(options)]
        r.sample('roll', pose=pose, variant=roll_idx % len(options))
        state = turn(r, entry['motion'])
        if state['derived']['xfz'] < .82 or state['derived']['z'] > .16:
            return {'success': False, 'action': 'roll'}
    # Preserve the original controller for comparison, varying only entry into it.
    if mode == 'roll':
        genes = floor.TEACHER
    elif mode == 'patient':
        genes = (launch_idx % 2, 100, 1050, 670, 260, 125)
    else:
        genes = (launch_idx % 2, 100, 950, 650, 270, 115)
    pre, why = floor.prefix(r, state, push, genes, target=r.target)
    if not pre:
        return {'success': False, 'action': why}
    timing = genes[4]
    if mode in ('adaptive', 'smooth'):
        candidate = swing_choice(pre[3], rec.previous, 270)
        timings = list(dict.fromkeys([candidate, 270, 260, 280, 250, 300, 320]))
        timing = timings[launch_idx % len(timings)]
    elif mode == 'patient':
        timing = (260, 270, 240, 280, 300)[launch_idx % 5]
    r.sample('launch', ms=timing)
    residual = SmoothRise(r) if mode in ('smooth', 'patient') else None
    row = trials.launch(r, pre, timing, hold, rise_rate=genes[5]/100, residual=residual)
    row.pop('future')
    return {**row, 'action': 'launch'}


def run(job):
    r = rec.body
    r.running = False
    if job.get('fork'):
        target = rec.branch(r, job['fork'])
    elif job.get('trap'):
        state = rec.cases[job['trap']]['state']
        rec.traps.restore(r, state)
        target = state['applied']['q']
    else:
        state, _, _ = floor.spawn(r, job['pose'], job['seed'])
        target = state['motors']['q']
    if not trials.valid(r):
        raise ValueError('invalid start')
    r.begin(target, job['audit'])
    r.limit = job['seconds'] * HZ
    rng = np.random.default_rng(job['seed'])
    r.force = float(rng.uniform(-55, 55))
    loop = Loop()
    outcome, attempts, launches, first = 'deadline', 0, 0, None
    hold = HZ * job['hold']
    counts = {}
    try:
        while r.tick < r.limit:
            if attempts and job['mode'] == 'patient':
                regroup(r, attempts)
            s = trials.sense(r, 0)[0]
            pose = floor.classify(s)
            roll_idx = counts.get(pose, 0)
            counts[pose] = roll_idx + 1
            attempts += 1
            begin = r.tick
            act = {'pose': pose, 'variant': roll_idx, 'launch': launches}
            proposal = {job['mode'] + '/' + pose: {'act': act, 'expect': {'stood': True}}}
            rec.record(r, loop, 'stand', {'stood': False}, proposal)
            r.sample('attempt', **act)
            row = recover(r, s, job['rolls'], roll_idx, launches, float(rng.uniform(-22, 22)), hold, job['mode'])
            if row.get('invalid'):
                raise rec.Broken('invalid launch')
            launches += int('duration' in row)
            rec.record(r, loop, 'stand', {'stood': row['success']})
            if row['success']:
                first = (r.tick-hold+1)/HZ
                outcome = 'complete'
                break
            r.sample('miss', result=row)
            if r.tick == begin:
                for _ in range(50):
                    r.step(r.target, trials.robot.kp_damp, trials.robot.kd_damp)
    except TimeoutError:
        pass
    except rec.Broken:
        outcome = 'invalid'
    if loop.pending:
        rec.record(r, loop, 'stand', {'stood': False})
    if outcome == 'invalid':
        r.events.append({'event': 'invalid', 'tick': r.tick})
    else:
        r.sample('end', reason=outcome)
    return {'seed': job['seed'], 'pose': job['pose'], 'trap': job.get('trap', 0), 'success': outcome == 'complete',
            'reason': outcome, 'invalid': outcome == 'invalid', 'seconds': r.tick/HZ, 'first_s': first,
            'attempts': attempts, 'arrivals': 0, 'events': r.events, 'trace': r.digest.hexdigest() if r.audit else None}
