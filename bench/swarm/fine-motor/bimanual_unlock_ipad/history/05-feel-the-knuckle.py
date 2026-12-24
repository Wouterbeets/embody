"""Hold an iPad by its bottom edge with the left hand, lift it off its stand, and type 1-2-3 with the right index finger.

Everything here comes from obs: flange poses, finger angles, tracked object poses, and touch when it is switched on.
Lengths are read off the hand and tablet XML. Tablet frame: x runs from digit 1 to digit 3, y from home button to top,
z out of the glass.
"""
import numpy as np
from scipy.spatial.transform import Rotation

DT, CODE = 0.02, (1, 2, 3)
LAG_POS, LAG_ROT = 0.40, 0.56          # the arm controller is overdamped; it trails a moving target by about this long
TIP = 0.012                            # fingertip radius
GLASS = 0.013                          # glass above the tablet's own origin
ROLL, ALOFT = 40, np.array([-.17, .33, .25])   # where the held tablet goes: x, y, height over the table
PALM, PALM_AT = np.array([[0, 0, 1.], [0, -1, 0], [1, 0, 0]]), np.array([.05, 0, .03])

FLAT = np.r_[np.zeros(12), .263, 0, 0, 0]
POINT = FLAT.copy(); POINT[1:4] = .5, .7, .3
OPEN = np.r_[np.tile([0, 1.05, .35, .1], 3), 1.396, .75, .0, .25]
SHUT = np.r_[np.tile([0, 1.60, .35, .1], 3), 1.396, .46, .45, 1.10]
HARD = np.r_[np.tile([0, 1.61, .60, .2], 3), 1.396, .46, .70, 1.30]


def turn(axis, angle):
    return Rotation.from_rotvec(np.asarray(axis, float) * angle).as_matrix()


def index_tip(q):
    """Centre of the round end of the right index finger in the flange frame."""
    r = Rotation.from_quat([.999048, -.0436194, 0, 0], scalar_first=True).as_matrix() @ turn([0, 0, 1], q[0])
    p = np.array([0, .0435, -.001542]) + r @ [0, 0, .0164]
    for angle, length in zip(q[1:4], (.054, .0384, .029)):
        r = r @ turn([0, 1, 0], angle)
        p = p + r @ [0, 0, length]
    return PALM @ p + PALM_AT


def matrix(quat):
    return Rotation.from_quat(quat, scalar_first=True).as_matrix()


class Arm:
    """A rate-limited plan, sent ahead of itself by the controller's own lag."""

    def __init__(self, pos, quat):
        self.pos, self.rot = np.array(pos), Rotation.from_quat(quat, scalar_first=True)
        self.v, self.w = np.zeros(3), np.zeros(3)

    def toward(self, pos, rot, speed, spin=1.5):
        def ease(gap, now, top, accel):
            size = np.linalg.norm(gap)
            want = gap / max(size, 1e-9) * min(top, size / .08, (2 * .7 * accel * size) ** .5)
            step = want - now
            return now + step * min(1, accel * DT / max(np.linalg.norm(step), 1e-9))
        self.v = ease(np.asarray(pos) - self.pos, self.v, speed, 3.0)
        self.w = ease((Rotation.from_matrix(rot) * self.rot.inv()).as_rotvec(), self.w, spin, 12.0)
        self.pos = self.pos + self.v * DT
        self.rot = Rotation.from_rotvec(self.w * DT) * self.rot

    def command(self):
        ahead = Rotation.from_rotvec(self.w * LAG_ROT) * self.rot
        return np.r_[self.pos + self.v * LAG_POS, ahead.as_quat(scalar_first=True)]


class Body:
    def reset(self, obs, world):
        self.arm = {s: Arm(obs[s]['pos'], obs[s]['quat']) for s in 'RL'}
        self.fingers = {'R': POINT.copy(), 'L': OPEN.copy()}
        self.typed, self.finished, self.phase, self.since = 0, 0, None, 0
        self.held = self.giveup = self.touching = False
        self.tries, self.seen, self.still_for = 0, None, 0
        self.table = obs['table_z']
        self.look(obs)
        self.home = self.pad_pos.copy()
        self.home_rot = self.pad_rot.copy()
        self.quiet = np.zeros(4)

    # ---- senses
    def look(self, obs):
        pos, quat = obs['things']['ipad_body']
        keys = np.array([obs['things'][f'btn_{k}'][0] for k in CODE])
        rot = Rotation.from_quat(quat, scalar_first=True)
        if self.seen is None:
            self.seen = [pos.copy(), rot, keys]
            self.stand = obs['things']['ipad_stand'][0]
        # The stand never moves, so if it seems to, the eyes are noisy and everything they say needs averaging.
        self.sharp &= bool(np.linalg.norm(obs['things']['ipad_stand'][0] - self.stand) < 1e-5)
        a = 1.0 if self.sharp else .15
        self.seen[0] = self.seen[0] + a * (pos - self.seen[0])
        self.seen[1] = Rotation.from_rotvec(a * (rot * self.seen[1].inv()).as_rotvec()) * self.seen[1]
        self.seen[2] = self.seen[2] + a * (keys - self.seen[2])
        self.pad_pos, self.pad_rot, self.keys = self.seen[0], self.seen[1].as_matrix(), self.seen[2]

    sharp = True

    def grip(self, obs):
        """Is the tablet between thumb and fingers? Newtons if there is touch, else fingers stopped short of target."""
        if obs['touch']:
            t = obs['touch']
            return t['Lth'] > .3 and sum(t['L' + f] > .15 for f in ('ff', 'mf', 'rf')) >= 2
        lag = self.fingers['L'] - obs['L']['fingers']
        return lag[13:].sum() > .15 and sum(lag[4 * i + 1:4 * i + 4].sum() > .12 for i in range(3)) >= 2

    def pressing(self, obs):
        if obs['touch']:
            return obs['touch']['Rff'] > .05
        # The knuckle bends back first. The outer joints bend the other way, so summing them hides the touch.
        lag = self.fingers['R'][:4] - obs['R']['fingers'][:4]
        return float((lag - self.quiet)[1]) > .012

    def tip(self, obs):
        r = matrix(obs['R']['quat'])
        return obs['R']['pos'] + r @ index_tip(obs['R']['fingers'])

    def sense(self, obs):
        self.look(obs)
        self.since += 1
        out = self.pad_rot[:, 2]
        flange = matrix(obs['L']['quat']).T @ (self.pad_pos - obs['L']['pos'])
        want = self.left_goal(0)[0]
        near = lambda goal, tol: bool(np.linalg.norm(obs['L']['pos'] - goal) < tol)
        k = min(self.typed, 2)
        gap = self.tip(obs) - self.keys[k]
        height = float(gap @ out) - TIP
        aside = float(np.linalg.norm(gap - (gap @ out) * out))
        if self.phase in ('beside', 'slide') and not self.held:
            self.home, self.home_rot = self.pad_pos.copy(), self.pad_rot.copy()
        shutting = self.phase in ('close', 'close hard', 'lift')
        gripped = shutting and self.since > 8 and self.grip(obs)
        up = float((self.pad_pos - self.home)[2])
        self.held |= self.phase == 'lift' and up > .035
        still = bool(np.linalg.norm(self.arm['R'].v) < .01 and np.linalg.norm(self.arm['L'].v) < .01)
        self.height = height
        if self.phase in ('press', 'press deep') and self.since > 2 and self.pressing(obs):
            self.touching = True
        if self.phase == 'hover' and aside < .008:
            lag = self.fingers['R'][:4] - obs['R']['fingers'][:4]
            self.quiet = self.quiet + .2 * (lag - self.quiet)
        return {'subject': 'hands', 'tries': self.tries, 'beside': near(self.left_goal(-.12)[0], .02),
                'around': near(want, .008), 'gripped': bool(gripped), 'held': self.held,
                'lifted': self.held, 'giveup': self.giveup, 'typed': self.typed,
                'over': bool(aside < .006 and .015 < height < .045 and still), 'touching': self.touching,
                'clear': height > .015, 'finished': self.finished}

    # ---- bets
    def propose(self, s):
        if not s['held'] and not s['giveup']:
            if s['gripped'] and self.phase in ('close', 'close hard'):
                return {'lift': dict(act='lift', expect={'lifted': True}, within=90)}
            if s['around']:
                return {'close': dict(act='close', expect={'gripped': True}, within=40),
                        'close hard': dict(act='close hard', expect={'gripped': True}, within=40, want=.9)}
            if s['beside']:
                return {'slide on': dict(act='slide', expect={'around': True}, within=90)}
            return {'go beside': dict(act='beside', expect={'beside': True}, within=130)}
        if s['typed'] == len(CODE):
            return None
        if s['touching']:
            return {'leave': dict(act='leave', expect={'touching': False}, within=60)}
        if s['over']:
            return {'press': dict(act='press', expect={'touching': True}, within=40),
                    'press deep': dict(act='press deep', expect={'touching': True}, within=60, want=.9)}
        return {'hover': dict(act='hover', expect={'over': True}, within=150)}

    # ---- motion
    def left_goal(self, slide, aloft=False):
        """Flange pose that has the tablet's bottom edge between thumb and fingers, `slide` metres short.
        Aloft, the tablet is also rolled to face up more, so that the right wrist stays clear of its joint limit."""
        rot, at = self.home_rot, self.home
        if aloft:
            rot, at = turn([0, 1, 0], np.radians(ROLL)) @ rot, ALOFT + [0, 0, self.table]
        r = np.column_stack([-rot[:, 2], -rot[:, 0], rot[:, 1]])
        edge = at + rot @ [0, -.075 + slide, -.0013]
        return edge - r @ [.0385, 0, 0], r

    def right_goal(self, height, k):
        r = np.column_stack([-self.pad_rot[:, 0], self.pad_rot[:, 1], -self.pad_rot[:, 2]])
        return self.keys[k] + self.pad_rot[:, 2] * (TIP + height) - r @ index_tip(self.fingers['R']), r

    def move(self, obs, bet):
        act = bet['act'] if bet else 'rest'
        if act != self.phase:
            self.phase, self.since = act, 0
        L, R = self.arm['L'], self.arm['R']
        if act == 'beside':
            self.fingers['L'] = OPEN
            L.toward(*self.left_goal(-.12), .45)
        elif act == 'slide':
            L.toward(*self.left_goal(0), .25)
        elif act in ('close', 'close hard'):
            self.fingers['L'] = SHUT if act == 'close' else HARD
            L.toward(*self.left_goal(0), .1)
        elif act == 'lift' or self.held:
            L.toward(*self.left_goal(0, aloft=True), .25)
        else:
            L.toward(L.pos, L.rot.as_matrix(), .1)
        self.settled = self.held and np.linalg.norm(L.v) < .01 and np.linalg.norm(L.pos - self.left_goal(0, True)[0]) < .01
        self.still_for = self.still_for + 1 if self.settled else 0
        k = min(self.typed, 2)
        if act == 'press':
            R.toward(*self.right_goal(-.02, k), .10)
        elif act == 'press deep':
            R.toward(*self.right_goal(-.04, k), .10)
        elif act == 'leave':
            R.toward(*self.right_goal(.03, k), .4)
            if self.height > .015:
                self.touching = False
                self.typed += 1
        else:
            high = .03 if self.still_for > (3 if self.sharp else 15) else .09
            R.toward(*self.right_goal(high, k), .45)
        return np.concatenate([R.command(), self.fingers['R'], L.command(), self.fingers['L']])
