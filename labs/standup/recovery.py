"""One continuous body per drill. Only the offline case factory can initialise it."""
import hashlib
import json
import math
from pathlib import Path

import floor
import numpy as np
import traps
import trials
from physics import HZ, Rig, mj
from swing import Swing, features

from embody import Loop

GROUPS = ('trap', 'left', 'right', 'prone', 'back', 'folded')
HOME = (2.65, -1.72)


class Broken(Exception):
    pass


def identity(d):
    h = hashlib.sha256()
    for a in (d.qpos, d.qvel, d.ctrl, d.qacc_warmstart):
        h.update(a)
    return h.hexdigest()


class Body(Rig):
    def reset(self, *args, **kwargs):
        if getattr(self, 'running', False):
            raise Broken('reset inside a drill')
        super().reset(*args, **kwargs)

    def begin(self, target, audit):
        self.running = True
        self.target = target
        self.tick = 0
        self.clock = self.data.time
        self.preview = None
        self.audit = audit
        self.digest = hashlib.sha256()
        self.events = []
        self.perturb = 0
        self.pushed = False
        self.sample('start')

    def sample(self, event, **details):
        s, _, support = trials.sense(self, 0)
        self.events.append({'tick': self.tick, 'event': event, 'state': identity(self.data),
                            'xyz': s['body']['pelvis_pos'], 'up': s['derived']['upright'],
                            'support': [round(float(v), 1) for v in support], **details})

    def step(self, q, kp, kd):
        if not getattr(self, 'running', False):
            return super().step(q, kp, kd)
        if self.tick >= self.limit:
            raise TimeoutError
        d = self.data
        old = d.qpos[self.bq:self.bq+3].copy()
        if not self.pushed and d.qpos[self.bq+2] >= .68:
            self.perturb = 45
            self.pushed = True
            self.sample('disturbance', force_n=self.force)
        if self.perturb:
            d.xfrc_applied[self.pelvis, 1] = self.force
        target = super().step(q, kp, kd)
        if self.perturb:
            d.xfrc_applied[self.pelvis, 1] = 0
            self.perturb -= 1
        self.tick += 1
        self.target = target.tolist()
        if abs(d.time - (self.clock + self.tick/HZ)) > 1e-7 or not trials.valid(self):
            raise Broken('invalid physics or clock')
        if np.max(abs(d.qpos[self.bq:self.bq+3] - old)) > .35:
            raise Broken('position discontinuity')
        if self.audit:
            for a in (target, d.ctrl, d.qpos, d.qvel):
                self.digest.update(a)
            if self.tick % 125 == 0:
                self.sample('body')
        if self.preview is None and self.tick == 250:
            self.preview = observe(self)
        return target


def observe(r):
    s, _, _ = trials.sense(r, 0)
    b, d = s['body'], s['derived']
    return [*features(s), d['px'], d['py'], *d['axes'][0][:2], *d['axes'][1][:2],
            *b['l_foot'], *b['r_foot'], *b['l_hand'], *b['r_hand']]


def setup(root):
    global body, cases, previous, champions
    root = Path(root)
    floor.setup(root)
    floor.rig = None
    body = Body(root / 'rig')
    cases = {c['tick']: c for c in json.loads((root/'traps.json').read_text())['cases']}
    previous = Swing(root/'jepa.json')
    champions = json.loads((root/'champions.json').read_text())


def template(style, genes, timing='fixed'):
    return {'style': style, 'genes': list(genes), 'timing': timing, 'delta': [[0.] * 29 for _ in range(7)],
            'times': [.49, .54], 'escape': 0, 'residual': [0.] * 100}


def motion(plan):
    robot, lib = trials.robot, trials.lib
    style = plan['style']
    entry = []
    if style == 'roll':
        entry = lib['prone_poses']
    elif style == 'mirror':
        entry = [robot.mirror_pose(q) for q in lib['prone_poses']]
    elif style != 'original':
        entry = lib[style][0][:2]
    def shifted(pose, idx):
        return robot.safe_q([a + b for a, b in zip(pose, plan['delta'][idx])] + pose[29:])
    return {'entry': [shifted(q, i) for i, q in enumerate(entry)], 'times': plan['times'],
            'finish': shifted(lib['prone_flop'], 2), 'escape': plan['escape'],
            'kip': [shifted(q, i+3) for i, q in enumerate(lib['kip_poses'])]}


def mutate(rng, parent, mate, sigma):
    import copy
    p = copy.deepcopy(parent)
    if rng.random() < .35:
        p['style'] = mate['style']
        p['delta'][:3] = copy.deepcopy(mate['delta'][:3])
        p['times'] = list(mate['times'])
    if rng.random() < .2:
        p['style'] = rng.choice(('roll', 'mirror', 'tuck_roll', 'ball_shove', 'wall_kick', 'fast_side_shove'))
    if p['style'] != 'original' and rng.random() < .3:
        p['escape'] = rng.choice((0, 0, 150, 300, 500))
    for i in rng.sample(range(7), rng.randint(1, 4)):
        bound = .85 if i < 3 else .20
        for j in rng.sample(range(29), rng.randint(2, 12)):
            p['delta'][i][j] = max(-bound, min(bound, p['delta'][i][j] + rng.gauss(0, sigma * bound)))
    p['times'] = [min(.88, max(.24, t + rng.gauss(0, sigma*.15))) for t in p['times']]
    p['genes'] = list(floor_gene(rng, parent['genes'], mate['genes']))
    if rng.random() < .2:
        p['timing'] = rng.choice(('fixed', 'jepa'))
    for j in rng.sample(range(100), 32):
        p['residual'][j] = max(-2., min(2., p['residual'][j] + rng.gauss(0, sigma)))
    return p


def floor_gene(rng, a, b):
    values = [rng.choice(pair) for pair in zip(a, b)]
    i = rng.randrange(6)
    options = [range(4), range(80, 125, 5), range(650, 1151, 50), range(520, 721, 10),
               floor.GRID, range(95, 171, 5)]
    values[i] = rng.choice(options[i])
    return values


def correction(plan):
    # Evolved 8 -> 8 -> 4 neural reflex; bounded sub-slew corrections every tick.
    w = np.asarray(plan['residual'])
    if not w.any():
        return None
    def apply(s, target, squat):
        d, b = s['derived'], s['body']
        x = [1., squat, d['xfz'], d['ylz'], d['rel_fwd'], d['rel_left'], *b['pelvis_angvel'][:2]]
        h = np.tanh(w[:64].reshape(8, 8) @ x)
        y = .002 * np.tanh(w[64:96].reshape(4, 8) @ h + w[96:])
        for j, v in zip((4, 10, 5, 11, 14, 13), (y[0], y[0], y[1], y[1], y[2], y[3])):
            target[j] += float(v)
        return trials.robot.safe_q(target)
    return apply


def attempt(r, plan, push, hold):
    s, _, _ = trials.sense(r, 0)
    g = plan['genes']
    pre, why = floor.prefix(r, s, push, g, motion=motion(plan), target=r.target)
    if pre is None:
        return {'success': False, 'reason': why}
    ms = g[4]
    if plan['timing'] == 'jepa':
        ms = previous.choose(pre[3], ms)
    r.sample('launch', ms=ms)
    row = trials.launch(r, pre, ms, hold*HZ, rise_rate=g[5]/100, residual=correction(plan))
    row.pop('future')
    return row


def walk(r, goal):
    from rung_corridor import CorridorRung
    driver = CorridorRung(trials.robot, {})
    driver.reset(r.target)
    wp = (*goal, 0., True)
    stable = 0
    start = r.tick
    while r.tick - start < 30*HZ:
        s, _, support = trials.sense(r, 0)
        d = s['derived']
        if d['z'] < .48 or d['upright'] < .60:
            return 'fall'
        dist = math.dist((d['px'], d['py']), goal)
        q, kp, kd, done = driver._step_wp(s, r.target, wp)
        stable = stable + 1 if done and dist < .20 and trials.strict(d['z'], d['upright'], support) else 0
        if stable >= HZ // 2:
            return 'arrived'
        if done and dist >= .20:
            driver.reset(q)
        r.step(q, kp, kd)
    return 'blocked'


def proposals(net, x, excluded, size):
    values = np.ones(size)
    if net:
        state = np.clip((np.asarray(x) - net['mean']) / net['scale'], -5., 5.)
        h = np.tanh(state @ net['w'] + net['bias'])
        logits = np.tanh(h @ net['v'] + net['c']) @ net['head'] + net['offset']
        values = 1 / (1 + np.exp(-np.clip(logits, -15., 15.)))
    return {f'motion_{i}': {'act': i, 'expect': {'supported': True}, 'want': float(v)}
            for i, v in enumerate(values) if i not in excluded}


def record(r, loop, subject, outcome, options=None):
    step = loop.tick({'subject': subject, 'tick': r.tick, **outcome}, lambda _: options)
    r.events.append({'tick': r.tick, 'event': 'embody.wake' if step['wake'] else 'embody.step', 'payload': step})
    return step['bet']


def capture(r):
    # Save a child practice start; the parent simulation never restores this.
    fmt = mj.mjtState.mjSTATE_INTEGRATION
    data = np.empty(mj.mj_stateSize(r.model, fmt))
    mj.mj_getState(r.model, r.data, data, fmt)
    return {'tick': r.tick, 'target': r.target.copy(), 'integration': data.tolist(),
            'friction': float(r.model.geom_friction[r.floor[0], 0] / r.friction[r.floor[0]]),
            'strength': r.strength, 'state': identity(r.data)}


def branch(r, snapshot):
    if getattr(r, 'running', False):
        raise Broken('cannot restore a running drill')
    r.reset(friction=snapshot['friction'], strength=snapshot['strength'])
    data = np.array(snapshot['integration'])
    fmt = mj.mjtState.mjSTATE_INTEGRATION
    mj.mj_setState(r.model, r.data, data, fmt)
    mj.mj_forward(r.model, r.data)
    # mj_forward recomputes contacts but can change solver warm-start data.
    mj.mj_setState(r.model, r.data, data, fmt)
    if not trials.valid(r) or identity(r.data) != snapshot['state']:
        raise Broken('practice checkpoint mismatch')
    return snapshot['target'].copy()


def one(r, job):
    r.running = False
    seed = job['seed']
    rng = np.random.default_rng(seed)
    if job.get('fork'):
        target = branch(r, job['fork'])
    elif job['trap']:
        s = cases[job['trap']]['state']
        traps.restore(r, s)
        target = s['applied']['q']
    else:
        s, _, _ = floor.spawn(r, job['pose'], seed)
        target = s['motors']['q']
    if not trials.valid(r):
        raise ValueError('bad initial physics')
    r.begin(target, job['audit'])
    r.force = float(rng.uniform(-1, 1)) * job['stress']
    r.limit = job['seconds'] * HZ
    first, reason, attempts, excluded = None, 'deadline', 0, set()
    x = observe(r)
    goals = [HOME, (3.45, HOME[1]), HOME] if job['circuit'] else []
    arrivals = 0
    forks = []
    net = {k: np.asarray(v) for k, v in job['net'].items()} if job.get('net') else None
    loop = Loop()
    if goals:
        record(r, loop, 'mission', {'home': False},
               {'circuit': {'act': 'walk_out_and_back', 'expect': {'home': True}}})
    try:
        while r.tick < r.limit:
            if (job.get('mine') and attempts and len(forks) < 2 and r.data.qpos[r.bq+2] < .35
                    and (not forks or r.tick - forks[-1]['tick'] >= HZ)):
                forks.append(capture(r))
                r.sample('fork_saved')
            if len(excluded) == len(job['plans']):
                excluded.clear()
            options = proposals(net, observe(r), excluded, len(job['plans']))
            idx = record(r, loop, 'rise', {'supported': False}, options)['act']
            excluded.add(idx)
            r.sample('commit', plan=idx, goal=goals[arrivals] if goals else 'stand', hold_s=job['hold'])
            begin = r.tick
            attempts += 1
            r.data.xfrc_applied[r.pelvis, :] = 0
            row = attempt(r, job['plans'][idx], rng.uniform(-22, 22), job['hold'])
            if row.get('invalid') or row.get('reason') == 'invalid':
                raise Broken('controller invalid')
            record(r, loop, 'rise', {'supported': row['success']})
            if not row['success']:
                r.sample('miss', result=row)
                if not goals:
                    reason = row.get('reason', 'rise_missed')
                    break
                if r.tick == begin:
                    for _ in range(50):
                        r.step(r.target, trials.robot.kp_damp, trials.robot.kd_damp)
                continue
            if first is None:
                first = begin/HZ + row['first_s']
            r.sample('stood', result=row)
            if not goals:
                reason = 'complete'
                break
            excluded.clear()
            while arrivals < len(goals):
                r.sample('walk', goal=goals[arrivals])
                outcome = walk(r, goals[arrivals])
                r.sample(outcome, goal=goals[arrivals])
                if outcome == 'fall':
                    break
                if outcome == 'blocked':
                    continue
                arrivals += 1
            if arrivals == len(goals):
                reason = 'complete'
                break
    except TimeoutError:
        reason = 'deadline'
    except Broken as exc:
        reason = 'invalid'
        fault = str(exc)
    if 'rise' in loop.pending:
        record(r, loop, 'rise', {'supported': False})
    if goals:
        record(r, loop, 'mission', {'home': reason == 'complete'})
    if reason == 'invalid':
        r.events.append({'tick': r.tick, 'event': 'invalid', 'why': fault})
    else:
        r.sample('end', reason=reason)
    return {'seed': seed, 'trap': job['trap'], 'pose': job['pose'], 'success': reason == 'complete',
            'reason': reason, 'invalid': reason == 'invalid', 'seconds': r.tick/HZ, 'first_s': first,
            'attempts': attempts, 'arrivals': arrivals, 'forks': forks, 'events': r.events, 'x': x, 'future': r.preview,
            'trace': r.digest.hexdigest() if r.audit else None}


def run(job):
    return one(body, job)
