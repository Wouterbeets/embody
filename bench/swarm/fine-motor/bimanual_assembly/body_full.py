"""Peg in hole with two Allegro hands, tray held in the air.

This is body.py made for poses that come from the benchmark's camera images (kit/pixels.py). Only Sight and what feeds it
changed: from pictures a pose is right on average but jumps, and the hand camera sees a held tray to a fifth of a millimetre.

This version is for the benchmark's `rand-full`: one camera moved, other lights and tables, so sight is worse. On top of
body_pixels.py it ignores looks that saw nothing, forgets old looks sooner, asks the finger joints whether a thing is
still in the hand (`Body.holding`), and measures lifting from where the tray stood, not from the table.

Reads object poses, its own joints and wrist force. Fingertip force is used when it is there, and is not needed.
The bets run for two subjects in turn: 'right' on even ticks, 'left' on odd ones."""
import numpy as np
from scipy.spatial.transform import Rotation as Rot

# Fingertip pinch around a point GRIP in the flange frame, solved offline from the hand's own link lengths.
# Keys are half the gap between finger pads' centres and thumb pad's centre; contact on the 36 mm peg is at .030.
GRIP = np.array([.063, 0, .108])
GAPS = np.array([.030, .034, .045, .060])
HAND = np.array([
    [-.169, .401, 1.203, .791, 0, .393, 1.230, .805, .169, .401, 1.203, .791, 1.069, .806, .853, 1.089],
    [-.174, .374, 1.176, .779, 0, .364, 1.204, .795, .174, .374, 1.176, .779, 1.030, .866, .858, 1.138],
    [-.186, .320, 1.085, .730, 0, .303, 1.118, .751, .186, .320, 1.085, .730, .941, 1.023, .875, 1.247],
    [-.202, .294, .926, .625, 0, .266, .965, .654, .202, .294, .926, .625, 1.036, 1.163, .571, 1.644]])
# Joint targets that add one newton of pinch, thumb against three fingers (1 N m per rad at every joint).
PINCH = np.array([.0023, .0261, .0194, .0066, 0, .0260, .0191, .0063, -.0023, .0261, .0194, .0066, .0084, -.0525, .0168, -.0099])
SOFT = 5.             # newtons of pinch on the peg; twice this and it squirts out of line between round fingertips
# The left hand takes the tray's 112 mm tower between thumb and fingers, coming in level from the side.
HOLD = np.array([.062, 0, .124])
WIDE = np.array([-.435, .099, .767, .440, 0, .004, .858, .500, .435, .099, .767, .440, 1.396, 1.163, -.127, 1.719])
AROUND = np.array([-.341, .135, 1.059, .589, 0, .072, 1.127, .633, .341, .135, 1.059, .589, 1.396, 1.163, -.009, 1.719])
SQUEEZE = np.array([0.0017, 0.0198, 0.0179, 0.0062, 0.0, 0.0193, 0.018, 0.0061, -0.0017, 0.0198, 0.0179, 0.0062, 0.0095, -0.0301, 0.0226, -0.0018])
ON_TRAY, PITCH, LIFT = .078, np.radians(25), .10   # grip height on the tray, how far the palm looks down, how high to hold it
WRIST = .4           # newtons of change at the wrist that count as the peg landing on the rim
TIPS = .1            # the same from the left fingertips, when they can feel: the tray leans on the upper or lower one
HOP, SINK = .008, 1.25                # how high to hop, and how hard to lean while looking, in units of PRESS
PADS = True          # let the pads' position correct the eyes
PRESS = .004         # metres the arm aims below where it is, for a light steady push
# Where to try the peg, likeliest first. The gap forgives 2.4 mm. The pads settle x, so the doubt is along y.
TRIES = [(x, y) for x, reach in ((0, 3), (.0016, 3), (-.0016, 3)) for y in np.array(sorted(range(-reach, reach + 1), key=abs)) * .0032]
DEPTH = .1098        # how deep the peg settles in this pinch, metres from the flange
ON_PEG = .185        # where the middle finger holds the peg, metres from the peg's origin

PEG, TRAY = 'industreal_round_peg_8mm', 'industreal_tray_insert_round_peg_8mm'
RECENT = 12           # looks at a resting thing that count; near the hand they get better
HEADING = 10       # degrees; which way the fingers point while inserting
TIP, FLOOR, RIM = .0135, .0155, .126  # peg's lower face; hole's floor and rim in the tray's frame


def quat(q):
    return Rot.from_quat(q, scalar_first=True)


def unit(v):
    return v / np.linalg.norm(v)


# Finger joints in the flange frame with every angle at zero: where each joint sits, which way it turns, which way the
# finger points. The left hand is the mirror image. Enough to know where the pads are from the joint angles alone.
F = lambda s: ([[.04846, s * .0435, .03], [.0648, s * .04493, .03], [.11859, s * .04964, .03], [.15684, s * .05298, .03]],
               [[.99619, s * .08716, 0]] + 3 * [[s * .08716, -.99619, 0]], [.99619, s * .08716, 0], .019, .010)
CHAIN = {'R': [F(-1), F(0), F(1),
               ([[.00401, -.01933, .0118], [-.02636, -.05673, .0168], [-.0279, -.07436, .0168], [-.03238, -.12556, .0168]],
                [[-.99619, .08716, 0], [-.08716, -.99619, 0], [0, 0, 1], [0, 0, 1]], [-.08716, -.99619, 0], .035, .008)],
         'L': [F(-1), F(0), F(1),
               ([[.00401, .01933, .0118], [-.02636, .05673, .0168], [-.0279, .07436, .0168], [-.03238, .12556, .0168]],
                [[.99619, .08716, 0], [.08716, -.99619, 0], [0, 0, -1], [0, 0, -1]], [-.08716, .99619, 0], .035, .008)]}
CHAIN['R'][1] = CHAIN['L'][1] = ([[.0507, 0, .03], [.0671, 0, .03], [.1211, 0, .03], [.1595, 0, .03]],
                                 [[1, 0, 0]] + 3 * [[0, -1, 0]], [1, 0, 0], .019, .010)
PAD = .012           # fingertip radius


def pads(side, q):
    """For each finger the two end centres of the rounded pad, in the flange frame."""
    out = []
    for (at, axes, point, reach, half), angles in zip(CHAIN[side], np.reshape(q, (4, 4))):
        rot, pos = Rot.identity(), np.zeros(3)
        for p, axis, angle in zip(at, axes, angles):          # x -> pos + rot x, one joint after the other
            turn = Rot.from_rotvec(np.multiply(axis, angle))
            pos = pos + rot.apply(np.array(p) - turn.apply(p))
            rot = rot * turn
        end = lambda s: pos + rot.apply(np.array(at[3]) + np.multiply(point, s))
        out.append((end(reach - half), end(reach + half)))
    return np.array(out)


def squeezed(side, q):
    """Where the squeezed thing's middle is across the hand (flange x), how wide it is, and how it leans along y."""
    p = pads(side, q)
    face = p[:3, :, 0].min(1) - PAD
    y = np.array([p[i, p[i, :, 0].argmin(), 1] for i in range(3)])
    lean = np.polyfit(y, face, 1)
    thumb = p[3, p[3, :, 0].argmax()]
    here = np.polyval(lean, thumb[1])
    return (here + thumb[0] + PAD) / 2, here - thumb[0] - PAD, lean[0], thumb[1]


class Sight:
    """One object as the eyes report it, cleaned up with what is certain: a thing at rest lies flat on a table of known
    height, and a thing in the hand moves with the hand."""
    LATE = 4                                                  # ticks between the picture and its arrival
    START = np.repeat([.003, np.radians(1.5)], 3)             # doubt about the grip when it closes: metres, radians per axis
    BIAS = np.repeat([.0003, np.radians(.1)], 3)              # doubt about the eyes that stays through an episode

    def __init__(self, flat, rest, grip, jitter):
        self.JITTER = np.repeat([jitter[0], np.radians(jitter[1])], 3)   # per picture: metres, degrees
        self.flat, self.rest = flat, rest                     # flat(rot) -> level rot; height of origin when at rest
        self.grip = np.array([0, 0, grip])                    # the hand holds the thing here
        self.fix, self.shift = Rot.identity(), np.zeros(3)
        self.seen, self.rel, self.key, self.blurry, self.P = [], None, None, True, None

    def see(self, pose, table, hand, past, seen=True):
        """hand is the flange pose if the thing is held, else None; past is that flange when the picture was taken."""
        p, q = np.asarray(pose[0], float), np.asarray(pose[1], float)
        fresh = self.key is None or seen and not np.array_equal(self.key, p)
        self.key = p.copy()
        if not self.blurry:
            self.pos, self.rot = p, quat(q)
        if fresh and hand is None:
            away = [np.linalg.norm(x[0] - np.median([y[0] for y in self.seen], 0)) > .008 for x in self.seen[-2:] + [(p,)] if self.seen]
            if len(away) == 3 and all(away):                  # one far reading is a slip of the eye, three are a move
                self.seen = self.seen[-2:]
            self.seen = (self.seen + [(p, q if not self.seen or q @ self.seen[-1][1] > 0 else -q)])[-RECENT:]
        if not self.blurry:
            return
        if hand is None:
            self.rel = self.P = None
            if not self.seen:
                self.seen = [(p, q)]
            p = np.median([x[0] for x in self.seen], 0)
            rot = quat(np.median([x[1] for x in self.seen], 0))
            self.fix = self.flat(rot) * rot.inv()
            self.pos, self.rot = p, self.fix * rot            # its height too: the table's own is known less well
            return
        if self.rel is None:                                  # just grasped
            back = hand[1].inv()
            self.rel = back.apply(self.pos + self.rot.apply(self.grip) - hand[0]), back * self.rot
            # Unknowns: grip point and turn in the hand's frame, then the eyes' shift and turn in the world's frame.
            self.P, self.shift, self.fix = np.diag(np.r_[self.START, self.BIAS] ** 2), np.zeros(3), Rot.identity()
            self.seen, self.held, self.plain, self.pushed = [], 0, self.pos, False
        elif fresh:
            self.held += 1
            # The pinch shifts while it closes and when the peg pushes back. In between hardly.
            drift = [.002, .02] if self.held < 6 else [.0004, .003] if self.pushed else [.00015, .0015]
            self.P += np.diag(np.r_[np.repeat(drift, 3), np.zeros(6)] ** 2)
            turn, arm = past[1].as_matrix(), self.rel[1].apply(self.grip)
            off = np.r_[p + self.shift - past[0] - past[1].apply(self.rel[0] - arm),
                        (self.fix * quat(q) * (past[1] * self.rel[1]).inv()).as_rotvec()]
            H = np.vstack([np.hstack([turn, turn @ cross(arm), np.eye(3), np.zeros((3, 3))]),
                           np.hstack([np.zeros((3, 3)), turn, np.zeros((3, 3)), np.eye(3)])])
            far = np.repeat([np.linalg.norm(off[:3]) / self.JITTER[0], np.linalg.norm(off[3:]) / self.JITTER[3]], 3)
            self.learn(H, off, self.JITTER * np.maximum(1, far / 3))       # the further out, the less it counts
            now = p + self.shift                              # what the eyes alone say, without trusting the grip
            self.plain = now if self.held == 1 else self.plain + .3 * (now - self.plain)
        self.pos = hand[0] + hand[1].apply(self.rel[0] - self.rel[1].apply(self.grip))
        self.rot = hand[1] * self.rel[1]

    def learn(self, H, off, noise):
        """Kalman step."""
        K = self.P @ H.T @ np.linalg.inv(H @ self.P @ H.T + np.diag(noise ** 2))
        d = K @ off
        self.P = self.P - K @ H @ self.P
        self.P = (self.P + self.P.T) / 2
        self.rel = self.rel[0] + d[:3], Rot.from_rotvec(d[3:6]) * self.rel[1]
        self.shift, self.fix = self.shift - d[6:9], Rot.from_rotvec(-d[9:]) * self.fix

    def feel(self, across, lean=None, depth=None):
        """Touch says where the thing's middle is along the hand's x, and how its long axis leans in the palm's plane.
        Habit says how deep it sits in this grasp."""
        H, off, noise = np.eye(12)[[0, 5, 2]], np.array([across - self.rel[0][0], 0, 0]), np.array([.0004, 1e3, 1e3])
        if depth is not None:
            off[2], noise[2] = depth - self.rel[0][2], .003 if self.pushed else .001
        if lean is not None:
            a = self.rel[1].apply([0, 0, 1])
            off[1], noise[1] = a[0] / a[1] - lean, np.radians(.15)
        self.learn(H, off, noise)


def cross(v):
    return np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])


def level_tray(rot):
    return Rot.align_vectors([[0, 0, 1]], [rot.apply([0, 0, 1])])[0] * rot


def level_peg(rot):
    """The square end lies on a flat, so one side axis is vertical and the long axis is horizontal."""
    m = rot.as_matrix()
    side = 0 if abs(m[2, 0]) > abs(m[2, 1]) else 1
    long = unit(m[:, 2] * [1, 1, 0])
    vert = np.array([0, 0, np.sign(m[2, side])])
    cols = [None, None, long]
    cols[side], cols[1 - side] = vert, np.cross(long, vert) if side == 0 else np.cross(vert, long)
    return Rot.from_matrix(np.column_stack(cols))


def fingers(gap, force=0.):
    return np.array([np.interp(gap, GAPS, HAND[:, j]) for j in range(16)]) + force * PINCH


class Arm:
    """The arm answers a target like a slow spring (0.4 s). Aim past the goal so it arrives sooner."""

    def __init__(self, obs):
        self.pos, self.rot = obs['pos'].copy(), quat(obs['quat'])

    def go(self, obs, pos, rot, speed=.35, turn=1.6, lead=4., soft=0.):
        """soft: metres past the present height to aim at instead of the goal's height, which makes a steady light press."""
        here, now = obs['pos'], quat(obs['quat'])
        step = lead * (pos - here)
        if soft:
            step[2] = -soft
        step *= min(1, speed / 2.5 / (np.linalg.norm(step) + 1e-9))
        twist = (2. if soft else lead) * (rot * now.inv()).as_rotvec()
        twist *= min(1, turn / 1.77 / (np.linalg.norm(twist) + 1e-9))
        return np.r_[here + step, (Rot.from_rotvec(twist) * now).as_quat(scalar_first=True)]


class Body:
    def reset(self, obs, world):
        self.home = {s: (obs[s]['pos'].copy(), quat(obs[s]['quat'])) for s in 'RL'}
        self.arm = {s: Arm(obs[s]) for s in 'RL'}
        self.peg0 = None
        self.see_peg, self.see_tray = Sight(level_peg, .01785, ON_PEG, (.004, 1.2)), Sight(level_tray, 0., ON_TRAY, (.0004, .3))
        self.held, self.flanges =  {'R': False, 'L': False}, []
        self.act, self.left_fell, self.empty = {}, 0, {'R': 0, 'L': 0}
        self.gave_up, self.tries = False, 0
        self.dt = world.dt
        self.look(obs)

    # --- what the eyes say -------------------------------------------------------------------------------------
    def look(self, obs):
        t = obs['things']
        self.table = obs['table_z']
        flange = {k: (obs[k]['pos'].copy(), quat(obs[k]['quat'])) for k in 'RL'}
        self.flanges = (self.flanges + [flange])[-Sight.LATE - 1:]
        for eye, name, side in (self.see_peg, 'peg', 'R'), (self.see_tray, 'tray', 'L'):
            pose = t[PEG if name == 'peg' else TRAY]
            self.empty[side] = 0 if not self.held[side] or self.holding(obs, side) else self.empty[side] + 1
            self.held[side] &= self.empty[side] < 6           # it slipped out: believe the eyes again, not the hand
            eye.see(pose, self.table, flange[side] if self.held[side] else None, self.flanges[0][side],
                    obs.get('seen', {}).get(PEG if name == 'peg' else TRAY, True))
            if obs['t'] % 3 == 0:
                self.feel(obs, side)
        self.peg, self.pegR = self.see_peg.pos, self.see_peg.rot
        self.tray, self.trayR = self.see_tray.pos, self.see_tray.rot
        self.axis = self.pegR.apply([0, 0, 1])
        self.up = self.trayR.apply([0, 0, 1])
        self.tip = self.peg + TIP * self.axis
        if not self.held['L']:
            self.stood = self.tray[2]                         # the height it stands at
        self.inhole = self.trayR.inv().apply(self.tip - self.tray)
        self.tilt = np.degrees(np.arccos(np.clip(self.axis @ self.up, -1, 1)))
        self.R, self.Rq = obs['R']['pos'], quat(obs['R']['quat'])
        self.L, self.Lq = obs['L']['pos'], quat(obs['L']['quat'])

    def grasp(self, obs, side):
        """From here on the thing moves with the hand."""
        self.held[side] = True
        eye, hand = (self.see_peg if side == 'R' else self.see_tray), (obs[side]['pos'], quat(obs[side]['quat']))
        eye.see((eye.key, [1, 0, 0, 0]), self.table, hand, hand)
        self.tries = 0

    def feel(self, obs, side):
        """The pads say where the held thing's middle is across the hand. Their rubber gives by a known half millimetre."""
        eye = self.see_peg if side == 'R' else self.see_tray
        if not (PADS and eye.blurry and self.held[side] and eye.held > 6):
            return
        x, wide, lean, y = squeezed(side, obs[side]['fingers'])
        if side == 'R' and .030 < wide < .042:
            eye.feel(x - lean * y - .0006, lean, DEPTH)
        if side == 'L' and .105 < wide < .115:
            eye.feel(x + .0004)

    def holding(self, obs, side):
        """Do the finger joints stand as far apart as the thing is wide? Closed on air they do not."""
        wide = squeezed(side, obs[side]['fingers'])[1]
        return bool(.028 < wide < .045 if side == 'R' else .100 < wide < .120)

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
        blurry = self.see_peg.blurry
        return {
            'subject': 'right',
            'above': near(self.over(.10), .015, .08),
            'round': near(self.over(.002), .006, .06),
            'grip': bool(inhand < .04 and r['fingers'][13] < .9),
            'lifted': bool(high > .05 and inhand < .04 and self.holding(obs, 'R')),
            'upright': bool(self.tilt < 2),
            'over_hole': bool(self.ready() and side < .0015 and self.tilt < 1.5 and self.inhole[2] > RIM - .01),
            'entered': bool(side < (.015 if blurry else .004) and self.deep(RIM - .010)),
            'seated': bool(side < .015 and self.deep(FLOOR + .003)) if blurry else
            bool(side < .005 and self.inhole[2] < FLOOR + .0008),
            'blurry': blurry,
        }

    def sense_left(self, obs):
        near = lambda goal, a, b: bool(np.linalg.norm(goal[0] - self.L) < a and (goal[1] * self.Lq.inv()).magnitude() < b)
        inhand = np.linalg.norm(self.L + self.Lq.apply(HOLD) - self.tray - self.trayR.apply([0, 0, ON_TRAY]))
        air, held = self.tray[2] - self.stood, self.holding(obs, 'L')
        return {
            'subject': 'left',
            'beside': near(self.beside(.13), .02, .1),
            'around': near(self.beside(0), .008, .08),
            'tray_up': bool(air > .03 and inhand < .05 and held),
            'presenting': bool(air > LIFT - .02 and inhand < .05 and self.up[2] > .995 and held),
            'gave_up': self.gave_up,
        }

    def deep(self, z):
        """Is the tip below z in the tray's frame, by the hand's reckoning and by the eyes' as well?"""
        if self.inhole[2] >= z:
            return False
        if not (self.see_peg.blurry and self.held['R']):
            return True
        tray = self.see_tray.plain if self.held['L'] else self.tray
        return bool((self.see_peg.plain + TIP * self.axis - tray) @ self.up < z + .005)

    def ready(self):
        """Is the tray where the left hand means to keep it?"""
        return self.gave_up or self.tray[2] - self.stood > LIFT - .01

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
        if s['entered'] and s['blurry']:
            return {'slide down': {'act': 'sink', 'expect': {'seated': True}, 'within': 200, 'void': {'entered': False}},
                    'slide down shaking': {'act': 'sink shaking', 'expect': {'seated': True}, 'within': 200, 'want': .9,
                                           'void': {'entered': False}},
                    'stay down': {'act': 'sink', 'expect': {'entered': False}, 'within': 60, 'want': .01}}
        if s['entered']:
            return {'push down': {'act': 'push', 'expect': {'seated': True}, 'within': 150},
                    'wiggle down': {'act': 'wiggle', 'expect': {'seated': True}, 'within': 150, 'want': .9},
                    'keep pressing': {'act': 'push', 'expect': {'seated': False}, 'within': 60, 'want': .01}}
        if s['lifted']:
            feel = {'peck for the hole': {'act': 'peck', 'expect': {'entered': True}, 'within': 130, 'void': {'lifted': False}},
                    'line up again and peck': {'act': 'peck on', 'expect': {'entered': True}, 'within': 130, 'want': .9,
                                               'void': {'lifted': False}}}
            if s['over_hole'] and s['blurry']:
                return feel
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
        hand, how = fingers(.030, SOFT), {}
        if act in ('reach', 'lower'):
            self.held['R'] = False
        if act == 'reach':
            goal, hand = self.over(.10), fingers(.055)
        elif act == 'lower':
            goal, hand = self.over(0.), fingers(.050)
            how = {'speed': .2}
        elif act.startswith('lift'):
            if k == 0:
                self.start = self.over(0.)
            if k < 38:
                self.held['R'] = False
            elif not self.held['R']:
                self.grasp(obs, 'R')
            force = 2 * SOFT if 'hard' in act else SOFT
            hand = fingers(max(.030, .050 - .001 * k), force * np.clip((k - 15) / 15, 0, 1))
            goal = self.start[0] + [0, 0, .12 * np.clip((k - 40) / 40, 0, 1)], self.start[1]
        elif act == 'hover':
            far = np.linalg.norm(self.inhole[:2]) > .01 or self.tilt > 3 or not self.ready()
            goal = self.carry([0, 0, RIM + (.012 if not far else .05 if self.ready() else .16)])
            if self.see_peg.blurry:                           # turn gently, so the peg sits still in the pinch
                how = {'turn': .8, 'speed': .25}
            if self.tilt > 30:
                goal = goal[0] * [0, 0, 1] + [*self.R[:2], 0], goal[1]
        elif act.startswith('peck'):
            goal, how = self.peck(obs, k)
        elif act.startswith('sink'):                          # free to drift sideways, the walls know better
            w = .003 * np.array([np.cos(k / 4), np.sin(k / 4)]) if 'shaking' in act else np.zeros(2)
            goal = self.carry([*(self.inhole[:2] + w), FLOOR])
            how = {'speed': .15, 'turn': .8, 'soft': (2 if self.inhole[2] > RIM - .025 else 4) * PRESS}
        elif act == 'high':
            goal = self.carry([0, 0, RIM + .05])
        else:
            w = .002 * np.array([np.cos(k / 4), np.sin(k / 4), 0]) if act == 'wiggle' else np.zeros(3)
            goal = self.carry(w + [0, 0, max(FLOOR - .008, self.inhole[2] - .02)])
            how = {'speed': .12}
        return np.r_[self.arm['R'].go(obs['R'], *goal, **how), hand]

    def peck(self, obs, k):
        """Touch down, and if the peg stops, hop to the next likely place. If it keeps sinking, that was the hole."""
        if k == 0:
            self.hop, self.since, self.low, self.idle, self.press = 'down', obs['t'], [], None, np.zeros(2)
        self.see_peg.pushed = self.see_tray.pushed = True
        z, waited = self.R[2], obs['t'] - self.since
        self.low = (self.low + [z])[-6:]
        free = .05 * SINK * PRESS * (len(self.low) - 1)       # how far it would have sunk by now with nothing in the way
        # The wrist feels the peg land long before the arm stalls: the pinch gives several millimetres per newton.
        tips = obs['touch'] or {}
        load = np.array([self.Rq.apply(obs['R']['wrist_force'])[2], tips.get('Lff', 0.) - tips.get('Lrf', 0.)])
        if self.idle is None:
            self.idle = load
        elif self.inhole[2] > RIM + .003 and self.hop == 'down':
            self.idle = self.idle + .15 * (load - self.idle)
        self.press = .5 * self.press + .5 * (load - self.idle)
        x, y = TRIES[self.tries % len(TRIES)]
        felt = WRIST and abs(self.press[0]) > WRIST or TIPS and abs(self.press[1]) > TIPS
        landed = felt and waited > 5 and self.inhole[2] > RIM - .005
        if self.hop == 'down' and (landed or waited > 8 and self.low[0] - z < .8 * free):
            self.hop, self.since, self.stop = 'up', obs['t'], z
            self.tries += 1
        elif self.hop == 'up' and (waited > 25 or waited > 5 and z > self.stop + .8 * HOP and abs(self.inhole[0] - x) + abs(self.inhole[1] - y) < .0012):
            self.hop, self.since, self.low = 'down', obs['t'], []
        goal = self.carry([x, y, RIM])
        if self.hop == 'up':
            goal[0][2] = self.stop + HOP
            return goal, {'speed': .25, 'turn': .8}
        return goal, {'speed': .15, 'turn': .8, 'soft': (4 if self.inhole[2] > RIM + .004 else SINK) * PRESS}

    def left(self, obs):
        a = self.act.get('left', {'act': 'wait', 'began': 0})
        act, k = a['act'], obs['t'] - a['began']
        hand, how = WIDE, {}
        if self.gave_up or act == 'wait':
            goal = self.beside(.2) if self.gave_up and np.linalg.norm(self.L - self.beside(0)[0]) < .18 else self.home['L']
        elif act == 'beside':
            self.held['L'] = False
            goal = self.beside(.13)
        elif act == 'around':
            goal = self.beside(0)
            how = {'speed': .15}
        elif act.startswith('squeeze'):
            if k == 0:
                self.start_left, self.spot = self.beside(0), self.tray + [0, 0, LIFT]
            if k < 38:
                self.held['L'] = False
            elif not self.held['L']:
                self.grasp(obs, 'L')
            force = 12 if 'hard' in act else 8
            hand = WIDE + (AROUND - WIDE) * min(1, k / 15) + SQUEEZE * force * np.clip((k - 10) / 20, 0, 1)
            goal = self.start_left[0] + [0, 0, .08 * np.clip((k - 40) / 40, 0, 1)], self.start_left[1]
        else:
            hand, goal = AROUND + SQUEEZE * 10, self.present()
            how = {'turn': 1.}
        return np.r_[self.arm['L'].go(obs['L'], *goal, **how), hand]
