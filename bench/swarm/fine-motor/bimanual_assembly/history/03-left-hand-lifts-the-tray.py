"""Peg in hole with two Allegro hands. Reads object poses and its own joints, nothing else."""
import numpy as np
from scipy.spatial.transform import Rotation as Rot

# Fingertip pinch around a point GRIP in the flange frame, solved offline from the hand's own link lengths.
# Keys are half the gap between finger pads' centres and thumb pad's centre; contact on the 36 mm peg is at .030.
GRIP = np.array([.063, 0, .108])
GAPS = np.array([.030, .034, .045, .060])
HAND = np.array([
    [-.169, .552, 1.142, .715, 0, .544, 1.175, .733, .169, .552, 1.142, .715, 1.131, .703, .847, 1.002],
    [-.174, .527, 1.106, .703, 0, .516, 1.142, .722, .174, .527, 1.106, .703, 1.082, .778, .854, 1.062],
    [-.186, .480, .986, .650, 0, .460, 1.028, .676, .186, .480, .986, .650, .967, .968, .892, 1.175],
    [-.202, .475, .760, .527, 0, .441, .817, .565, .202, .475, .760, .527, .952, 1.163, .771, 1.459]])
# Joint targets that add one newton of pinch, thumb against three fingers (1 N m per rad at every joint).
PINCH = np.array([.0023, .0261, .0170, .0043, 0, .0260, .0167, .0040, -.0023, .0261, .0170, .0043, .0084, -.0421, .0225, -.0066])
# The left hand takes the tray's 112 mm tower between thumb and fingers, coming in level from the side.
HOLD = np.array([.062, 0, .124])
WIDE = np.array([-.435, .099, .767, .440, 0, .004, .858, .500, .435, .099, .767, .440, 1.396, 1.163, -.127, 1.719])
AROUND = np.array([-.341, .135, 1.059, .589, 0, .072, 1.127, .633, .341, .135, 1.059, .589, 1.396, 1.163, -.009, 1.719])
SQUEEZE = np.array([0.0017, 0.0198, 0.0179, 0.0062, 0.0, 0.0193, 0.018, 0.0061, -0.0017, 0.0198, 0.0179, 0.0062, 0.0095, -0.0301, 0.0226, -0.0018])
ON_TRAY, PITCH, LIFT = .078, np.radians(25), .10   # grip height on the tray, how far the palm looks down, how high to hold it
ON_PEG = .185        # where the middle finger holds the peg, metres from the peg's origin

HEADING = 10       # degrees; which way the fingers point while inserting
TIP, FLOOR, RIM = .0135, .0155, .126  # peg's lower face; hole's floor and rim in the tray's frame


def quat(q):
    return Rot.from_quat(q, scalar_first=True)


def unit(v):
    return v / np.linalg.norm(v)


def fingers(gap, force=0.):
    return np.array([np.interp(gap, GAPS, HAND[:, j]) for j in range(16)]) + force * PINCH


class Arm:
    """The arm answers a target like a slow spring (0.4 s). Aim past the goal so it arrives sooner."""

    def __init__(self, obs):
        self.pos, self.rot = obs['pos'].copy(), quat(obs['quat'])

    def go(self, obs, pos, rot, speed=.35, turn=1.6, lead=4.):
        here, now = obs['pos'], quat(obs['quat'])
        step = lead * (pos - here)
        step *= min(1, speed / 2.5 / (np.linalg.norm(step) + 1e-9))
        twist = lead * (rot * now.inv()).as_rotvec()
        twist *= min(1, turn / 1.77 / (np.linalg.norm(twist) + 1e-9))
        return np.r_[here + step, (Rot.from_rotvec(twist) * now).as_quat(scalar_first=True)]


class Body:
    def reset(self, obs, world):
        self.home = {s: (obs[s]['pos'].copy(), quat(obs[s]['quat'])) for s in 'RL'}
        self.arm = {s: Arm(obs[s]) for s in 'RL'}
        self.peg0 = None
        self.act, self.left_fell = {}, 0
        self.gave_up = False
        self.dt = world.dt
        self.look(obs)

    # --- what the eyes say -------------------------------------------------------------------------------------
    def look(self, obs):
        t = obs['things']
        p, q = t['industreal_round_peg_8mm']
        self.peg, self.pegR = np.asarray(p), quat(q)
        p, q = t['industreal_tray_insert_round_peg_8mm']
        self.tray, self.trayR = np.asarray(p), quat(q)
        self.table = obs['table_z']
        self.axis = self.pegR.apply([0, 0, 1])
        self.up = self.trayR.apply([0, 0, 1])
        self.tip = self.peg + TIP * self.axis
        self.inhole = self.trayR.inv().apply(self.tip - self.tray)
        self.tilt = np.degrees(np.arccos(np.clip(self.axis @ self.up, -1, 1)))
        self.R, self.Rq = obs['R']['pos'], quat(obs['R']['quat'])
        self.L, self.Lq = obs['L']['pos'], quat(obs['L']['quat'])

    def over(self, height):
        """Flange pose that puts the pinch around the lying peg."""
        u = unit(self.axis * [1, 1, 0])
        z = np.array([0, 0, -1.])
        rot = Rot.from_matrix(np.column_stack([np.cross(-u, z), -u, z]))
        spot = self.peg + ON_PEG * self.axis + [0, 0, height]
        return spot - rot.apply(GRIP), rot

    def carry(self, tip_at):
        """Flange pose that puts the peg upright with its lower face at tip_at in the tray's frame."""
        grip = self.Rq.inv() * self.pegR                      # peg in the hand, as seen now
        rel = self.Rq.inv().apply(self.peg - self.R)
        turn = Rot.align_vectors([self.up], [self.axis])[0]   # the smallest turn that stands it up
        pegR = turn * self.pegR
        x = (pegR * grip.inv()).apply([1, 0, 0])
        spin = np.radians(HEADING) - np.arctan2(x[1], x[0])    # the peg is round: spin it to where the wrist is comfortable
        pegR = Rot.from_rotvec(self.up * ((spin + np.pi) % (2 * np.pi) - np.pi)) * pegR
        rot = pegR * grip.inv()
        origin = self.tray + self.trayR.apply(tip_at) - pegR.apply([0, 0, TIP])
        return origin - rot.apply(rel), rot

    def beside(self, out, up=0.):
        """Left flange pose with the tower between thumb and fingers, or `out` metres short of it."""
        x = self.trayR.apply([1, 0, 0])
        x = unit(x * [1, 1, 0])
        y = np.cross([0, 0, 1], x)                            # away from the right arm
        z = -np.cos(PITCH) * y - np.sin(PITCH) * np.array([0, 0, 1])
        rot = Rot.from_matrix(np.column_stack([x, np.cross(z, x), z]))
        spot = self.tray + self.trayR.apply([-.004, 0, ON_TRAY]) - out * z + [0, 0, up]
        return spot - rot.apply(HOLD), rot

    def present(self):
        """Left flange pose that holds the tray level at the chosen place in the air."""
        rel, grip = self.Lq.inv().apply(self.tray - self.L), self.Lq.inv() * self.trayR
        rot = Rot.align_vectors([[0, 0, 1]], [self.up])[0] * self.Lq
        return self.spot - rot.apply(rel), rot

    def sense(self, obs):
        self.look(obs)
        if obs['t'] % 2:
            return self.sense_left(obs)
        r = obs['R']
        near = lambda goal, a, b: bool(np.linalg.norm(goal[0] - self.R) < a and (goal[1] * self.Rq.inv()).magnitude() < b)
        inhand = np.linalg.norm(self.R + self.Rq.apply(GRIP) - self.peg - ON_PEG * self.axis)
        high = self.peg[2] - self.table
        side = float(np.linalg.norm(self.inhole[:2]))
        return {
            'subject': 'right',
            'above': near(self.over(.10), .015, .08),
            'round': near(self.over(.004), .006, .06),
            'grip': bool(inhand < .04 and r['fingers'][13] < .9),
            'lifted': bool(high > .06 and inhand < .04),
            'upright': bool(self.tilt < 2),
            'over_hole': bool(self.ready() and side < .0015 and self.tilt < 1.5 and self.inhole[2] > RIM - .01),
            'entered': bool(side < .004 and self.inhole[2] < RIM - .012),
            'seated': bool(side < .005 and self.inhole[2] < FLOOR + .0008),
        }

    def sense_left(self, obs):
        near = lambda goal, a, b: bool(np.linalg.norm(goal[0] - self.L) < a and (goal[1] * self.Lq.inv()).magnitude() < b)
        inhand = np.linalg.norm(self.L + self.Lq.apply(HOLD) - self.tray - self.trayR.apply([0, 0, ON_TRAY]))
        air = self.tray[2] - self.table
        return {
            'subject': 'left',
            'beside': near(self.beside(.13), .02, .1),
            'around': near(self.beside(0), .008, .08),
            'tray_up': bool(air > .03 and inhand < .05),
            'presenting': bool(air > LIFT - .02 and inhand < .05 and self.up[2] > .995),
            'gave_up': self.gave_up,
        }

    def ready(self):
        """Is the tray where the left hand means to keep it?"""
        return self.gave_up or self.tray[2] - self.table > LIFT - .01

    def propose_left(self, s):
        if s['gave_up'] or s['presenting']:
            return None
        if s['tray_up']:
            return {'hold it level': {'act': 'present', 'expect': {'presenting': True}, 'within': 75}}
        if self.act.get('left') and self.act['left']['act'].startswith('squeeze'):
            self.left_fell += 1
            self.gave_up = self.left_fell >= 3
            if self.gave_up:
                return None
        if s['around']:
            return {'squeeze and lift': {'act': 'squeeze', 'expect': {'tray_up': True}, 'within': 70},
                    'squeeze harder': {'act': 'squeeze hard', 'expect': {'tray_up': True}, 'within': 70, 'want': .9}}
        if s['beside']:
            return {'slide around': {'act': 'around', 'expect': {'around': True}, 'within': 70}}
        return {'go beside': {'act': 'beside', 'expect': {'beside': True}, 'within': 100},
                'go beside again': {'act': 'beside', 'expect': {'beside': True}, 'within': 100, 'want': .9}}

    def propose(self, s):
        if s['subject'] == 'left':
            return self.propose_left(s)
        if s['entered']:
            return {'push down': {'act': 'push', 'expect': {'seated': True}, 'within': 150},
                    'wiggle down': {'act': 'wiggle', 'expect': {'seated': True}, 'within': 150, 'want': .9},
                    'keep pressing': {'act': 'push', 'expect': {'seated': False}, 'within': 60, 'want': .01}}
        if s['lifted']:
            if s['over_hole']:
                return {'enter': {'act': 'push', 'expect': {'entered': True}, 'within': 75},
                        'enter wiggling': {'act': 'wiggle', 'expect': {'entered': True}, 'within': 100, 'want': .9}}
            return {'line up': {'act': 'hover', 'expect': {'over_hole': True}, 'within': 200, 'void': {'lifted': False}},
                    'back off': {'act': 'high', 'expect': {'upright': True}, 'within': 60, 'want': .8}}
        if s['round']:
            return {'pinch and lift': {'act': 'lift', 'expect': {'lifted': True}, 'within': 110},
                    'pinch hard and lift': {'act': 'lift hard', 'expect': {'lifted': True}, 'within': 110, 'want': .9}}
        if s['above']:
            return {'lower': {'act': 'lower', 'expect': {'round': True}, 'within': 90}}
        return {'reach': {'act': 'reach', 'expect': {'above': True}, 'within': 200},
                'reach again': {'act': 'reach', 'expect': {'above': True}, 'within': 200, 'want': .9}}

    # --- what the hands do -------------------------------------------------------------------------------------
    def move(self, obs, bet):
        who = 'left' if obs['t'] % 2 else 'right'
        old = self.act.get(who)
        if bet and (not old or bet['id'] != old['id'] or bet['within'] > old['within']):
            self.act[who] = {'act': bet['act'], 'id': bet['id'], 'within': bet['within'], 'began': obs['t']}
        elif bet:
            old['within'] = bet['within']
        return np.r_[self.right(obs), self.left(obs)]

    def right(self, obs):
        a = self.act['right']
        act, k = a['act'], obs['t'] - a['began']
        hand, how = fingers(.030, 9), {}
        if act == 'reach':
            goal, hand = self.over(.10), fingers(.055)
        elif act == 'lower':
            goal, hand = self.over(.002), fingers(.050)
            how = {'speed': .2}
        elif act.startswith('lift'):
            if k == 0:
                self.start = self.over(.002)
            force = 14 if 'hard' in act else 9
            hand = fingers(max(.030, .050 - .001 * k), force * np.clip((k - 15) / 15, 0, 1))
            goal = self.start[0] + [0, 0, .12 * np.clip((k - 40) / 40, 0, 1)], self.start[1]
        elif act == 'hover':
            far = np.linalg.norm(self.inhole[:2]) > .01 or self.tilt > 3 or not self.ready()
            goal = self.carry([0, 0, RIM + (.012 if not far else .05 if self.ready() else .16)])
            if self.tilt > 30:
                goal = goal[0] * [0, 0, 1] + [*self.R[:2], 0], goal[1]
        elif act == 'high':
            goal = self.carry([0, 0, RIM + .05])
        else:
            w = .002 * np.array([np.cos(k / 4), np.sin(k / 4), 0]) if act == 'wiggle' else np.zeros(3)
            goal = self.carry(w + [0, 0, max(FLOOR - .008, self.inhole[2] - .02)])
            how = {'speed': .12}
        return np.r_[self.arm['R'].go(obs['R'], *goal, **how), hand]

    def left(self, obs):
        a = self.act.get('left', {'act': 'wait', 'began': 0})
        act, k = a['act'], obs['t'] - a['began']
        hand, how = WIDE, {}
        if self.gave_up or act == 'wait':
            goal = self.beside(.2) if self.gave_up and np.linalg.norm(self.L - self.beside(0)[0]) < .18 else self.home['L']
        elif act == 'beside':
            goal = self.beside(.13)
        elif act == 'around':
            goal = self.beside(0)
            how = {'speed': .15}
        elif act.startswith('squeeze'):
            if k == 0:
                self.start_left, self.spot = self.beside(0), self.tray + [0, 0, LIFT]
            force = 12 if 'hard' in act else 8
            hand = WIDE + (AROUND - WIDE) * min(1, k / 15) + SQUEEZE * force * np.clip((k - 10) / 20, 0, 1)
            goal = self.start_left[0] + [0, 0, .08 * np.clip((k - 40) / 40, 0, 1)], self.start_left[1]
        else:
            hand, goal = AROUND + SQUEEZE * 10, self.present()
        return np.r_[self.arm['L'].go(obs['L'], *goal, **how), hand]
