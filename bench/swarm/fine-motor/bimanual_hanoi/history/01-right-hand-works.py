"""Bimanual Hanoi: the right hand moves the medium disc B to C, then the left hand moves the small disc A to C.

Grasp: a C-grip. Two fingers press one side of the disc and the thumb the other, with the hand tilted 45 degrees
so the post runs up past the edge of the palm. HANDS comes from solving that geometry offline from the
hand's own link sizes. The left hand is the right hand mirrored.
"""
import numpy as np
from scipy.spatial.transform import Rotation as R

DT, LAG = 0.02, 0.4                 # the arm follows its target like a first-order lag of 0.4 s
POST = {'A': 0.208, 'B': 0.0, 'C': -0.208}
START = {'large': 'C', 'medium': 'B', 'small': 'A'}
FLOOR, HALF, POST_TOP = 0.036, 0.02475, 0.216   # above the base's origin
JOBS = [('R', 'medium', 'B', 1), ('L', 'small', 'A', 2)]   # arm, disc, from, discs already on C
FORCE = 4.0                         # thumb newtons asked for
SPREAD = 0.006                      # open fingers clear by more than the open thumb: sit off centre

HANDS = {
    ('medium', 'fm'): dict(shut=[-0.185, 0.609, 0.774, 0.661, -0.072, 0.95, 0.393, 0.321, -0.068, 0.653, 0.711, 0.427, 1.207, 1.077, 0.23, 1.077],
        open=[-0.207, 0.672, 0.257, 0.237, -0.041, 0.883, 0.063, -0.009, -0.03, 0.718, 0.268, 0.127, 1.376, 1.143, -0.166, 1.198],
        squeeze=[0.004, 0.042, 0.027, 0.008, -0.0, 0.05, 0.028, 0.009, 0.0, 0.0, 0.0, 0.0, 0.011, -0.038, 0.034, 0.006],
        centre=[0.054, -0.013, 0.136], tilt=0.803),
    ('medium', 'mr'): dict(shut=[-0.353, 0.409, 0.84, 0.482, 0.067, 0.448, 0.937, 0.515, 0.182, 0.81, 0.407, 0.469, 1.254, 1.139, 0.672, 1.01],
        open=[-0.374, 0.565, 0.256, 0.143, 0.081, 0.577, 0.299, 0.159, 0.267, 0.776, 0.02, 0.07, 1.376, 1.143, 0.409, 1.699],
        squeeze=[0.0, 0.0, 0.0, 0.0, 0.0, 0.04, 0.028, 0.009, -0.004, 0.046, 0.027, 0.009, 0.01, -0.058, 0.02, -0.001],
        centre=[0.063, 0.009, 0.128], tilt=0.791),
    ('small', 'fm'): dict(shut=[-0.221, 0.631, 0.867, 0.595, -0.099, 0.915, 0.578, 0.235, 0.097, 0.542, 0.867, 0.58, 1.19, 0.906, 0.53, 0.717],
        open=[-0.235, 0.507, 0.581, 0.381, -0.07, 0.74, 0.38, 0.126, 0.145, 0.499, 0.573, 0.36, 1.345, 1.125, 0.07, 0.996],
        squeeze=[0.004, 0.043, 0.027, 0.008, -0.0, 0.05, 0.029, 0.009, 0.0, 0.0, 0.0, 0.0, 0.011, -0.043, 0.04, 0.009],
        centre=[0.059, -0.01, 0.135], tilt=0.803),
    ('small', 'mr'): dict(shut=[-0.223, 0.596, 0.865, 0.568, 0.195, 0.624, 0.982, 0.435, 0.27, 0.996, 0.467, 0.258, 1.074, 1.047, 0.759, 0.621],
        open=[-0.262, 0.594, 0.505, 0.358, 0.2, 0.629, 0.513, 0.204, 0.325, 0.979, 0.018, 0.059, 1.368, 1.143, 0.168, 0.875],
        squeeze=[0.0, 0.0, 0.0, 0.0, 0.0, 0.043, 0.028, 0.008, -0.004, 0.051, 0.028, 0.009, 0.01, -0.057, 0.028, 0.005],
        centre=[0.057, -0.003, 0.134], tilt=0.798),
}


def mirrored(q, side):
    q = np.array(q, float)
    if side == 'L':
        q[[0, 4, 8]] *= -1
        q = np.r_[q[8:12], q[4:8], q[0:4], q[12:]]      # the left hand lists ring, middle, index, thumb
    return q


def grip_frame(side, tilt):
    x = np.array([0, 1.0 if side == 'R' else -1.0, 0])
    z = np.array([np.sin(tilt), 0, -np.cos(tilt)])
    return R.from_matrix(np.c_[x, np.cross(z, x), z])


class Arm:
    """Smooth reference with lag feed-forward for one flange and its fingers."""

    def __init__(self, side, o):
        self.side = side
        self.home = o['pos'].copy(), R.from_quat(o['quat'], scalar_first=True)
        self.p, self.r = self.home
        self.f = np.clip(o['fingers'], 0, 0.263)
        self.goal, self.speed, self.fgoal, self.frate = self.home, 0.3, self.f.copy(), 3.0

    def tick(self):
        gap = self.goal[0] - self.p
        d = np.linalg.norm(gap)
        v = gap / max(d, 1e-9) * min(self.speed, 4 * d, d / DT)
        self.p = self.p + v * DT
        turn = (self.goal[1] * self.r.inv()).as_rotvec()
        a = np.linalg.norm(turn)
        w = turn / max(a, 1e-9) * min(1.5, 4 * a)
        self.r = R.from_rotvec(w * DT) * self.r
        self.f = self.f + np.clip(self.fgoal - self.f, -self.frate * DT, self.frate * DT)
        return np.r_[self.p + LAG * v, self.r.as_quat(scalar_first=True), self.f]


class Body:
    def reset(self, obs, world):
        self.arms = {s: Arm(s, obs[s]) for s in 'RL'}
        self.job, self.done, self.grip, self.bias, self.frames = 0, [], 'fm', None, []
        self.held = {}
        self.last = None
        self.fresh(obs)

    # ---- what is where -------------------------------------------------
    def fresh(self, obs):
        """All four objects start in a known arrangement, so averaging them gives the base and each tracker's bias."""
        seen = {k.replace('hanoi_', '').replace('disk_', ''): v[0] for k, v in obs['things'].items()}
        if not self.job and not self.held and not getattr(self, 'near_once', False):
            self.frames.append(np.array([seen[k] for k in ('base', 'large', 'medium', 'small')]))
            mean = np.mean(self.frames, 0)
            layout = np.array([[0, 0, 0]] + [[0, POST[START[k]], FLOOR + HALF] for k in ('large', 'medium', 'small')])
            self.base = (mean - layout).mean(0)
            self.bias = dict(zip(('base', 'large', 'medium', 'small'), mean - layout - self.base))
        self.disc = {k: seen[k] - self.bias[k] for k in ('large', 'medium', 'small')}

    def spot(self, post, z):
        return self.base + np.array([0, POST[post], z])

    # ---- the state bets are judged on ------------------------------------
    def sense(self, obs):
        self.fresh(obs)
        self.obs = obs
        if self.job >= len(JOBS):
            return {'subject': 'hands', 'job': self.job, 'stage': 'done'}
        side, name, src, under = JOBS[self.job]
        h, o, arm = HANDS[name, self.grip], obs[side], self.arms[side]
        disc = self.disc[name]
        rot = R.from_quat(o['quat'], scalar_first=True)
        in_hand = rot.inv().apply(disc - o['pos'])
        c = np.array(h['centre']) * ([1, 1, 1] if side == 'R' else [1, -1, 1])
        off = in_hand - c
        still = self.last is not None and np.linalg.norm(o['pos'] - self.last) < 0.03 * DT
        self.last = o['pos'].copy()
        around = bool(np.linalg.norm(off) < 0.025)
        lag = np.abs(o['fingers'] - arm.f)
        th, fi = lag[13:].max(), lag[:12].max()
        if obs['touch']:
            f = obs['touch']
            grip = f[side + 'th'] > 0.7 and max(f[side + x] for x in ('ff', 'mf', 'rf')) > 0.7
        else:
            grip = th > 0.06 and fi > 0.06
        squeezing = bool(np.allclose(arm.f, mirrored(np.array(h['shut']) + FORCE * np.array(h['squeeze']), side), atol=1e-3))
        if squeezing and grip and around and still:
            old = self.held.get(name, off)
            self.held[name] = old + 0.2 * (off - old)
        self.off = off
        z = disc[2] - self.base[2]
        seat = FLOOR + HALF + 2 * HALF * under
        gap = np.linalg.norm(disc[:2] - self.spot('C', 0)[:2])
        at_goal = np.linalg.norm(o['pos'] - arm.goal[0]) < 0.008 and (rot.inv() * arm.goal[1]).magnitude() < 0.08
        return {'subject': 'hands', 'job': self.job, 'stage': 'work', 'grip': self.grip,
                'hovering': bool(at_goal and self.at == 'hover') if hasattr(self, 'at') else False,
                'around': around, 'gripped': bool(squeezing and grip and around),
                'risen': bool(z > FLOOR + HALF + 0.02), 'high': bool(z - HALF > POST_TOP + 0.008),
                'over': bool(gap < 0.005 and z - HALF > POST_TOP - 0.01),
                'threaded': bool(gap < 0.02 and z + HALF < POST_TOP),
                'seated': bool(gap < 0.03 and abs(z - seat) < 0.008),
                'open': bool(np.abs(arm.f - self.opened(side, name)).max() < 1e-3),
                'away': bool(np.linalg.norm(off) > 0.12)}

    def opened(self, side, name):
        return mirrored(HANDS[name, self.grip]['open'], side)

    # ---- bets --------------------------------------------------------------
    def propose(self, s):
        if s['stage'] == 'done':
            return None
        on = lambda act, within, **e: {'act': act, 'expect': dict(e, job=s['job']), 'within': within}
        if s['seated']:
            if not s['open']:
                return {'let-go': on('release', 60, open=True)}
            return {'back-off': {'act': 'retreat', 'expect': {'job': s['job'] + 1}, 'within': 120, 'until': {'away': True}}}
        if s['gripped']:
            if s['threaded']:
                return {'press-down': on('lower', 120, seated=True), 'jiggle-down': dict(on('jiggle', 120, seated=True), want=.8)}
            if s['over']:
                return {'thread': on('lower', 90, threaded=True), 'jiggle': dict(on('jiggle', 120, threaded=True), want=.8)}
            if s['high']:
                return {'carry': on('carry', 200, over=True)}
            return {'lift': on('lift', 150, high=True)}
        if s['around'] and s['open']:
            return {'pinch': on('close', 45, gripped=True)}
        if s['hovering']:
            return {'reach-in': on('approach', 120, around=True, open=True)}
        return {'hover': on('hover', 300, hovering=True)}

    # ---- moving ------------------------------------------------------------
    def grasp_pose(self, side, name, disc, back=0.0, off=None, spread=0.0):
        h = HANDS[name, self.grip]
        rot = grip_frame(side, h['tilt'])
        c = np.array(h['centre']) * ([1, 1, 1] if side == 'R' else [1, -1, 1])
        c = c + (0 if off is None else off) + [spread, 0, back]
        return disc - rot.apply(c), rot

    def move(self, obs, bet):
        if self.job < len(JOBS):
            side, name, src, under = JOBS[self.job]
            self.drive(side, name, src, under, bet['act'] if bet else None)
        if self.job == 0 and bet and bet['act'] in ('release', 'retreat'):   # the left hand gets ready early
            self.send_hover('L', 'small', 'A')
        if self.job >= 1:
            r = self.arms['R']
            r.goal, r.speed = (r.home[0] + [0, -0.12, 0], r.home[1]), 0.4
        if self.job >= 2:
            self.arms['L'].goal = self.arms['L'].home
        return np.concatenate([self.arms['R'].tick(), self.arms['L'].tick()])

    def send_hover(self, side, name, src):
        arm = self.arms[side]
        arm.goal = self.grasp_pose(side, name, self.spot(src, FLOOR + HALF), back=0.18, spread=SPREAD)
        arm.speed, arm.fgoal = 0.5, self.opened(side, name)

    def drive(self, side, name, src, under, act):
        arm, h = self.arms[side], HANDS[name, self.grip]
        off = self.held.get(name, np.zeros(3))
        self.at = act or getattr(self, 'at', None)
        shut = mirrored(np.array(h['shut']) + FORCE * np.array(h['squeeze']), side)
        seat = FLOOR + HALF + 2 * HALF * under
        if act == 'hover':
            self.held.pop(name, None)
            self.send_hover(side, name, src)
        elif act == 'approach':
            self.near_once = True
            arm.goal, arm.speed = self.grasp_pose(side, name, self.disc[name], spread=SPREAD), 0.25
        elif act == 'close':
            arm.goal, arm.speed = self.grasp_pose(side, name, self.disc[name]), 0.1
            arm.fgoal, arm.frate = shut, 2.0
        elif act == 'lift':
            arm.goal, arm.speed = self.grasp_pose(side, name, self.spot(src, POST_TOP + HALF + 0.02), off=off), 0.25
        elif act == 'carry':
            arm.goal, arm.speed = self.grasp_pose(side, name, self.spot('C', POST_TOP + HALF + 0.02), off=off), 0.3
        elif act in ('lower', 'jiggle'):
            goal = self.spot('C', seat + 0.001)
            if act == 'jiggle':
                a = self.obs['t'] * 0.35
                goal = goal + [0.005 * np.cos(a), 0.005 * np.sin(a), 0]
            arm.goal, arm.speed = self.grasp_pose(side, name, goal, off=off), 0.12
        elif act == 'release':
            arm.fgoal, arm.frate = self.opened(side, name), 2.0
        elif act == 'retreat':
            arm.goal, arm.speed = self.grasp_pose(side, name, self.spot('C', seat), back=0.18, spread=SPREAD), 0.3
            if np.linalg.norm(self.off) > 0.13:
                self.job += 1
                self.last = None
