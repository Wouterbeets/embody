"""Pick up sprung tongs with an Allegro hand and squeeze them three times in the air.

The thumb takes one handle, three fingers the other. The hand never lets go: the spring in the tongs pushes the
handles back out against the fingers, so opening is only "give way slowly".
"""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot

# ---- the hand, from the sizes in panda_allegro.xml; everything below is in the flange frame ----
PALM, PALM0 = np.array([[0, 0, 1.], [0, -1, 0], [1, 0, 0]]), np.array([.05, 0, .03])
quat = lambda *q: Rot.from_quat(q, scalar_first=True).as_matrix()  # noqa: E731
BASE = {'ff': ((0, .0435, -.001542), quat(.999048, -.0436194, 0, 0)), 'mf': ((0, 0, .0007), np.eye(3)),
        'rf': ((0, -.0435, -.001542), quat(.999048, .0436194, 0, 0)),
        'th': ((-.0182, .019333, -.045987), quat(.477714, -.521334, -.521334, -.477714))}
FINGERS = ('ff', 'mf', 'rf', 'th')
LOW = {f: np.array([-.47, -.196, -.174, -.227]) for f in FINGERS[:3]} | {'th': np.array([.263, -.105, -.189, -.162])}
HIGH = {f: np.array([.47, 1.61, 1.709, 1.618]) for f in FINGERS[:3]} | {'th': np.array([1.396, 1.163, 1.644, 1.719])}
EASY = {f: np.array([0, .7, .4, .3]) for f in FINGERS[:3]} | {'th': np.array([.9, .4, .3, .3])}


def turn(axis, a):
    c, s = np.cos(a), np.sin(a)
    return np.array({'x': [[1, 0, 0], [0, c, -s], [0, s, c]], 'y': [[c, 0, s], [0, 1, 0], [-s, 0, c]],
                     'z': [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])


def tip(f, j):
    """Centre of the fingertip ball."""
    p, R = BASE[f]
    links = ((('x', -j[0], 0), ('z', j[1], .0177), ('y', j[2], .0514), ('y', j[3], .043)) if f == 'th' else
             (('z', j[0], .0164), ('y', j[1], .054), ('y', j[2], .0384), ('y', j[3], .029)))
    p = np.array(p)
    for axis, a, length in links:
        R = R @ turn(axis, a)
        p = p + (R @ [-.027, .005, .0399] if f == 'th' and axis == 'x' else R[:, 2] * length)
    return PALM0 + PALM @ p


def reach(f, goal, easy=None):
    """Joint angles that put the tip at goal, staying near an easy posture."""
    easy = EASY[f] if easy is None else easy
    fit = least_squares(lambda j: np.r_[(tip(f, j) - goal) * 100, .05 * (j - easy)],
                        np.clip(easy, LOW[f] + .01, HIGH[f] - .01), bounds=(LOW[f], HIGH[f]))
    return fit.x


HINGE, MID = np.array([0, 0, .13]), .07
P = dict(back=.19,       # grasp this far behind the hinge
         yaw=.30,        # hand turned about the vertical, relative to straight across the handles
         thumb=(-.035, -.075, .118), far=.150, deep=.1156, spread=(-.052, 0., .047),
         height=.134, side=.056)


class Body:
    def __init__(self, **kw):
        self.p = P | kw

    def reset(self, obs, world):
        p = self.p
        self.table = obs['table_z']
        far = {f: np.array([p['far'], y, p['deep']]) for f, y in zip(FINGERS, p['spread'])}
        th = np.array(p['thumb'])
        self.pose = {}
        for name, df, dt in (('open', .012, -.012), ('soft', -.045, .015), ('hard', -.10, .06)):
            self.pose[name] = np.concatenate([reach(f, far[f] + [df, 0, 0 if df > 0 else .004]) for f in FINGERS[:3]]
                                             + [reach('th', th + [dt, 0, 0])])
        self.fingers = np.r_[np.zeros(12), .263, 0, 0, 0]
        self.squeezes, self.wide, self.goal = 0, True, None

    def see(self, obs):
        (p1, q1), (p0, q0) = obs['things']['link_1'], obs['things']['link_0']
        R1, R0 = quat(*q1), quat(*q0)
        rel = R1.T @ R0
        self.angle = float(np.arctan2(rel[0, 2], rel[2, 2]))
        self.hinge = p1 + R1 @ HINGE
        self.back = -(R1[:, 2] + R0[:, 2]) / 2
        self.across = np.cross(self.back, [0, 0, 1])      # points from the thumb's handle to the fingers'
        if self.across @ R1[:, 0] > 0:
            self.across = -self.across
        self.up = self.hinge[2] - self.table

    def sense(self, obs):
        self.see(obs)
        if self.angle < -.12 and self.wide:
            self.wide, self.squeezes = False, self.squeezes + 1
        if self.angle > .13:
            self.wide = True
        at = np.linalg.norm(obs['R']['pos'] - self.goal) if self.goal is not None else 1
        return {'subject': 'hand', 'there': bool(at < .006), 'near': bool(at < .02), 'shut': self.angle < -.12, 'part': self.angle > .13,
                'held': self.angle < .15, 'up': bool(self.up > .13), 'squeezes': self.squeezes, 'stage': getattr(self, 'stage', 'above')}

    def propose(self, s):
        go = lambda act, expect, within: {act: {'act': act, 'expect': expect, 'within': within}}  # noqa: E731
        if s['stage'] == 'above':
            if not s['there']: return go('above', {'there': True}, 150)
            self.stage = 'down'; self.goal = None
            return go('down', {'there': True}, 100) if not s['there'] else go('down', {'held': True}, 100)
        if s['stage'] == 'down':
            self.stage = 'grip'
        if self.stage == 'grip':
            if not s['shut']: return go('grip', {'shut': True}, 60)
            self.stage = 'lift'
        if not s['up']: return go('lift', {'up': True}, 100)
        if s['squeezes'] >= 3: return go('hold', {'never': True}, 200)
        return go('part', {'part': True}, 60) if s['shut'] else go('shut', {'shut': True}, 60)

    def place(self, high):
        p = self.p
        flat = lambda v: np.r_[v[:2], 0] / np.linalg.norm(v[:2])  # noqa: E731
        x = Rot.from_rotvec([0, 0, p['yaw']]).as_matrix() @ flat(self.across)
        z = np.array([0, 0, -1.])
        R = np.column_stack([x, np.cross(z, x), z])
        mid = self.hinge + flat(self.back) * p['back']
        pos = mid - x * p['side'] - R[:, 1] * p.get('along', -.02)
        pos[2] = self.table + p['height'] + high
        return pos, Rot.from_matrix(R).as_quat(scalar_first=True)

    def move(self, obs, bet):
        act = bet['act'] if bet else 'wait'
        here = obs['R']['pos']
        if act in ('above', 'down'):
            self.goal, self.quat = self.place(.10 if act == 'above' else 0)
            want = self.pose['open']
        elif act in ('grip', 'shut', 'lift'):
            want = self.pose['hard']
            if act == 'lift':
                self.goal = np.r_[self.goal[:2], self.table + self.p['height'] + .2]
        elif act == 'part':
            want = self.pose['soft']
        else:
            want = self.fingers
        rate = {'part': .03, 'shut': .05, 'grip': .05}.get(act, .06)
        self.fingers = self.fingers + np.clip(want - self.fingers, -rate, rate)
        if self.goal is None: self.goal = here.copy(); self.quat = obs['R']['quat']
        err = self.goal - here
        lead = np.clip(err * 1.5, -.12, .12)
        return np.r_[self.goal + lead, self.quat, self.fingers]
