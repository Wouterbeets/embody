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
OPEN = np.r_[np.tile([0, .60, .15, .20], 3), 1.35, .10, -.18, -.16]
SHUT = np.r_[np.tile([0, 1.15, .95, .70], 3), 1.35, 1.10, .75, .55]
POINT = np.r_[0, 1.45, .05, .05, 0, .0, .0, .0, 0, .0, .0, .0, .30, 0, 0, 0]
TIP = np.array([.075, -.046, .1527])               # right index fingertip surface in the hand frame while pointing

GRASPS = {'end': (.144, -.034, .030), 'end_low': (.140, -.030, .040), 'end_back': (.148, -.036, .020)}
P = dict(v=.30, w=1.3, back=.12)
ROLL = {'aim': 1.0, 'aim_flatter': .65, 'aim_steeper': 1.35}       # free turn about the view axis; the wrist runs out below about .4
AROUND = [(0, 0), (0, 0), (.010, 0), (-.010, 0), (0, .010), (0, -.010), (.014, .014), (-.014, -.014), (.014, -.014), (-.014, .014)]  # where to press next
TILTS = [(0, 0), (.07, 0), (-.07, 0), (0, .07), (0, -.07)]         # how to re-aim if the button was felt but took no picture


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
        self.fingers = {'L': OPEN.copy(), 'R': POINT.copy()}
        self.goal = {s: (obs[s]['pos'].copy(), q2r(obs[s]['quat'])) for s in 'RL'}
        self.floor = obs['table_z']
        self.start = obs['things'][CAM][0].copy()
        self.seen, self.grasp, self.sit, self.act, self.last = [], None, None, None, obs['L']['pos']
        self.touched, self.stage, self.since, self.aimed, self.tries, self.tilt = False, 'look', 0, False, 0, 0
        self.roll, self.depth = ROLL['aim'], .022

    def watch(self, obs):
        """Where is the camera? On the table: where the eyes say. In the hand: where the hand says, given how it was
        last seen to sit in the hand while the hand was slow. Joint angles are sharp and prompt; eyes are neither."""
        p, q = obs['things'][CAM]
        r, L = q2r(q), obs['L']
        lr, slow = q2r(L['quat']), np.linalg.norm(L['pos'] - self.last) < .0008
        self.last = L['pos'].copy()
        if self.stage == 'look':
            self.seen.append((p, r.as_quat()))
        self.eye = p, r
        if self.stage != 'close':
            self.sit = None
            return p, r
        now = r.inv().apply(L['pos'] - p), r.inv() * lr
        if self.sit is None:
            self.sit = now
        elif slow:
            a, b = self.sit
            self.sit = a + .05 * (now[0] - a), b * Rot.from_rotvec(.05 * (b.inv() * now[1]).as_rotvec())
        r = lr * self.sit[1].inv()
        return L['pos'] - r.apply(self.sit[0]), r

    # ---- what the bets are judged on
    def sense(self, obs):
        self.cam = p, r = self.watch(obs)
        L, R = obs['L'], obs['R']
        off = np.degrees(np.arccos(np.clip(r.apply([0, 0, 1.]) @ self.view(), -1, 1)))
        miss = np.linalg.norm(p + r.apply(LENS) - AIM - [0, 0, self.floor])
        self.aimed = bool(off < (5 if self.aimed else 3) and miss < (.03 if self.aimed else .02))
        tip = R['pos'] + q2r(R['quat']).apply(TIP)
        self.gap = gap = r.inv().apply(tip - (p + r.apply(SHUTTER)))
        near = lambda s, a=.012, b=.08: (np.linalg.norm(self.goal[s][0] - obs[s]['pos']) < a and
                                         (self.goal[s][1] * q2r(obs[s]['quat']).inv()).magnitude() < b)
        lag = np.abs(self.fingers['L'] - L['fingers'])
        if obs['touch']:
            t = obs['touch']
            grip = t['Lth'] > 2 and sum(t['L' + f] > 1 for f in ('ff', 'mf', 'rf')) >= 2
            felt = t['Rff'] > .3
        else:
            grip = lag[[13, 14]].max() > .15 and lag[[1, 2, 5, 6, 9, 10]].max() > .15
            felt = gap[1] < -.004
        self.rel = r.inv().apply(L['pos'] - p)
        seen = self.eye[1].inv().apply(L['pos'] - self.eye[0])
        return {'subject': 'body', 'stage': self.stage, 'there': bool(near('L')),
                'grip': bool(grip), 'with_hand': bool(np.linalg.norm(seen - [.13, -.03, .05]) < .10),
                'up': bool(p[2] > self.start[2] + .05), 'aimed': self.aimed,
                'over': bool(np.hypot(gap[0], gap[2]) < .020 and gap[1] < .035), 'felt': bool(felt), 'tries': self.tries}

    def view(self):
        a, b = TILTS[self.tilt % len(TILTS)]
        v = np.array([1., a, b])
        return v / np.linalg.norm(v)

    def propose(self, s):
        bet = lambda act, expect, within, **k: {'act': act, 'expect': expect, 'within': within, **k}
        if self.stage == 'close' and s['up'] and s['with_hand']:
            if not s['aimed']:
                return {'aim': bet('aim', {'aimed': True}, 220), 'aim_flatter': bet('aim_flatter', {'aimed': True}, 150, want=.8), 'aim_steeper': bet('aim_steeper', {'aimed': True}, 150, want=.8)}
            if not s['over']:
                return {'cover': bet('cover', {'over': True}, 200), 'cover_longer': bet('cover', {'over': True}, 120, want=.6)}
            # the episode ends when the picture is taken, so living to see the next press is itself a miss
            return {f'press_{s["tries"]}': bet(f'press {s["tries"]}', {'stage': 'photo'}, 40)}
        if self.stage == 'look':
            return {'look': bet('look', {'stage': 'looked'}, 15)}
        if self.stage in ('looked', 'lost'):
            return {f'above_{g}': bet('above ' + g, {'there': True, 'stage': 'above'}, 200, want=1 - .1 * i) for i, g in enumerate(GRASPS)}
        if self.stage == 'above':
            return {'enter': bet('enter', {'there': True, 'stage': 'enter'}, 100)}
        if self.stage == 'enter':
            return {'close': bet('close', {'grip': True, 'stage': 'close'}, 45)}
        if self.stage == 'close' and self.act != 'lift':
            return {'lift': bet('lift', {'up': True, 'with_hand': True}, 90)}
        return {'reopen': bet('reopen', {'stage': 'looked'}, 60)}

    # ---- hands
    def held(self):
        g = np.array(GRASPS[self.grasp])
        p, r = self.spot
        return p + r.apply(g), r * HOLD

    def move(self, obs, bet):
        act = bet['act'] if bet else 'hold'
        new = act != self.act
        self.act = act
        if new and act.startswith('press'):
            self.touched = False
        self.since = 0 if new else self.since + 1
        speed = {'L': (P['v'], P['w']), 'R': (.35, 1.5)}
        word = act.split()
        if word[0] == 'look':
            if self.since > 8:
                self.settle()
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
            self.goal['L'] = self.goal['L'][0] + [0, 0, .003 * (self.since < 50)], self.goal['L'][1]
            if self.since == 40:
                self.stage, self.seen, self.since = 'look', [], 40
            if self.since > 52:
                self.settle()
        elif word[0] in ROLL or word[0] in ('cover', 'press'):
            self.roll = ROLL.get(word[0], self.roll)
            self.keep_aim()
            if word[0] == 'press' and self.since == 38:
                self.tries += 1
                self.tilt += self.touched
            self.touched = word[0] == 'press' and (self.touched or self.felt(obs))
            if word[0] == 'press':     # push further each tick; with a feeling fingertip, stop where it lands
                deepest = -.015 if self.tries == 0 else -.035
                if self.since == 0 or not (obs['touch'] and self.touched):
                    self.depth = max(deepest, .022 - .0025 * self.since)
            self.shutter('aim' if word[0] in ROLL else word[0])
        a = [np.r_[self.arm[s].go(*self.goal[s], self.dt, *speed[s]), self.fingers[s]] for s in 'RL']
        return np.concatenate(a)

    def settle(self):
        n = np.array([x[1] for x in self.seen])
        n *= np.sign(n @ n[0])[:, None]
        self.stage, self.spot = 'looked', (np.mean([x[0] for x in self.seen], 0), Rot.from_quat(n.mean(0)))

    def felt(self, obs):
        return obs['touch']['Rff'] > .3 if obs['touch'] else self.gap[1] < -.004

    def keep_aim(self):
        """Put the camera where it must be, given how it actually sits in the hand."""
        want = Rot.align_vectors(self.view()[None], [[1, 0, 0]])[0] * Rot.from_matrix(UPRIGHT) * Rot.from_rotvec([0, 0, self.roll])
        self.want = want
        self.goal['L'] = AIM + [0, 0, self.floor] + want.apply(self.sit[0] - LENS), want * self.sit[1]

    def shutter(self, how):
        """While aiming, wait beside where the button will be. Then follow the button itself."""
        p, r = (AIM + [0, 0, self.floor] - self.want.apply(LENS), self.want) if how == 'aim' else self.cam
        x, z = AROUND[self.tries % len(AROUND)]
        at = SHUTTER + [x, {'aim': .09, 'cover': .022, 'press': self.depth}[how], z]
        hand = r * REACH
        self.goal['R'] = p + r.apply(at) - hand.apply(TIP), hand
