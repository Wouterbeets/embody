"""Fold a pair of glasses with one Allegro hand, then set them in the case.

One pointed finger sweeps each temple shut around its own hinge. The hand then closes over the folded
glasses, thumb on the lenses and fingers on the temples, so the grip itself keeps them folded.
"""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R

# Hand geometry, copied from panda_allegro.xml, in the frame of the flange sensor.
def quat(*q):
    return R.from_quat(q, scalar_first=True).as_matrix()


TURN = np.diag([-1., -1, 1])  # the sensor site is turned half a circle from the hand mount
PALM_P, PALM_R = TURN @ [-.05, 0, .03], TURN @ quat(.707, 0, -.707, 0)
FINGER = np.array([[0, 0, 1], [0, 1, 0], [0, 1, 0], [0, 1, 0]], float), np.array([[0, 0, .0164], [0, 0, .054], [0, 0, .0384]]), .019
THUMB = np.array([[-1, 0, 0], [0, 0, 1], [0, 1, 0], [0, 1, 0]], float), np.array([[-.027, .005, .0399], [0, 0, .0177], [0, 0, .0514]]), .035
HAND = {'ff': (np.array([0, .0435, -.001542]), quat(.999048, -.0436194, 0, 0), *FINGER),
        'mf': (np.array([0, 0, .0007]), np.eye(3), *FINGER),
        'rf': (np.array([0, -.0435, -.001542]), quat(.999048, .0436194, 0, 0), *FINGER),
        'th': (np.array([-.0182, .01933, -.04599]), quat(.477714, -.521334, -.521334, -.477714), *THUMB)}
SLOT = {'ff': slice(0, 4), 'mf': slice(4, 8), 'rf': slice(8, 12), 'th': slice(12, 16)}
LOW = np.array([-.47, -.196, -.174, -.227] * 3 + [.263, -.105, -.189, -.162])
HIGH = np.array([.47, 1.61, 1.709, 1.618] * 3 + [1.396, 1.163, 1.644, 1.719])


def tip(finger, angles):
    """Centre of the round fingertip in the flange frame."""
    p0, r0, axes, links, end = HAND[finger]
    p, r = PALM_P + PALM_R @ p0, PALM_R @ r0
    for i in range(4):
        r = r @ R.from_rotvec(axes[i] * angles[i]).as_matrix()
        p = p + r @ (links[i] if i < 3 else [0, 0, end])
    return p


def reach(finger, target, guess, prefer=.002):
    s = SLOT[finger]
    guess = np.clip(guess, LOW[s] + 1e-3, HIGH[s] - 1e-3)
    return least_squares(lambda a: np.r_[tip(finger, a) - target, prefer * (a - guess)], guess, bounds=(LOW[s], HIGH[s])).x


UP = [0, .1, 0, 0]                 # a finger out of the way
POINT = [0, 1.57, 0, 0]            # a finger pointing at the table
ASIDE = [.263, 0, 0, 0]            # the thumb out of the way
DOWN = R.from_quat([0, 1, 0, 0], scalar_first=True)
FOLDED, SHUT = 1.12, 1.2           # radians; the task asks for 1.1
CLEAR = .115                       # tip height for travelling over the glasses


def wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


class Body:
    def reset(self, obs, world):
        self.touch = obs['touch'] is not None
        self.dt, self.table = world.dt, obs['table_z']
        self.fingers = np.r_[UP, UP, UP, ASIDE]
        self.grip, self.closed, self.see = 0., False, None
        self.mode, self.best = 'fold', {}
        self.pinch_open = None

    # ---- what is where -------------------------------------------------------------------------
    def look(self, obs):
        p, q = obs['things']['glass']
        r = R.from_quat(q, scalar_first=True)
        m = r.as_matrix()
        out = -m[:, 2]                         # from the lenses toward the temple tips when open
        self.lean = np.arcsin(np.clip(m[2, 2], -1, 1))   # >0: lenses' top tips toward the temples
        self.yaw = np.arctan2(out[1], out[0])
        self.stand = m[2, 1]                   # 1 when the glasses stand upright
        e, l = np.array([np.cos(self.yaw), np.sin(self.yaw), 0]), np.array([-np.sin(self.yaw), np.cos(self.yaw), 0])
        self.e, self.l = e, l
        self.hinge = [p + m @ [-.1152, .0128, .0522], p + m @ [.1237, .0128, .0529]]
        self.plate = p + m @ [.004, -.016, .053]   # middle of the lenses
        self.foot = p + m @ [.004, -.0603, .053]
        self.fold = []
        for i, name in enumerate(('link_0', 'link_1')):
            rel = r.inv() * R.from_quat(obs['things'][name][1], scalar_first=True)
            self.fold.append(rel.as_rotvec()[1] * (-1, 1)[i])
        self.origin = p
        self.case = obs['things']['open_box'][0]
        self.case_yaw = R.from_quat(obs['things']['open_box'][1], scalar_first=True).as_euler('xyz')[2]
        self.pos, self.rot = obs['R']['pos'], R.from_quat(obs['R']['quat'], scalar_first=True)
        self.q = obs['R']['fingers']
        self.feel = obs['touch']

    def tipw(self, f):
        return self.pos + self.rot.apply(tip(f, self.q[SLOT[f]]))

    def side(self, i):
        return self.l * (1, -1)[i]             # outward from temple i

    def spot(self, i, angle, r, gap):
        """Where the pushing fingertip goes: outside temple i, r from its hinge, when the temple is at `angle`."""
        along = np.cos(angle) * self.e - np.sin(angle) * self.side(i)
        outward = np.cos(angle) * self.side(i) + np.sin(angle) * self.e
        return self.hinge[i] + r * along + gap * outward

    # ---- bets ----------------------------------------------------------------------------------
    def sense(self, obs):
        self.look(obs)
        s = {'subject': 'hand'}
        for i in (0, 1):
            f = self.tipw(('rf', 'ff')[i])
            a, d = self.fold[i], f - self.hinge[i]
            along = np.cos(a) * self.e - np.sin(a) * self.side(i)
            outward = np.cos(a) * self.side(i) + np.sin(a) * self.e
            s[f'shut{i}'] = bool(a > SHUT)
            s[f'beside{i}'] = bool(f[2] - self.table < .045 and 0 < d @ outward < .06 and .04 < d @ along < .22)
        s['folded'] = bool(min(self.fold) > FOLDED)
        s['stands'] = bool(self.stand > .5)
        tips = {f: self.tipw(f) for f in SLOT}
        between = (tips['mf'] - self.plate) @ self.e > .01 and (tips['th'] - self.plate) @ self.e < 0
        low = tips['mf'][2] - self.table < .06
        s['astride'] = bool(between and low and abs((tips['mf'] - self.plate) @ self.l) < .03)
        lag = np.abs(self.fingers - self.q)
        if self.touch:
            s['gripped'] = bool(self.closed and self.feel['Rth'] > .5 and
                                self.feel['Rff'] + self.feel['Rmf'] + self.feel['Rrf'] > .5)
        else:
            s['gripped'] = bool(self.closed and self.grip >= 1 and lag[SLOT['mf']][1:].max() > .12 and between)
        s['risen'] = bool(self.foot[2] - self.table > .1)
        d = self.origin - self.case
        s['over'] = bool(np.abs(d[:2]).max() < .10)
        s['inside'] = bool(np.abs(d[:2]).max() < .13 and -.045 < d[2] < .024)
        s['t100'] = obs['t'] // 100
        return s

    def propose(self, s):
        if s['inside']:
            return {'rest': {'act': 'rest', 'expect': {'t100': -1}, 'within': 60}}
        if self.closed and s['gripped']:
            if s['over']:
                return {'lower': {'act': 'lower', 'expect': {'inside': True}, 'within': 120}}
            if s['risen']:
                return {'carry': {'act': 'carry', 'expect': {'over': True}, 'within': 200}}
            return {'lift': {'act': 'lift', 'expect': {'risen': True}, 'within': 100}}
        for i in (1, 0):
            if not s[f'shut{i}'] and not (s['folded'] and s['astride']):
                if s[f'beside{i}']:
                    return {f'sweep{i}': {'act': f'sweep{i}', 'expect': {f'shut{i}': True}, 'within': 200},
                            f'sweep{i}_near': {'act': f'sweep{i}_near', 'expect': {f'shut{i}': True}, 'within': 200, 'want': .9}}
                return {f'drop{i}': {'act': f'drop{i}', 'expect': {f'beside{i}': True}, 'within': 150}}
        if s['astride']:
            return {'pinch': {'act': 'pinch', 'expect': {'gripped': True}, 'within': 50}}
        return {'straddle': {'act': 'straddle', 'expect': {'astride': True}, 'within': 150}}

    # ---- moving --------------------------------------------------------------------------------
    def drive(self, pos, rot, speed=.35, spin=1.5):
        """The arm behaves like a slow spring (0.4 s), so ask for a point ahead of it to get the speed we want."""
        v = 6 * (pos - self.pos)
        v *= min(1, speed / (np.linalg.norm(v) + 1e-9))
        w = 5 * (rot * self.rot.inv()).as_rotvec()
        w *= min(1, spin / (np.linalg.norm(w) + 1e-9))
        q = (R.from_rotvec(.565 * w) * self.rot).as_quat(scalar_first=True)
        return np.r_[self.pos + .4 * v, q]

    def hand(self, yaw, pitch=0):
        return R.from_euler('z', yaw) * R.from_euler('y', pitch) * DOWN

    def carry_tip(self, f, angles, goal, rot, **kw):
        """Flange command that puts fingertip f at goal, passing over things on the way."""
        here = self.tipw(f)
        if np.linalg.norm((goal - here)[:2]) > .025 and not kw.pop('direct', False):
            goal = np.r_[goal[:2], self.table + CLEAR]
            if here[2] < self.table + CLEAR - .03:
                goal[:2] = here[:2]
        kw.pop('direct', None)
        return self.drive(goal - rot.apply(tip(f, angles)), rot, **kw)

    def move(self, obs, bet):
        act = bet['act'] if bet else 'hold'
        name, i = act.split('_')[0], None
        if name[:-1] in ('drop', 'sweep'):
            name, i = name[:-1], int(name[-1])
        if name in ('drop', 'sweep'):
            self.closed, self.grip = False, 0
            f = ('rf', 'ff')[i]
            self.fingers = np.r_[UP, UP, UP, ASIDE]
            self.fingers[SLOT[f]] = POINT
            rot, r = self.hand(self.yaw), .10 if act.endswith('near') else .15
            a = self.fold[i]
            if name == 'drop':
                goal = self.spot(i, a, r, .035)
                goal[2] = self.table + .018
                arm = self.carry_tip(f, POINT, goal, rot)
            else:
                goal = self.spot(i, a + .25, r, .012)
                goal[2] = self.table + .018
                arm = self.carry_tip(f, POINT, goal, rot, direct=True, speed=.08)
        elif name in ('straddle', 'pinch'):
            rot = self.hand(self.yaw)
            opened, thumb = [0, 1.15, .1, .1], [1.396, 1.0, .1, 1.2]
            if name == 'straddle':
                self.closed, self.grip = False, 0
                self.fingers = np.r_[opened, opened, opened, thumb]
                goal = self.plate - .025 * self.e
                goal[2] = self.table + .035
                arm = self.carry_tip('th', thumb, goal, rot)
                self.anchor = None
            else:
                self.closed, self.grip = True, min(1, self.grip + .04)
                shut = [0, 1.6, .5, .3]
                self.fingers = np.r_[[np.array(opened) + self.grip * (np.array(shut) - opened)] * 3].ravel()
                self.fingers = np.r_[self.fingers, np.array(thumb) + self.grip * np.array([0, 0, .5, .2])]
                if self.anchor is None:
                    self.anchor = self.pos.copy()
                arm = self.drive(self.anchor, rot)
        else:
            if name == 'lift':
                goal = self.pos + [0, 0, .05]
                rot = self.rot
            elif name == 'carry':
                d = self.case - self.origin
                goal = self.pos + np.r_[d[:2], self.table + .125 - self.foot[2]]
                rot = self.hand(self.case_yaw)
            elif name == 'lower':
                d = self.case - self.origin
                goal = self.pos + np.r_[d[:2], d[2] + .012]
                rot = self.hand(self.case_yaw)
            else:
                goal, rot = self.pos, self.rot
            arm = self.drive(goal, rot, speed=.25)
        return np.r_[arm, np.clip(self.fingers, LOW, HIGH)]
