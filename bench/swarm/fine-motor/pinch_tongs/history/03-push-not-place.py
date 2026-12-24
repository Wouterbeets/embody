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
    fit = least_squares(lambda j: np.r_[(tip(f, j) - goal) * (100, 100, 300), .05 * (j - easy)],
                        np.clip(easy, LOW[f] + .01, HIGH[f] - .01), bounds=(LOW[f], HIGH[f]))
    return fit.x


HINGE = np.array([0, 0, .13])       # the pivot, in link_1's frame
P = dict(back=0.1925, yaw=0.011, side=0.0376, along=0.0086, height=0.1217,  # hand over the grasp point
         thumb=(-0.0462, -0.1105, 0.1087), far=(0.1734, 0.153, 0.1926), deep=0.1, spread=(-0.0699, 0.007, 0.035),  # open hand, tips
         share=(0.065, 0.932, 0.003),   # how the three fingers split the squeeze
         stiff=23.2,                 # N/m, holding each tip sideways
         most=12.08, gain=0.221, ease=0.093,   # newtons: hardest squeeze, step up and step down per tick
         part=0.16, shut=-0.12, raise_=0.26,
         tilt=-0.071, nose=0.264)   # once in the air, roll the fingers under the tongs / dip the pivot end


def flat(v):
    return np.r_[v[:2], 0] / np.linalg.norm(v[:2])


class Body:
    def __init__(self, **kw):
        self.p = P | kw

    def reset(self, obs, world):
        p = self.p
        self.table = obs['table_z']
        self.rest = {f: np.array([x, y, p['deep']]) for f, x, y in zip(FINGERS, p['far'], p['spread'])} | {'th': np.array(p['thumb'])}
        self.open = np.concatenate([reach(f, self.rest[f]) for f in FINGERS])
        self.force, self.squeezes, self.wide = 0., 0, True
        self.fingers = np.r_[np.zeros(12), .263, 0, 0, 0]
        self.goal = self.spot = obs['R']['pos']
        self.quat = self.spot_quat = obs['R']['quat']
        self.creep = np.zeros(3)

    def squeeze(self, joints):
        """Joint targets that make the fingertips push, not go somewhere. The finger motors are springs of 2 Nm/rad, so
        a target ahead of the joint by torque / 2 is a torque. Thumb and fingers push at each other along the line between
        them, which leaves no net force to throw the tongs out; sideways each tip is held by a soft spring."""
        p = self.p
        q = {f: joints[4 * i:4 * i + 4] for i, f in enumerate(FINGERS)}
        tips = {f: tip(f, q[f]) for f in FINGERS}
        line = sum(w * tips[f] for f, w in zip(FINGERS, p['share'])) - tips['th']
        line /= np.linalg.norm(line)
        out = []
        for f, w in zip(FINGERS, (*p['share'], 1)):
            J = np.array([tip(f, q[f] + d) - tips[f] for d in np.eye(4) * 1e-4]).T / 1e-4
            side = p['stiff'] * (self.rest[f] - tips[f])
            push = (side - side @ line * line) + line * self.force * w * (1 if f == 'th' else -1)
            out.append(np.clip(q[f] + J.T @ push / 2, LOW[f], HIGH[f]))
        return np.concatenate(out)

    def see(self, obs):
        (p1, q1), (p0, q0) = obs['things']['link_1'], obs['things']['link_0']
        R1, R0 = quat(*q1), quat(*q0)
        rel = R1.T @ R0
        self.angle = float(np.arctan2(rel[0, 2], rel[2, 2]))   # opening, from the two handles' poses
        self.pivot = p1 + R1 @ HINGE
        self.back = -(R1[:, 2] + R0[:, 2]) / 2
        self.across = -R1[:, 0]                                # from the thumb's handle to the fingers'
        self.up = self.pivot[2] - self.table

    def place(self, high):
        """Flange pose that puts the hand over the handles."""
        p = self.p
        z = np.array([0, 0, -1.])
        x = Rot.from_rotvec([0, 0, p['yaw']]).as_matrix() @ flat(np.cross(self.back, z) * np.sign(np.cross(self.back, z) @ self.across))
        R = np.column_stack([x, np.cross(z, x), z])
        pos = self.pivot + flat(self.back) * p['back'] - x * p['side'] - R[:, 1] * p['along']
        pos[2] = self.table + p['height'] + high
        return pos, Rot.from_matrix(R).as_quat(scalar_first=True)

    def sense(self, obs):
        p = self.p
        self.see(obs)
        if self.angle < p['shut'] and self.wide:
            self.wide, self.squeezes = False, self.squeezes + 1
        self.wide |= self.angle > p['part']
        off = obs['R']['pos'] - (self.place(0)[0] if self.force == 0 else self.spot)
        aside = np.linalg.norm(off[:2])
        return {'subject': 'hand', 'over': bool(aside < .012 and off[2] > .06), 'low': bool(aside < .03 and off[2] < .008),
                'shut': self.angle < p['shut'], 'part': self.angle > p['part'], 'up': bool(self.up > .13),
                'enough': self.squeezes >= 3, 'over_and_done': False}

    def propose(self, s):
        if s['up']:
            if s['enough']:
                return {'hold': {'act': 'hold', 'expect': {'over_and_done': True}, 'within': 60}}
            if s['shut'] or not self.wide:
                return {'part': {'act': 'part', 'expect': {'part': True}, 'within': 80}}
            return {'shut': {'act': 'shut', 'expect': {'shut': True}, 'within': 80}}
        if s['low']:
            if s['shut']:
                return {'lift': {'act': 'lift', 'expect': {'up': True}, 'within': 60}}
            return {'grip': {'act': 'shut', 'expect': {'shut': True}, 'within': 80}}
        if s['over']:
            return {'down': {'act': 'down', 'expect': {'low': True}, 'within': 80}}
        return {'above': {'act': 'above', 'expect': {'over': True}, 'within': 120}}

    def move(self, obs, bet):
        p, act = self.p, bet['act'] if bet else 'wait'
        if act in ('above', 'down'):
            if act == 'above':
                self.spot, self.quat = self.place(0)
                self.spot_quat = self.quat
            self.goal = self.spot + [0, 0, .09 if act == 'above' else 0]
            self.force = 0.
        elif act == 'shut':
            self.force = min(p['most'], self.force + p['gain'])
        elif act == 'part':
            self.force = max(.5, self.force - p['ease'])
        elif act == 'lift':
            down = Rot.from_quat(self.spot_quat, scalar_first=True)
            now = down * Rot.from_euler('yx', [p['tilt'], p['nose']])
            grip = np.array([.06, -.03, p['deep']])                 # turn about the tongs, not about the wrist
            self.goal = self.spot + [0, 0, p['raise_']] + down.apply(grip) - now.apply(grip)
            self.quat = now.as_quat(scalar_first=True)
        if self.force:
            self.fingers = self.squeeze(obs['R']['fingers'])
        else:
            self.fingers = self.fingers + np.clip(self.open - self.fingers, -.08, .08)
        off = self.goal - obs['R']['pos']
        self.creep = np.clip(self.creep * (np.abs(off) < .05) + .03 * off, -.04, .04)
        lead = np.clip(off * 1.5, -.12, .12) + self.creep     # the arm is overdamped and can stick short: aim past the goal
        return np.r_[self.goal + lead, self.quat, self.fingers]
