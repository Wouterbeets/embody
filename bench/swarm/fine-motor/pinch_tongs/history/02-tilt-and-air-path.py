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


HINGE = np.array([0, 0, .13])       # the pivot, in link_1's frame
P = dict(back=.19,                  # take the handles this far behind the pivot
         yaw=.30, side=.056, along=-.02, height=.134,  # hand over the grasp point: turn, offsets, height above the table
         thumb=(-.035, -.075, .118), far=(.150, .150, .150), deep=.1156, spread=(-.052, 0., .047),
         open=.012, hard=.125, thumb_open=.012, thumb_hard=.06,  # how far the tips travel from first touch
         shut=-.12, part=.14, slow=.006, fast=.02, raise_=.26,
         tilt=0., nose=0.,          # once in the air, roll the fingers under the tongs / dip the pivot end
         air_thumb=0., air_deep=(0., 0.))   # once in the air, where the open hand differs: thumb travel, depth of fingers and thumb


def flat(v):
    return np.r_[v[:2], 0] / np.linalg.norm(v[:2])


class Body:
    def __init__(self, **kw):
        self.p = P | kw

    def reset(self, obs, world):
        p = self.p
        self.table = obs['table_z']
        self.steps, self.air = self.path(0, (0, 0)), self.path(p['air_thumb'], p['air_deep'])
        self.g, self.squeezes, self.wide, self.again = 0., 0, True, 0
        self.fingers = np.r_[np.zeros(12), .263, 0, 0, 0]
        self.goal = self.spot = obs['R']['pos']
        self.quat = self.spot_quat = obs['R']['quat']
        self.path_now, self.creep = self.steps, np.zeros(3)

    def path(self, thumb_more, deeper):
        """Finger postures from wide open (g = 0) to the hardest squeeze (g = 1)."""
        p, rows, easy = self.p, [], {}
        for g in np.linspace(0, 1, 9):
            for f, x, y in zip(FINGERS, p['far'], p['spread']):
                goal = [x + p['open'] - g * (p['open'] + p['hard']), y, p['deep'] + (1 - g) * deeper[0]]
                easy[f] = reach(f, np.array(goal), easy.get(f))
            x, y, z = p['thumb']
            goal = [x - p['thumb_open'] + g * (p['thumb_open'] + p['thumb_hard']) + (1 - g) * thumb_more, y, z + (1 - g) * deeper[1]]
            easy['th'] = reach('th', np.array(goal), easy.get('th'))
            rows.append(np.concatenate([easy[f] for f in FINGERS]))
        return np.array(rows)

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
        off = obs['R']['pos'] - (self.place(0)[0] if self.g == 0 else self.spot)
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
                self.spot_quat, self.path_now = self.quat, self.steps
            self.goal = self.spot + [0, 0, .09 if act == 'above' else 0]
            self.g = 0.
        elif act == 'shut':
            self.g = min(1., self.g + p['fast'])
        elif act == 'part':
            self.g = max(0., self.g - p['slow'])
        elif act == 'lift':
            down = Rot.from_quat(self.spot_quat, scalar_first=True)
            now = down * Rot.from_euler('yx', [p['tilt'], p['nose']])
            grip = np.array([.06, -.03, p['deep']])                 # turn about the tongs, not about the wrist
            self.goal = self.spot + [0, 0, p['raise_']] + down.apply(grip) - now.apply(grip)
            self.quat, self.path_now = now.as_quat(scalar_first=True), self.air
        want = np.array([np.interp(self.g * 8, range(9), c) for c in self.path_now.T])
        self.fingers = self.fingers + np.clip(want - self.fingers, -.08, .08)
        off = self.goal - obs['R']['pos']
        self.creep = np.clip(self.creep * (np.abs(off) < .05) + .03 * off, -.04, .04)
        lead = np.clip(off * 1.5, -.12, .12) + self.creep     # the arm is overdamped and can stick short: aim past the goal
        return np.r_[self.goal + lead, self.quat, self.fingers]
