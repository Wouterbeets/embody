"""Slide a computer mouse onto its pad with three fingertips, then click the left button with one.

The arm follows its target like a slow spring (time constant 0.4 s), so targets are led: asking for
`here + 0.4 * velocity` gives that velocity. `hinges`, which would show the button move, is never read.
"""
import numpy as np

from hand import matrix, quat, rotvec, tip, turn

UP = np.array([0, 0, 1.0])
LOWEST = np.array([-.47, -.196, -.174, -.227] * 3 + [.263, -.105, -.189, -.162])
HIGHEST = np.array([.47, 1.61, 1.709, 1.618] * 3 + [1.396, 1.163, 1.644, 1.719])
STIFF, LIFT, UNSPIN, BEHIND = 2.0, .4, 1.5, .022
RAKE = [0, 1.0, .6, .2]          # finger hanging straight down
FLAT = [0, -.15, 0, 0]           # finger out of the way
THUMB = [.263, -.1, 1.6, 0]      # folded over the palm
SHOVE_SPEED, PRESS_SPEED = .30, .08
HALF_WIDTH, HALF_LENGTH, LOW, HIGH = .056, .112, .013, .085      # of the mouse; fingertip heights over the table
MARK = np.array([0, -.052])      # the point the benchmark judges, left and forward of the mouse body's origin
SPOTS = [('mf', .008, .0), ('mf', .012, .02), ('ff', .006, .0), ('rf', .006, .01), ('mf', .004, -.015)]


def flat(v):
    v = np.array([v[0], v[1], 0.0])
    return v / np.linalg.norm(v)


class Body:
    def reset(self, obs, world):
        self.dt, self.spot, self.contact_z, self.seen = world.dt, 0, None, None
        self.fingers = np.array(obs['R']['fingers'], float)
        self.was, self.shoving, self.clear, self.leaving = None, False, False, False
        self.square, self.yaw0, self.steps, self.start = np.array([0, 1.0, 0]), 0.0, 0, None
        self.reach = HALF_WIDTH
        self.look(obs)

    # ---- senses
    def look(self, obs):
        me, things = obs['R'], obs['things']
        self.p, self.r = me['pos'], matrix(me['quat'])
        self.q = np.array(me['fingers'], float)
        self.table = obs['table_z']
        raw = {k: things[k] for k in ('link_3', 'link_0', 'mousepad')}
        if raw['link_3'][0] is not self.was:       # a new look at the scene
            self.was = raw['link_3'][0]
            fresh = np.r_[raw['link_3'][0], flat(matrix(raw['link_3'][1])[:, 2]), raw['link_0'][0], raw['mousepad'][0]]
            jump = self.seen is None or np.abs(fresh - self.seen)[[0, 1, 6, 7]].max() > .006
            self.seen = fresh if jump else self.seen + .3 * (fresh - self.seen)
        self.mouse, self.fwd = self.seen[:3], flat(self.seen[3:6])
        self.button, self.pad = self.seen[6:9], self.seen[9:12]
        self.left = np.cross(UP, self.fwd)
        self.tips = {f: self.p + self.r @ tip(self.q, f) for f in ('ff', 'mf', 'rf')}
        self.lag = self.fingers - self.q       # motor torque is 2 Nm per radian of this
        self.touch = obs['touch']

    def push_felt(self):
        if self.touch:
            return sum(self.touch['R' + f] for f in ('ff', 'mf', 'rf')) > 1
        return float(np.abs(self.lag[[1, 2, 5, 6, 9, 10]]).sum()) > .30

    def press_felt(self, finger):
        if self.touch:
            return self.touch['R' + finger] > 1
        i = {'ff': 0, 'mf': 4, 'rf': 8}[finger]
        return float(np.abs(self.lag[i + 1:i + 4]).sum()) > .15

    def sense(self, obs):
        self.look(obs)
        height = self.tips['mf'][2] - self.table
        mark = self.mouse[:2] + (MARK[1] * self.fwd)[:2]
        self.off = float(np.linalg.norm(mark - self.pad[:2]))
        if not self.shoving:
            self.aim(mark)
        mid = self.tips['mf'] - self.middle()
        side, along = mid @ self.square - self.reach, mid @ np.cross(self.square, UP)
        if self.start is not None:             # whole steps of 3 cm the mouse has come closer
            self.steps = max(self.steps, self.base + int((self.start - self.off) / .03))
        home = self.off < .10
        self.clear = home and (self.clear or height > .095)
        finger = SPOTS[self.spot % len(SPOTS)][0]
        t, goal = self.tips[finger], self.goal_spot()
        level = t[2] - self.table
        if self.leaving and level > .075:
            self.leaving, self.spot = False, self.spot + 1
            return self.sense(obs)
        over = np.linalg.norm((t - goal)[:2]) < .012 and level < .062
        felt = bool(over and self.press_felt(finger))
        if not felt:
            self.contact_z = None
        elif self.contact_z is None:
            self.contact_z = t[2]
        return {'subject': 'hand', 'home': home, 'clear': self.clear,
                'beside': bool(-.01 < side < .07 and abs(along) < .04 and height < (.03 if self.shoving else .019)),
                'touching': bool(height < .04 and self.push_felt()), 'over': bool(over), 'felt': felt,
                'deep': bool(felt and self.contact_z - t[2] > .003), 'steps': self.steps,
                'spot': self.spot % len(SPOTS)}

    def middle(self):
        return self.mouse - BEHIND * self.fwd      # keeps the front finger off the button

    def aim(self, mark):
        """Choose the side to push from: the long left side if that is roughly away from the pad, else straight behind."""
        back = -flat(np.r_[self.pad[:2] - mark, 0])
        if self.off > .10:
            self.square = self.left if back @ self.left > .8 else back
            c, l = self.square @ self.left, self.square @ self.fwd
            self.reach = float(np.hypot(HALF_WIDTH * c, HALF_LENGTH * l))
        self.yaw0 = np.arctan2(self.fwd[1], self.fwd[0])
        self.start, self.base = self.off, self.steps

    def goal_spot(self):
        _, left, fwd = SPOTS[self.spot % len(SPOTS)]
        return self.button + left * self.left + fwd * self.fwd

    # ---- bets
    def propose(self, s):
        if not s['home']:
            if not s['beside']:
                return {'reach': {'act': 'reach', 'expect': {'beside': True}, 'within': 130}}
            if not s['touching']:
                return {'meet': {'act': 'shove', 'expect': {'touching': True}, 'within': 40},
                        'reset': {'act': 'rise', 'expect': {'beside': False}, 'within': 40, 'want': .3}}
            return {'shove': {'act': 'shove', 'expect': {'steps': s['steps'] + 1}, 'within': 40},
                    'reset': {'act': 'rise', 'expect': {'beside': False}, 'within': 40, 'want': .3}}
        if not s['clear']:         # opening the hand against the mouse would flick it away
            return {'part': {'act': 'part', 'expect': {'clear': True}, 'within': 40}}
        if not s['over']:
            return {'hover': {'act': 'hover', 'expect': {'over': True}, 'within': 90}}
        if not s['felt']:
            return {'press': {'act': 'press', 'expect': {'felt': True}, 'within': 40},
                    'other': {'act': 'next', 'expect': {'over': False}, 'within': 40, 'want': .3}}
        if not s['deep']:
            return {'click': {'act': 'press', 'expect': {'deep': True}, 'within': 25},
                    'other': {'act': 'next', 'expect': {'over': False}, 'within': 40, 'want': .3}}
        # A click on the pad ends the episode. Still being here means it did not register.
        return {'hold': {'act': 'press', 'expect': {'deep': False}, 'within': 15, 'want': .2},
                'other': {'act': 'next', 'expect': {'over': False}, 'within': 40, 'want': .5}}

    # ---- hands
    def go(self, finger, want, speed, pose, forward=None):
        """Bring one fingertip to `want`, hand square to the push."""
        # where that fingertip will be once the fingers have reached their pose
        later = self.p + self.r @ tip(pose, finger)
        off = want - later
        if forward is not None:
            off[2] = LIFT * (want[2] - self.tips[finger][2])       # grip on the wall holds the height; pressing down only adds drag
        v = 6 * off
        v *= min(1, speed / max(np.linalg.norm(v), 1e-9))
        if forward is not None:
            v = v + forward
        # finger motors are soft: lean past the pose by what is still missing
        self.fingers = np.clip(pose + np.clip(STIFF * (pose - self.q), -.6, .6), LOWEST, HIGHEST)
        # the row of fingers stays square to the push, and leans against any spin of the mouse
        spin = np.arctan2(self.fwd[1], self.fwd[0]) - self.yaw0 if self.shoving else 0.0
        spin = (spin + np.pi) % (2 * np.pi) - np.pi
        x = -matrix([np.cos(UNSPIN * spin / 2), 0, 0, -np.sin(UNSPIN * spin / 2)]) @ self.square
        goal = np.stack([x, np.cross(-UP, x), -UP], 1)
        w = 4 * rotvec(goal @ self.r.T)
        w *= min(1, 3 / max(np.linalg.norm(w), 1e-9))
        return np.r_[self.p + .4 * v, quat(turn(.57 * w) @ self.r), self.fingers]

    def pose(self, down):
        return np.r_[np.concatenate([RAKE if f in down else FLAT for f in ('ff', 'mf', 'rf')]), THUMB]

    def move(self, obs, bet):
        act = bet['act'] if bet else 'hold'
        table = self.table * UP
        self.shoving = act == 'shove'
        all3 = self.pose(('ff', 'mf', 'rf'))
        now = self.tips['mf']
        ground = lambda v, h: np.array([v[0], v[1], 0]) + table + h * UP  # noqa: E731
        ahead = np.cross(self.square, UP)
        if act == 'reach':
            start = self.middle() + (self.reach + .035) * self.square
            away = np.linalg.norm((now - start)[:2])
            if away > .03 and now[2] < self.table + .07:      # low and in the wrong place: straight up first
                return self.go('mf', ground(now, .15), .5, all3)
            height = LOW if away < .03 else HIGH + .3 * min(away, .3)
            return self.go('mf', ground(start, height), .9, all3)
        if act == 'shove':
            aim = self.pad - (self.mouse + MARK[1] * self.fwd)
            tilt = np.clip(flat(aim) @ ahead, -.25, .25)
            slide = SHOVE_SPEED * flat(tilt * ahead - self.square)
            level = self.middle() + (now - self.middle()) @ self.square * self.square      # stay behind the middle
            return self.go('mf', ground(level, LOW), .15, all3, slide)
        if act == 'part':
            gap = (now - self.middle()) @ self.square - self.reach
            if gap < .03:
                return self.go('mf', now + .05 * self.square, .3, all3)
            return self.go('mf', ground(now, .15), .5, all3)
        if act == 'rise':
            return self.go('mf', ground(now, .15), .5, all3)
        finger = SPOTS[self.spot % len(SPOTS)][0]
        pose = self.pose((finger,))
        goal, t = self.goal_spot(), self.tips[finger]
        if act == 'hover':
            away = np.linalg.norm((t - goal)[:2])
            return self.go(finger, ground(goal, .055 if away < .02 else .085), .7, pose)
        if act == 'press':
            sink = ground(goal, t[2] - self.table)
            return self.go(finger, sink, .1, pose, -PRESS_SPEED * UP)
        if act == 'next':
            self.leaving = True
            return self.go(finger, ground(t, .15), .5, pose)
        return self.go('mf', now, .1, all3)
