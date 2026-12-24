"""Pick up a camera with the left hand, point it at the logo, press the shutter with the right index finger.

Camera frame (body link_19): x along the box, +x is the free end; y up, the shutter is on +y near the -x end; z is the view axis.
Hand frame (flange): x along straight fingers, z out of the palm, y across the knuckles.
"""
import numpy as np
from scipy.spatial.transform import Rotation as Rot

CAM = 'link_19'
SHUTTER = np.array([-.105, .0625, -.031])          # middle of the shutter button, camera frame
LENS = np.array([.03, 0, .12])                     # the point that has to be in the target region
AIM = np.array([-.26, 0., 1.30 - .92])             # middle of where the region can be; z above the table. The logo is not observed.
HOLD = Rot.from_matrix(np.array([[0, 0, -1], [1, 0, 0], [0, -1, 0]], float))   # hand axes in camera axes: x=+y, y=-z, z=-x
REACH = Rot.from_matrix(np.array([[0, -1, 0], [0, 0, -1], [1, 0, 0]], float))  # right hand in camera axes while pressing: x=+z, y=-x, z=-y
UPRIGHT = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], float)                   # camera axes in the world when aimed, top up

# finger targets, each finger: spread, base, middle, tip. Left order is rf mf ff th, right order is ff mf rf th.
OPEN = np.r_[np.tile([0, .72, .30, .30], 3), 1.35, 1.10, -.18, -.16]
SHUT = np.r_[np.tile([0, 1.15, .95, .70], 3), 1.35, 1.10, .75, .55]
POINT = np.r_[0, 1.45, .05, .05, 0, .0, .0, .0, 0, .0, .0, .0, .30, 0, 0, 0]
TIP = np.array([.075, -.046, .1527])               # right index fingertip surface in the hand frame while pointing

GRASPS = {'end': (.144, -.034, .030), 'end_low': (.140, -.030, .040), 'end_back': (.148, -.036, .020)}
P = dict(v=.30, w=1.3, back=.12, roll=0.)


def q2r(q):
    return Rot.from_quat(q, scalar_first=True)


class Arm:
    """A smooth reference that leads the arm by its known lag (the controller is an overdamped spring)."""

    def __init__(self, o):
        self.p, self.r = o['pos'].copy(), q2r(o['quat'])
        self.v, self.w = np.zeros(3), np.zeros(3)

    def go(self, p, r, dt, v=.3, w=1.3, acc=1.5):
        def ease(err, top, old, a):
            n = np.linalg.norm(err)
            want = err * min(6., top / max(n, 1e-9))
            step = want - old
            return old + step * min(1., a * dt / max(np.linalg.norm(step), 1e-9))
        self.v = ease(p - self.p, v, self.v, acc)
        self.w = ease((r * self.r.inv()).as_rotvec(), w, self.w, acc * 4)
        self.p = self.p + self.v * dt
        self.r = Rot.from_rotvec(self.w * dt) * self.r
        return np.r_[self.p + .4 * self.v, (Rot.from_rotvec(.56 * self.w) * self.r).as_quat(scalar_first=True)]


class Body:
    def reset(self, obs, world):
        self.dt = world.dt
        self.arm = {s: Arm(obs[s]) for s in 'RL'}
        self.home = {s: (obs[s]['pos'].copy(), q2r(obs[s]['quat'])) for s in 'RL'}
        self.fingers = {'L': OPEN.copy(), 'R': POINT.copy()}
        self.goal = dict(self.home)
        self.floor = obs['table_z']
        self.seen, self.grasp, self.stuck = [], None, 0
        self.stage, self.since = 'look', 0
        self.start = obs['things'][CAM][0].copy()

    # ---- what the bets are judged on
    def sense(self, obs):
        p, q = obs['things'][CAM]
        r = q2r(q)
        self.cam = p, r
        L, R = obs['L'], obs['R']
        rel = r.inv().apply(L['pos'] - p)
        axis = r.apply([0, 0, 1.])
        want = AIM + [0, 0, self.floor]
        lens = p + r.apply(LENS)
        tip = R['pos'] + q2r(R['quat']).apply(TIP)
        gap = r.inv().apply(tip - (p + r.apply(SHUTTER)))
        if self.stage == 'look':
            self.seen.append((p, r.as_quat()))
        self.rel, self.gap = rel, gap
        near = lambda s, a=.012, b=.08: (np.linalg.norm(self.goal[s][0] - obs[s]['pos']) < a and
                                         (self.goal[s][1] * q2r(obs[s]['quat']).inv()).magnitude() < b)
        lag = np.abs(self.fingers['L'] - L['fingers'])
        return {'subject': 'body', 'stage': self.stage,
                'there': bool(near('L')), 'ready': bool(near('R')),
                'closed': bool(lag[[13, 14]].max() > .15 and lag[[1, 2, 5, 6, 9, 10]].max() > .15),
                'near_hand': bool(np.linalg.norm(rel - [.144, -.034, .03]) < .05),
                'up': bool(p[2] > self.start[2] + .05),
                'aimed': bool(np.degrees(np.arccos(np.clip(axis[0], -1, 1))) < 6 and
                              np.abs(lens - want)[0] < .05 and np.hypot(*(lens - want)[1:]) < .025),
                'over': bool(np.hypot(gap[0], gap[2]) < .008 and gap[1] < .035)}

    def propose(self, s):
        bet = lambda act, expect, within, **k: {'act': act, 'expect': expect, 'within': within, **k}
        if s['up'] and s['near_hand']:
            if not s['aimed']:
                return {'aim': bet('aim', {'aimed': True}, 260), 'aim_again': bet('aim', {'aimed': True}, 120, want=.5)}
            if not s['over']:
                return {'cover': bet('cover', {'over': True}, 250), 'cover_again': bet('cover', {'over': True}, 120, want=.5)}
            return {'press': bet('press', {'stage': 'done'}, 60), 'press_again': bet('press', {'stage': 'done'}, 60, want=.5)}
        if self.stage == 'look':
            return {'look': bet('look', {'stage': 'looked'}, 15)}
        if self.stage in ('looked', 'lost'):
            return {f'above_{g}': bet('above ' + g, {'there': True, 'stage': 'above'}, 200, want=1 - .1 * i) for i, g in enumerate(GRASPS)}
        if self.stage == 'above':
            return {'enter': bet('enter', {'there': True, 'stage': 'enter'}, 100)}
        if self.stage == 'enter':
            return {'close': bet('close', {'closed': True, 'stage': 'close'}, 45)}
        if self.stage == 'close':
            return {'lift': bet('lift', {'up': True, 'near_hand': True}, 90)}
        return {'reopen': bet('reopen', {'stage': 'looked'}, 40)}

    # ---- hands
    def held(self):
        g = np.array(GRASPS[self.grasp])
        p, r = self.spot
        return p + r.apply(g), r * HOLD

    def move(self, obs, bet):
        act = bet['act'] if bet else 'hold'
        new = act != getattr(self, 'act', None)
        self.act = act
        self.since = 0 if new else self.since + 1
        speed = {'L': (P['v'], P['w']), 'R': (.35, 1.5)}
        word = act.split()
        if word[0] == 'look':
            if self.since > 8:
                self.stage = 'looked'
                n = np.array([x[1] for x in self.seen])
                n *= np.sign(n @ n[0])[:, None]
                self.spot = np.mean([x[0] for x in self.seen], 0), Rot.from_quat(n.mean(0))
        elif word[0] == 'above':
            self.stage, self.grasp = 'above', word[1]
            p, r = self.held()
            self.goal['L'] = p - r.apply([0, 0, P['back']]), r
            self.fingers['L'] = OPEN.copy()
        elif word[0] == 'enter':
            self.stage, self.goal['L'] = 'enter', self.held()
            speed['L'] = .2, 1.
        elif word[0] == 'close':
            self.fingers['L'] = OPEN + (SHUT - OPEN) * min(1, self.since / 20)
            if self.since > 28:
                self.stage = 'close'
        elif word[0] == 'lift':
            p, r = self.held()
            self.goal['L'] = p + [0, 0, .10], r
        elif word[0] == 'reopen':
            self.fingers['L'] = OPEN.copy()
            if self.since > 25:
                self.stage = 'looked'
        elif word[0] in ('aim', 'cover', 'press'):
            self.keep_aim(obs)
            if word[0] != 'aim':
                self.shutter(obs, word[0])
        a = [np.r_[self.arm[s].go(*self.goal[s], self.dt, *speed[s]), self.fingers[s]] for s in 'RL']
        return np.concatenate(a)

    def keep_aim(self, obs):
        """Put the camera where it must be, given how it actually sits in the hand."""
        p, r = self.cam
        lr = q2r(obs['L']['quat'])
        if not hasattr(self, 'sit') or self.act == 'aim':
            now = r.inv().apply(obs['L']['pos'] - p), (r.inv() * lr)
            if hasattr(self, 'sit'):
                a, b = self.sit
                now = a + .1 * (now[0] - a), b * Rot.from_rotvec(.1 * (b.inv() * now[1]).as_rotvec())
            self.sit = now
        want = Rot.from_matrix(UPRIGHT) * Rot.from_rotvec([0, 0, P['roll']])
        lens = AIM + [0, 0, self.floor]
        self.goal['L'] = lens + want.apply(self.sit[0] - LENS), want * self.sit[1]

    def shutter(self, obs, how):
        p, r = self.cam
        hand = r * REACH
        spot = p + r.apply(SHUTTER)
        gap = .025 if how == 'cover' else -.015
        self.goal['R'] = spot + r.apply([0, gap, 0]) - hand.apply(TIP), hand
