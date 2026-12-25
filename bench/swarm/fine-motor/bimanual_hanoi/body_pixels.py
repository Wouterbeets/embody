"""Bimanual Hanoi: the right hand moves the medium disc B to C, then the left hand moves the small disc A to C.

Grasp: a C-grip. Index and middle finger press one side of the disc and the thumb the other, with the hand tilted 45 degrees
so the post runs up past the edge of the palm. HANDS comes from solving that geometry offline from the
hand's own link sizes. The left hand is the right hand mirrored.

Unlike body.py this one can work with the discs out of sight. It finds the board once, from the known start layout. After that
a disc is on its first post, in the hand (the fingers feel it), or on post C, and sight only overrules that belief.
"""
import numpy as np
from scipy.spatial.transform import Rotation as R

DT, LAG, TURN_LAG = 0.02, 0.4, 0.55  # the arm trails its target by about this many seconds
POST = {'A': 0.208, 'B': 0.0, 'C': -0.208}
START = {'large': 'C', 'medium': 'B', 'small': 'A'}
FLOOR, HALF, POST_TOP = 0.036, 0.02475, 0.216   # above the base's origin
JOBS = [('R', 'medium', 'B', 1), ('L', 'small', 'A', 2)]   # arm, disc, from, discs already on C
FORCE = 5.0                         # thumb newtons asked for
USUAL = {'medium': (-0.005, -0.003, 0.007), 'small': (-0.004, 0.001, 0.006)}    # where a disc settles in the hand, metres, from practice
FAR = 0.04                          # metres between a sighting and our belief that count as a contradiction
DOUBT = 15                          # ticks a contradiction must last before sight wins
LAYOUT = ('base', 'large', 'medium', 'small')
STEADY = ('base', 'small')          # read best before the pick: 2.2 mm at worst over 25 practice starts, 3.4 with all four, 7.8 for a plain mean
YAW = {'R': 0.0, 'L': 0.45}         # the left arm goes weak over post A, so up there it turns the disc about the post
DEEPER = {'R': np.zeros(3), 'L': np.array([0.003, 0, 0])}    # metres. The left pinch slipped when aimed 5 mm short of the disc, never 8 mm beyond
SPREAD = 0.006                      # open fingers clear by more than the open thumb: sit off centre

HANDS = {
    'medium': dict(shut=[-0.084, 0.494, 0.997, 0.702, 0.179, 1.027, 0.183, 0.682, 0.001, 0.659, 0.804, 0.402, 1.276, 0.881, -0.169, 1.471],
        open=[-0.121, 0.256, 0.791, 0.623, 0.179, 0.79, 0.052, 0.63, 0.017, 0.471, 0.674, 0.357, 1.376, 1.143, -0.169, 0.814],
        squeeze=[0.003, 0.039, 0.027, 0.008, 0.0, 0.05, 0.027, 0.009, 0.0, 0.0, 0.0, 0.0, 0.01, -0.018, 0.042, 0.007],
        centre=[0.048, -0.037, 0.136], tilt=0.986),
    'small': dict(shut=[-0.236, 0.744, 0.888, 0.762, -0.001, 1.264, 0.037, 0.653, 0.431, 0.777, 0.812, 0.427, 1.376, 0.882, -0.032, 1.331],
        open=[-0.277, 0.498, 0.726, 0.726, -0.167, 1.056, -0.151, 0.711, 0.45, 0.611, 0.671, 0.358, 1.376, 1.143, -0.12, 1.088],
        squeeze=[0.004, 0.043, 0.026, 0.007, 0.0, 0.053, 0.027, 0.009, 0.0, 0.0, 0.0, 0.0, 0.011, -0.023, 0.043, 0.007],
        centre=[0.043, -0.019, 0.14], tilt=0.869),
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
    """Smooth reference for one hand. It steers the grip point, a spot between the fingertips, not the flange,
    so the hand can turn about the disc's axis while it moves. Commands lead by the arm's own lag."""

    def __init__(self, side, o):
        self.side = side
        self.p, self.r, self.c = o['pos'].copy(), R.from_quat(o['quat'], scalar_first=True), np.zeros(3)
        self.home = self.goal = self.p, self.r, self.c
        self.f = self.fgoal = np.clip(o['fingers'], 0, 0.263)
        self.speed, self.frate, self.squeeze, self.last = 0.3, 3.0, False, self.p

    def flange(self, goal=None):
        p, r, c = goal or (self.p, self.r, self.c)
        return p - r.apply(c)

    def aim(self, goal, speed):
        if np.linalg.norm(goal[2] - self.c) > 0.03:     # new grip point: same flange, other name
            self.p, self.c = self.flange() + self.r.apply(goal[2]), goal[2]
        self.goal, self.speed = goal, speed

    def tick(self):
        gap = self.goal[0] - self.p
        d = np.linalg.norm(gap)
        self.p = self.p + gap / max(d, 1e-9) * min(self.speed * DT, 4 * d * DT)
        turn = (self.goal[1] * self.r.inv()).as_rotvec()
        a = np.linalg.norm(turn)
        w = turn / max(a, 1e-9) * min(1.5, 4 * a)
        self.r = R.from_rotvec(w * DT) * self.r
        self.c = self.c + np.clip(self.goal[2] - self.c, -0.1 * DT, 0.1 * DT)
        self.f = self.f + np.clip(self.fgoal - self.f, -self.frate * DT, self.frate * DT)
        flange = self.flange()
        v, self.last = (flange - self.last) / DT, flange
        lead = R.from_rotvec(w * TURN_LAG) * self.r
        return np.r_[flange + LAG * v, lead.as_quat(scalar_first=True), self.f]


class Body:
    def reset(self, obs, world):
        self.arms = {s: Arm(s, obs[s]) for s in 'RL'}
        self.job, self.newtons, self.votes, self.near_once = 0, FORCE, [], False
        self.held, self.firm, self.where = {}, 0, None
        self.disc, self.doubt, self.place = {}, 0, {k: 'start' for k in START}
        self.at = None
        self.fresh(obs)

    # ---- what is where -------------------------------------------------
    def fresh(self, obs):
        """Find the board while nothing has moved, then say where each disc is: on its first post, in the hand, or on post C.
        Purpose: one belief per disc that holds while it is out of sight. Sight only overrules it (see `doubts`)."""
        ok = lambda k: obs.get('seen', {}).get(k, True)
        seen = {k.replace('hanoi_', '').replace('disk_', ''): v[0] for k, v in obs['things'].items() if ok(k)}
        if not self.near_once:                  # the start layout is known, so each reading is a vote for where the board is
            self.votes += [(k, p - self.start_spot(k)) for k, p in seen.items() if k in LAYOUT]
            votes = [v for k, v in self.votes if k in STEADY] or [v for _, v in self.votes] or \
                [v[0] for k, v in obs['things'].items() if k == 'hanoi_base']       # nothing in sight yet: take the unsure reading
            self.base = np.median(votes, 0)     # the median, because an arm in the way gives whole runs of readings that are centimetres off
        if self.job < len(JOBS):
            side, name, src, under = JOBS[self.job]
            if self.place[name] != 'hand' and self.firm > 8:
                self.place[name] = 'hand'
            elif self.place[name] == 'hand' and self.firm == 0:     # let go, or slipped: it falls down the post it is over
                gap = self.disc[name] - self.spot('C', POST_TOP)
                self.place[name] = 'C' if np.linalg.norm(gap[:2]) < 0.02 and gap[2] < 0 else 'start'
            self.disc[name] = self.believed(obs, side, name, under)
            self.doubts(seen.get(name), name, under)

    def believed(self, obs, side, name, under):
        if self.place[name] == 'hand':
            return self.in_hand(obs[side], side, name)
        if self.place[name] == 'C':
            return self.spot('C', FLOOR + HALF + 2 * HALF * under)
        return self.base + self.start_spot(name)

    def doubts(self, sight, name, under):
        """A disc seen more than FAR from where we believe it, for DOUBT ticks, is where it is seen. Then name the nearest known place."""
        wrong = sight is not None and np.linalg.norm(sight - self.disc[name]) > FAR
        self.doubt = self.doubt + 1 if wrong else 0
        if self.doubt >= DOUBT:
            near = lambda p: np.linalg.norm(sight - p) < FAR
            if near(self.base + self.start_spot(name)):
                self.place[name], self.firm = 'start', 0
            elif near(self.spot('C', FLOOR + HALF + 2 * HALF * under)):
                self.place[name], self.firm = 'C', 0
            self.disc[name] = sight

    def start_spot(self, name):
        """Where a thing starts, from the board's origin."""
        return np.array([0, 0, 0.]) if name == 'base' else np.array([0, POST[START[name]], FLOOR + HALF])

    def in_hand(self, o, side, name):
        c = np.array(HANDS[name]['centre']) * ([1, 1, 1] if side == 'R' else [1, -1, 1])
        return o['pos'] + R.from_quat(o['quat'], scalar_first=True).apply(c + self.held.get(name, self.usual(side, name)))

    def usual(self, side, name):
        return np.array(USUAL[name]) * ([1, 1, 1] if side == 'R' else [1, -1, 1])

    def spot(self, post, z):
        return self.base + np.array([0, POST[post], z])

    # ---- the state bets are judged on ------------------------------------
    def sense(self, obs):
        self.fresh(obs)
        self.obs = obs
        if self.job >= len(JOBS):
            return {'subject': 'hands', 'job': self.job, 'stage': 'done'}
        if self.at == 'retreat' and np.linalg.norm(self.off) > 0.12:
            self.job, self.firm, self.at = self.job + 1, 0, None
            return self.sense(obs)
        side, name, src, under = JOBS[self.job]
        h, o, arm = HANDS[name], obs[side], self.arms[side]
        disc = self.disc[name]
        rot = R.from_quat(o['quat'], scalar_first=True)
        in_hand = rot.inv().apply(disc - o['pos'])
        c = np.array(h['centre']) * ([1, 1, 1] if side == 'R' else [1, -1, 1])
        off = in_hand - c
        self.holding = self.at in ('lift', 'carry', 'lower', 'jiggle')      # one bad frame must not open the hand
        around = bool(np.linalg.norm(off) < (0.045 if self.firm else 0.025))
        lag = np.abs(o['fingers'] - arm.f)
        th, fi = lag[13:].max(), lag[:12].max()
        if obs['touch']:
            f = obs['touch']
            grip = f[side + 'th'] > 0.7 and max(f[side + x] for x in ('ff', 'mf', 'rf')) > 0.7
        else:
            grip = th > 0.06 and fi > 0.06
        squeezing = bool(np.allclose(arm.f, self.shut(side, name, self.newtons), atol=1e-3))
        self.firm = min(20, self.firm + 1) if squeezing and grip and around else max(0, self.firm - 3)
        if squeezing and grip and self.place[name] == 'start':
            self.held[name] = off       # the disc is still on its post, so the pick says how it sits in the hand; an error in the board's place cancels at post C
        self.off = off
        z = disc[2] - self.base[2]
        seat = FLOOR + HALF + 2 * HALF * under
        gap = np.linalg.norm(disc[:2] - self.spot('C', 0)[:2])
        at_goal = np.linalg.norm(o['pos'] - arm.flange(arm.goal)) < 0.008 and (rot.inv() * arm.goal[1]).magnitude() < 0.08
        return {'subject': 'hands', 'job': self.job, 'stage': 'work',
                'hovering': bool(at_goal and self.at == 'hover'),
                'around': around, 'gripped': self.firm > (0 if self.holding else 8),
                'risen': bool(z > FLOOR + HALF + 0.02), 'high': bool(z - HALF > POST_TOP + 0.008),
                'over': bool(gap < 0.005 and z - HALF > POST_TOP - 0.01),
                'threaded': bool(gap < 0.02 and z + HALF < POST_TOP),
                'seated': bool(gap < 0.03 and abs(z - seat) < 0.008),
                'open': bool(np.abs(arm.f - self.opened(side, name)).max() < 1e-3)}

    def shut(self, side, name, newtons):
        """Contact pose of the two fingers and thumb, plus the joint targets that press with this force."""
        h = HANDS[name]
        q = np.array(h['shut']) + newtons * np.array(h['squeeze'])
        q[8:12] = h['open'][8:12]       # the ring finger stays out of the way
        return mirrored(q, side)

    def opened(self, side, name):
        return mirrored(HANDS[name]['open'], side)

    # ---- bets --------------------------------------------------------------
    def propose(self, s):
        if s['stage'] == 'done':
            return None
        on = lambda act, within, **e: {'act': act, 'expect': dict(e, job=s['job']), 'within': within}
        if s['seated']:
            if not s['open']:
                return {'let-go': on('release', 60, open=True)}
            return {'back-off': {'act': 'retreat', 'expect': {'job': s['job'] + 1}, 'within': 120}}
        if s['gripped']:
            if s['threaded']:
                return {'press-down': on('lower', 120, seated=True), 'jiggle-down': dict(on('jiggle', 120, seated=True), want=.8)}
            if s['over']:
                return {'thread': on('lower', 90, threaded=True), 'jiggle': dict(on('jiggle', 120, threaded=True), want=.8)}
            if s['high']:
                return {'carry': on('carry', 200, over=True)}
            return {'lift': on('lift', 150, high=True)}
        if s['around'] and s['open']:
            return {'pinch': on('close', 80, gripped=True), 'pinch-hard': dict(on('close-hard', 80, gripped=True), want=.8)}
        if s['hovering']:
            return {'reach-in': on('approach', 120, around=True, open=True)}
        return {'hover': on('hover', 300, hovering=True)}

    # ---- moving ------------------------------------------------------------
    def grasp_pose(self, side, name, disc, up=0.0, off=None, spread=0.0, yaw=0.0):
        h = HANDS[name]
        rot = grip_frame(side, h['tilt'])
        c = np.array(h['centre']) * ([1, 1, 1] if side == 'R' else [1, -1, 1])
        c = c + (0 if off is None else off) + [spread, 0, 0]
        return disc + [0, 0, up], R.from_euler('z', yaw) * rot, c

    def move(self, obs, bet):
        if self.job < len(JOBS):
            side, name, src, under = JOBS[self.job]
            self.drive(side, name, src, under, bet['act'] if bet else None)
        if self.job == 0 and bet and bet['act'] in ('release', 'retreat'):   # the left hand gets ready early
            self.send_hover('L', 'small', 'A')
        if self.job >= 1:
            r = self.arms['R']
            r.aim((r.home[0] + [0, -0.12, 0], r.home[1], r.home[2]), 0.4)
        if self.job >= 2:
            self.arms['L'].aim(self.arms['L'].home, 0.4)
        return np.concatenate([self.arms['R'].tick(), self.arms['L'].tick()])

    def send_hover(self, side, name, src):
        arm = self.arms[side]
        arm.aim(self.grasp_pose(side, name, self.spot(src, FLOOR + HALF), up=0.21, spread=SPREAD, yaw=YAW[side]), 0.5)
        arm.fgoal = self.opened(side, name)

    def drive(self, side, name, src, under, act):
        arm, h = self.arms[side], HANDS[name]
        off = self.held.get(name, self.usual(side, name))
        self.at = act or self.at
        seat = FLOOR + HALF + 2 * HALF * under
        if act == 'hover':
            self.held.pop(name, None)
            self.send_hover(side, name, src)
        elif act == 'approach':
            arm.squeeze, self.where = False, None
            self.near_once = True
            arm.aim(self.grasp_pose(side, name, self.disc[name] + DEEPER[side], spread=SPREAD), 0.25)
        elif act in ('close', 'close-hard'):
            self.newtons = FORCE * (1.3 if act == 'close-hard' else 1)
            if self.where is None:      # aim once: following the disc while pushing it would drag it into the post
                self.where = self.disc[name] + DEEPER[side]
            arm.aim(self.grasp_pose(side, name, self.where), 0.1)
            touching = np.abs(arm.f - self.shut(side, name, 0)).max() < 1e-3 or arm.squeeze
            arm.squeeze = touching and (arm.squeeze or np.linalg.norm(self.obs[side]['pos'] - arm.flange(arm.goal)) < 0.004)
            arm.fgoal, arm.frate = self.shut(side, name, self.newtons if arm.squeeze else 0), 2.0
        elif act == 'lift':
            arm.aim(self.grasp_pose(side, name, self.spot(src, POST_TOP + HALF + 0.02), off=off, yaw=YAW[side]), 0.25)
        elif act == 'carry':
            arm.aim(self.grasp_pose(side, name, self.spot('C', POST_TOP + HALF + 0.02), off=off), 0.3)
        elif act in ('lower', 'jiggle'):
            goal = self.spot('C', seat + 0.001)
            if act == 'jiggle':
                a = self.obs['t'] * 0.35
                goal = goal + [0.005 * np.cos(a), 0.005 * np.sin(a), 0]
            arm.aim(self.grasp_pose(side, name, goal, off=off), 0.12)
        elif act == 'release':
            arm.fgoal, arm.frate = self.opened(side, name), 2.0
        elif act == 'retreat':
            arm.aim(self.grasp_pose(side, name, self.spot('C', seat), up=0.21, spread=SPREAD), 0.3)
