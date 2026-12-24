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


RESTING = .226                       # opening of the tongs when nobody holds them
HINGE = np.array([0, 0, .13])       # the pivot, in link_1's frame
P = dict(back=0.1925, yaw=0.028, side=0.0223, along=0.0031, height=0.1213,  # hand over the grasp point
         thumb=(-0.048, -0.1103, 0.1069), far=(0.1708, 0.153, 0.1911), deep=0.0978, spread=(-0.0717, 0.0111, 0.0387),  # open hand, tips
         share=(0.047, 0.935, 0.017),   # how the three fingers split the squeeze
         stiff=18.5,                 # N/m, holding each tip sideways
         most=11.88, gain=0.23, ease=0.11,   # newtons: hardest squeeze, step up and step down per tick
         part=0.124, shut=-0.094, raise_=0.26,
         tilt=-0.071, nose=0.322)   # once in the air, roll the fingers under the tongs / dip the pivot end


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
        self.creep, self.seen, self.skew, self.lifted, self.held, self.redo = np.zeros(3), [], 0., False, False, False
        self.ease_up = 0.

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
        angle = float(np.arctan2(rel[0, 2], rel[2, 2]))        # opening, from the two handles' poses
        if self.force == 0 and not self.lifted and 10 < obs['t'] < 60:
            self.seen.append(angle)                            # untouched, the spring holds them at a known angle
            self.skew = np.mean(self.seen) - RESTING
        self.angle = angle - self.skew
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
                'felt': self.feels(obs['touch']), 'enough': self.squeezes >= 3, 'over_and_done': False}

    def feels(self, touch):
        """Thumb and at least one finger press on something. Without touch sensors we can only assume so."""
        return True if touch is None else bool(touch['Rth'] > .5 and max(touch['Rff'], touch['Rmf'], touch['Rrf']) > .5)

    def propose(self, s):
        shut = {'expect': {'shut': True}, 'within': 80}
        if s['up']:
            self.lifted = True
            if s['enough'] and not self.held:
                self.held = True
                return {'hold': {'act': 'hold', 'expect': {'over_and_done': True}, 'within': 60}}
            if s['enough']:                                    # still being asked to go on, so one squeeze did not count
                self.squeezes, self.held = 2, False
            if s['shut'] or not self.wide:
                return {'part': {'act': 'part', 'expect': {'part': True}, 'within': 140},
                        'part_wide': {'act': 'let', 'expect': {'part': True}, 'within': 140, 'want': .7}}
            return {'shut': {'act': 'shut', **shut}, 'bear_down': {'act': 'bear', **shut, 'want': .5},
                    'set_down': {'act': 'lower', 'expect': {'low': True}, 'within': 80, 'want': .6}}
        if s['low']:
            if self.redo:                                      # they rolled in the hand: let go, look again, take them afresh
                return {'let_go': {'act': 'above', 'expect': {'over': True}, 'within': 120}}
            if s['shut'] and s['felt']:
                return {'lift': {'act': 'lift', 'expect': {'up': True}, 'within': 60}}
            return {'grip': {'act': 'shut', **shut}, 'grip_hard': {'act': 'bear', **shut, 'want': .9},
                    'back_off': {'act': 'above', 'expect': {'over': True}, 'within': 120, 'want': .25}}
        if s['over']:
            return {'down': {'act': 'down', 'expect': {'low': True}, 'within': 80}}
        return {'above': {'act': 'above', 'expect': {'over': True}, 'within': 120}}

    def move(self, obs, bet):
        p, act = self.p, bet['act'] if bet else 'wait'
        if act in ('above', 'down'):
            if act == 'above':
                self.redo, self.ease_up = False, 0.
                self.spot, self.quat = self.place(0)
                self.spot_quat = self.quat
            self.goal = self.spot + [0, 0, .09 if act == 'above' else 0]
            self.force = 0.
            if act == 'down' and obs['touch'] and obs['touch']['Rth'] > 3:
                self.ease_up = min(.008, self.ease_up + .001)   # the thumb landed on something: carry the hand a little higher
            self.goal = self.goal + [0, 0, self.ease_up]
        elif act in ('shut', 'bear'):
            self.force = min(p['most'] * (1.5 if act == 'bear' else 1), self.force + p['gain'])
        elif act in ('part', 'let'):
            self.force = max(.5 if act == 'part' else .05, self.force - p['ease'])
        elif act == 'lower':
            self.goal, self.quat, self.redo = self.spot, self.spot_quat, True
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
