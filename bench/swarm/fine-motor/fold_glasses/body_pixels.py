"""Fold a pair of glasses with one Allegro hand, then set them in the case.

1. A pointed finger pushes the glasses away from the table edge, because step 3 drags them back.
2. The first finger sweeps temple 1 shut around its hinge.
3. The ring finger sweeps temple 0 most of the way.
4. The hand closes over the glasses, thumb behind the lenses as an anvil, fingers on the temples. The grip finishes
   the fold and keeps it folded.
5. Lift, carry over the case wall, lower. If the case does not seem to count them as in, let go.

When the hand hides the glasses, `imagine` fills in: pushed lenses stay in front of the finger, a swept temple is where
the finger is, and gripped glasses go where the hand goes. A hand closed on 5 to 8 cm is holding folded glasses.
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


def path(finger, y):
    """Finger angles that bring the tip straight toward the thumb, at the thumb's height."""
    out, a = [np.array([0, .9, .1, .1])], [0, 1.4, .1, .1]
    for x in (.065, .03, SQUEEZE):
        a = reach(finger, np.array([x, y, .134]), a)
        out.append(a)
    return np.array(out)


def close(finger, amount):
    k = min(int(amount * 3), 2)
    return SHUTTING[finger][k] + (amount * 3 - k) * (SHUTTING[finger][k + 1] - SHUTTING[finger][k])


SQUEEZE = -.01                     # where the fingertips aim behind the thumb: how hard they press
ANVIL = reach('th', np.array([.006, 0, .137]), [1.39, 1., .1, 1.2])   # the thumb stays put and the fingers come to it
SHUTTING = {'ff': path('ff', -.045), 'mf': path('mf', 0)}
FULL = .050, .078                  # thumb to middle fingertip when the folded glasses are between them; empty is .02
WIDE = .090, .066                  # or up to this wide at the middle finger, if the first finger has closed this far
GRIP_Z = .032                      # height of the thumb tip when it closes on the lenses
UP = [0, .1, 0, 0]                 # a finger out of the way
POINT = [0, 1.57, 0, 0]            # a finger pointing at the table
ASIDE = [.263, 0, 0, 0]            # the thumb out of the way
DOWN = R.from_quat([0, 1, 0, 0], scalar_first=True)
FOLDED = 1.12                      # radians; the task asks for 1.1
SHUT = .8, 1.2                     # how far each sweep goes: the second would drag the glasses, so the grip finishes it
ROOM = -.36                        # the second sweep drags the glasses 10 cm toward the table edge: make room first
ASTRIDE = .045                     # the grip sits this far toward temple 0
CLEAR = .115                       # tip height for travelling over the glasses


class Body:
    def reset(self, obs, world):
        self.touch = obs['touch'] is not None
        self.dt, self.table = world.dt, self.find_table(obs)
        self.fingers = np.r_[UP, UP, UP, ASIDE]
        self.mind, self.carried, self.sweeping, self.hidden = {}, None, None, False
        self.coming_down = False
        self.rest, self.extra, self.ramp = None, 0., 0.
        self.shut, self.back_off = [False, False], False
        self.shape, self.stay, self.dropped = None, 0, 0
        self.grip, self.closed, self.held, self.over = 0., False, False, False

    def find_table(self, obs):
        """The glasses and the case stand on the table, so they say how high it is too. Too low ruins the grip, too high hardly matters."""
        glass, turn = obs['things']['glass']
        foot = glass[2] + R.from_quat(turn, scalar_first=True).apply([.004, -.0603, .053])[2]
        return float(np.median([obs['table_z'], foot, obs['things']['open_box'][0][2] - .050])) + .002

    # ---- what is where -------------------------------------------------------------------------
    def look(self, obs):
        self.pos, self.rot = obs['R']['pos'], R.from_quat(obs['R']['quat'], scalar_first=True)
        self.q = obs['R']['fingers']
        self.feel = obs['touch']
        seen = obs.get('seen', {})
        for name, (p, q) in obs['things'].items():
            if seen.get(name, True) or name not in self.mind:
                self.mind[name] = p, R.from_quat(q, scalar_first=True)
        self.hidden = not seen.get('glass', True)
        if self.hidden:
            self.imagine(seen)
        else:
            self.carried = None
        p, r = self.mind['glass']
        m = r.as_matrix()
        out = -m[:, 2]                         # from the lenses toward the temple tips when open
        self.lean = np.arcsin(np.clip(m[2, 2], -1, 1))   # >0: lenses' top tips toward the temples
        self.yaw = np.arctan2(out[1], out[0])
        e, l = np.array([np.cos(self.yaw), np.sin(self.yaw), 0]), np.array([-np.sin(self.yaw), np.cos(self.yaw), 0])
        self.e, self.l = e, l
        self.hinge = [p + m @ [-.1152, .0128, .0522], p + m @ [.1237, .0128, .0529]]
        self.plate = p + m @ [.004, -.016, .053]   # middle of the lenses
        self.hold = self.plate + ASTRIDE * l
        self.foot = p + m @ [.004, -.0603, .053]
        self.fold = []
        for i, name in enumerate(('link_0', 'link_1')):
            rel = r.inv() * self.mind[name][1]
            self.fold.append(rel.as_rotvec()[1] * (-1, 1)[i])
        self.frame = m
        ends = [self.hinge[i] + self.mind[n][1].apply([0, -.03, -.21])
                for i, n in enumerate(('link_0', 'link_1'))]
        self.low = min(k[2] for k in ends + [p + m @ [x, y, .053] for x in (-.117, .125) for y in (-.06, .027)]) - self.table
        self.case = self.mind['open_box'][0]
        self.case_yaw = self.mind['open_box'][1].as_euler('xyz')[2]

    def imagine(self, seen):
        """The hand covers the glasses. A swept temple is where the finger is; gripped glasses go where the hand goes."""
        p, r = self.mind['glass']
        if self.closed and self.grip >= 1 and self.full():
            if self.carried is None:           # shut and upright between thumb and fingers, bottom still on the table
                yaw = self.rot * DOWN.inv()
                now = yaw * R.from_matrix(np.array([[0, 0, -1], [-1, 0, 0], [0, 1, 0]]))
                m = now.as_matrix()
                old = p + r.as_matrix() @ [.004, -.016, .053]
                e = -m[:, 2]
                plate = old + e * ((self.tipw('th') + .0145 * e - old) @ e)
                plate[2] = self.table + .044
                self.carried = self.rot.inv().apply(plate - self.pos), self.rot.inv() * now
            plate = self.pos + self.rot.apply(self.carried[0])
            now = self.rot * self.carried[1]
            self.mind['glass'] = plate - now.apply([.004, -.016, .053]), now
            for i, n in enumerate(('link_0', 'link_1')):
                self.mind[n] = self.mind[n][0], now * R.from_rotvec([0, (-1, 1)[i] * 1.27, 0])
        elif self.shape == 'behind' and self.tipw('mf')[2] < self.table + .05:
            m = r.as_matrix()                  # pushed from behind, the lenses stay in front of the finger
            e = -m[:, 2] * [1, 1, 0]
            push = (self.tipw('mf') + .0145 * e - p - m @ [.004, -.016, .053]) @ e
            if 0 < push < .1:
                for n, (x, y) in self.mind.items():
                    if n != 'open_box':
                        self.mind[n] = x + push * e, y
        elif self.sweeping is not None:
            i, n = self.sweeping, f'link_{self.sweeping}'
            rel = (r.inv() * self.mind[n][1]).as_rotvec()[1] * (-1, 1)[i]
            m = r.as_matrix()
            hinge = p + m @ ([-.1152, .0128, .0522], [.1237, .0128, .0529])[i]
            e, l = -m[:, 2] * [1, 1, 0], -m[:, 0] * [1, 1, 0] * (1, -1)[i]
            d = self.tipw(('rf', 'ff')[i]) - hinge
            angle = np.arctan2(-d @ l, d @ e) + .012 / max(np.hypot(d @ l, d @ e), .05)
            if rel < angle < 1.6:
                self.mind[n] = self.mind[n][0], r * R.from_rotvec([0, (-1, 1)[i] * angle, 0])

    def full(self):
        """Do the finger joints say that folded glasses are in the grip?"""
        first, middle = (np.linalg.norm(self.tipw(f) - self.tipw('th')) for f in ('ff', 'mf'))
        return FULL[0] < middle < FULL[1] or FULL[0] < middle < WIDE[0] and .045 < first < WIDE[1]

    def tipw(self, f):
        return self.pos + self.rot.apply(tip(f, self.q[SLOT[f]]))

    def side(self, i):
        return self.l * (1, -1)[i]             # outward from temple i

    def spot(self, i, angle, r, gap):
        """Where the pushing fingertip goes: outside temple i, r from its hinge, when the temple is at `angle`."""
        along = np.cos(angle) * self.e - np.sin(angle) * self.side(i)
        outward = np.cos(angle) * self.side(i) + np.sin(angle) * self.e
        return self.hinge[i] + r * along + gap * outward

    def reach_down(self):
        return min(self.tipw(f)[2] for f in SLOT) - self.table

    def pressed(self, obs):
        high = self.reach_down() > CLEAR - .02
        if high or self.rest is None:
            self.rest = self.foot[2]
        if self.closed or high:
            return False
        bump = self.touch and self.coming_down and max(self.feel['Rff'], self.feel['Rrf']) > .3
        return bool(self.foot[2] - self.rest > .035 or bump)

    # ---- bets ----------------------------------------------------------------------------------
    def sense(self, obs):
        self.look(obs)
        # A finger that came down on a temple instead of beside it tips the lenses off the table.
        s = {'subject': 'hand', 'pinned': self.pressed(obs)}
        if s['pinned'] and not self.back_off:
            self.extra = min(self.extra + .012, .03)
        self.back_off = s['pinned'] or self.back_off and self.reach_down() < CLEAR - .015
        for i in (0, 1):
            f = self.tipw(('rf', 'ff')[i])
            a, d = self.fold[i], f - self.hinge[i]
            along = np.cos(a) * self.e - np.sin(a) * self.side(i)
            outward = np.cos(a) * self.side(i) + np.sin(a) * self.e
            # Unseen, the angle is a guess, so go further. Once shut, a noisy angle must not reopen the question.
            self.shut[i] = a > SHUT[i] + ((.25, .1)[i] if self.hidden else 0) - ((.03, .35)[i] if self.shut[i] else 0)
            s[f'shut{i}'] = bool(self.shut[i])
            s[f'beside{i}'] = bool(not s['pinned'] and f[2] - self.table < .045 and 0 < d @ outward < .09 and .04 < d @ along < .22)
        s['folded'] = bool(min(self.fold) > FOLDED - (.12 if self.held else 0))
        tips = {f: self.tipw(f) for f in SLOT}
        between = (tips['mf'] - self.hold) @ self.e > .01 and (tips['th'] - self.hold) @ self.e < 0
        low = tips['th'][2] - self.table < GRIP_Z + .008
        a, side = self.fold[0], self.side(0)
        outward = np.cos(a) * side + np.sin(a) * self.e
        self.outside = min((tips[f] - self.hinge[0]) @ outward for f in ('ff', 'mf')) > .004
        s['clear'] = bool(self.plate[0] > ROOM - .01)
        s['behind'] = bool(tips['mf'][2] - self.table < .05 and -.07 < (tips['mf'] - self.plate) @ self.e < -.005)
        s['astride'] = bool(between and low and self.outside and abs((tips['mf'] - self.hold) @ self.l) < .03)
        lag = np.abs(self.fingers - self.q)
        mid = self.frame.T @ ((tips['mf'] + tips['th']) / 2 - self.plate)   # the grip, seen from the lenses
        near = bool(abs(mid[0]) < .125 and abs(mid[1]) < .06 and -.07 < mid[2] < .03)
        near = near and not self.hidden or self.hidden and self.full()
        if self.touch:
            firm = self.feel['Rth'] > .5 and self.feel['Rff'] + self.feel['Rmf'] + self.feel['Rrf'] > .5
        else:
            firm = self.grip >= 1 and lag[SLOT['mf']][1:].max() > .12
        self.held = bool(self.closed and near and (self.held or firm))
        s['gripped'] = self.held
        s['risen'] = bool(self.low > .108)
        d = self.plate - self.case       # the task measures the middle of the lenses
        s['over'] = self.over = bool(np.abs(d[:2]).max() < .03 or self.over and np.abs(d[:2]).max() < .10)
        s['inside'] = bool(np.abs(d[:2]).max() < .13 and -.045 < d[2] < .018)
        self.stay = self.stay + 1 if s['inside'] and s['folded'] else 0
        s['stayed'] = self.stay > 52
        s['let_go'] = self.dropped > (80 if self.hidden else 25)
        s['early'] = obs['t'] < 400
        return s

    def propose(self, s):
        if s['let_go'] and s['inside'] and s['folded']:
            return None
        if s['inside'] and s['folded'] and not s['stayed']:
            return {'rest': {'act': 'rest', 'expect': {'stayed': True}, 'within': 60},
                    'release': {'act': 'release', 'expect': {'let_go': True}, 'within': 85, 'want': .9}}
        # Still here after 50 ticks in the case? Then our eyes are off. Let go, and rise until the glasses can be seen.
        if s['stayed'] or 0 < self.dropped and not s['let_go']:
            return {'release': {'act': 'release', 'expect': {'let_go': True}, 'within': 85}}
        if self.closed and s['gripped'] and s['folded']:
            if s['over']:
                return {'lower': {'act': 'lower', 'expect': {'inside': True}, 'within': 80},
                        'release': {'act': 'release', 'expect': {'let_go': True}, 'within': 85, 'want': .9}}
            if s['risen']:
                return {'carry': {'act': 'carry', 'expect': {'over': True}, 'within': 200}}
            return {'lift': {'act': 'lift', 'expect': {'risen': True}, 'within': 100}}
        if not s['clear'] and not s['shut1'] and s['early']:
            if s['behind']:
                return {'nudge': {'act': 'nudge', 'expect': {'clear': True}, 'within': 100}}
            return {'behind': {'act': 'behind', 'expect': {'behind': True}, 'within': 100}}
        for i in (1, 0):
            if not s[f'shut{i}'] and not s['astride']:
                if s[f'beside{i}']:
                    return {f'sweep{i}': {'act': f'sweep{i}', 'expect': {f'shut{i}': True}, 'within': 200, 'until': {'pinned': True}},
                            f'sweep{i}_near': {'act': f'sweep{i}_near', 'expect': {f'shut{i}': True}, 'within': 200, 'until': {'pinned': True}, 'want': .9}}
                return {f'drop{i}': {'act': f'drop{i}', 'expect': {f'beside{i}': True}, 'within': 150}}
        if s['astride']:
            return {'pinch': {'act': 'pinch', 'expect': {'gripped': True, 'folded': True}, 'within': 120}}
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
        shape = {'drop': 'drop' + str(i), 'behind': 'behind', 'straddle': 'straddle'}.get(name)
        if shape and shape != self.shape:      # change the fingers only above the glasses, or they hook them
            if self.reach_down() < CLEAR - .015:
                if self.closed:
                    self.closed, self.fingers = False, np.r_[close('ff', 0), close('mf', 0), UP, ANVIL]
                return np.r_[self.drive(self.pos + [0, 0, .1], self.rot), self.fingers]
            self.shape, self.sweeping, self.coming_down = shape, None, False
        if self.back_off and name in ('drop', 'behind'):
            return np.r_[self.drive(self.pos + [0, 0, .1], self.rot), self.fingers]
        if name in ('drop', 'sweep'):
            self.closed, self.grip = False, 0
            f = ('rf', 'ff')[i]
            self.fingers = np.r_[UP, UP, UP, ASIDE]
            self.fingers[SLOT[f]] = POINT
            rot, r = self.hand(self.yaw), .10 if act.endswith('near') else .15
            a = self.fold[i]
            self.sweeping = i
            self.coming_down = name == 'drop' and self.tipw(f)[2] < self.table + CLEAR - .02
            if name == 'drop':
                goal = self.spot(i, a, r, .04 + self.extra)
                self.ramp = a - .1
                goal[2] = self.table + .018
                arm = self.carry_tip(f, POINT, goal, rot)
            else:
                self.ramp = min(self.ramp + .011, a + .7, SHUT[i] + .4)   # keep leaning on it: the eyes may be off
                goal = self.spot(i, self.ramp, r, .012)
                goal[2] = self.table + .018
                arm = self.carry_tip(f, POINT, goal, rot, direct=True, speed=.12)
        elif name in ('behind', 'nudge'):
            self.fingers = np.r_[UP, POINT, UP, ASIDE]
            rot = self.hand(self.yaw)
            goal = self.plate - .04 * self.e if name == 'behind' else self.plate + .03 * self.e
            goal[2] = self.table + .018
            arm = self.carry_tip('mf', POINT, goal, rot, direct=name == 'nudge', speed=.35 if name == 'behind' else .12)
        elif name in ('straddle', 'pinch'):
            rot = self.hand(self.yaw)
            if name == 'straddle':
                self.closed, self.grip, self.dropped = False, 0, 0
                self.fingers = np.r_[close('ff', 0), close('mf', 0), UP, ANVIL]
                goal = self.hold - .025 * self.e
                goal[2] = self.table + GRIP_Z
                if not self.outside and self.tipw('mf')[2] < self.table + .09:
                    goal = self.tipw('th') + [0, 0, .1]
                arm = self.carry_tip('th', ANVIL, goal, rot, direct=not self.outside)
                self.anchor = None
            else:
                self.closed, self.grip = True, min(1, self.grip + .04)
                self.fingers[:8] = np.r_[close('ff', self.grip), close('mf', self.grip)]
                if self.anchor is None:
                    self.anchor = np.r_[self.pos[:2], self.table + GRIP_Z - rot.apply(tip('th', ANVIL))[2]]
                arm = self.drive(self.anchor, rot)
        else:
            if name == 'release':
                self.dropped += 1
                self.closed = self.dropped < 2
                self.fingers[:12] = np.r_[close('ff', .15), close('mf', .15), UP]
                self.fingers[12:] = ANVIL - [0, 0, .3, .3]
                goal, rot = self.pos + [0, 0, .04 if self.dropped > 12 else 0], self.rot
            elif name == 'lift':
                goal = self.pos + [0, 0, .05]
                rot = self.rot
            elif name == 'carry':
                d = self.case - self.plate
                goal = self.pos + np.r_[d[:2], .125 - self.low]
                if self.low < .1 and not self.over:
                    goal[:2] = self.pos[:2]
                rot = self.hand(self.case_yaw)
            elif name in ('lower', 'rest'):
                d = self.case - self.plate
                goal = self.pos + np.r_[d[:2], max(d[2] + .002, .010 - self.low)]
                rot = self.hand(self.case_yaw)
            else:
                goal, rot = self.pos, self.rot
            arm = self.drive(goal, rot, speed=.25)
        return np.r_[arm, np.clip(self.fingers, LOW, HIGH)]
