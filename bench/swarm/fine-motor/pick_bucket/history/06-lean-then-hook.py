"""Pick up a box, drop it in a bucket, stand the bucket's fallen handle up, hook it and lift.

Every stage is a bet on something that can fail. A lost bet either tries the other way or goes back
to whatever stage the world says it is in, because the stage is read from the scene and not remembered.
"""
import numpy as np

DOWN = np.array([0., -1., 0., 0.])  # flange quaternion, palm to the table, fingers pointing away from the robot
OPEN = np.array([.254, .716, .531, .258, .298, .737, .539, .326, .339, .832, .293, .557, 1.395, -.01, -.188, .229])
SHUT = np.array([.309, 1.062, .9, .445, .299, 1.122, .865, .486, .287, 1.188, .646, .794, 1.395, .108, 1.082, .02])
HOOK = np.array([.1, 1.4, 1.0, 1.0, 0, 1.4, 1.0, 1.0, -.1, 1.4, 1.0, 1.0, .263, 0, 0, 0])
CURL = np.array([.1, 1.4, 1.25, 1.35, 0, 1.4, 1.25, 1.35, -.1, 1.4, 1.25, 1.35, .263, 0, 0, 0])   # HOOK closed around a bar
GRIP = np.array([-.043, -.030, .127])   # flange from box centre, in the box's heading
PIVOT = np.array([.007, 0, .090])       # handle hinge from bucket origin, in the bucket's heading
ARM_Y, BAR_R = .112, .180               # inner face of the handle's side arm; hinge to bar
TIP = .012                              # fingertip radius
HALF_BOX = .045
NUDGES = np.array([[0, 0, 0], [0, 0, -.012], [.012, 0, 0], [-.010, 0, -.006], [0, 0, .010]])
SEAT = np.array([.048, 0, -.086])        # where a hooked bar sits, from the flange


def matrix(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def turn(yaw):
    c, s = np.cos(yaw), np.sin(yaw)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


class Body:
    def reset(self, obs, world):
        self.dt = world.dt
        self.ref, self.yaw = obs['R']['pos'].copy(), 0.
        self.fingers = np.clip(obs['R']['fingers'], 0, .263)
        self.sag = np.zeros(3)
        self.bet, self.k, self.table = None, 0, obs['table_z']
        self.trail, self.calm = [], {}
        self.raises, self.slipped = 0, False
        self.see(obs)
        self.floor = self.base

    # ---- what the scene looks like, in a few numbers
    def steady(self, name, value, jump):
        """Average a reading for as long as it stays put. Start again when it moves."""
        old, n = self.calm.get(name, (value, 0))
        if np.max(np.abs(value - old)) > jump:
            old, n = value, 0
        n = min(n + 1, 60)
        self.calm[name] = old + (value - old) / n, n
        return self.calm[name][0]

    def see(self, obs):
        t = obs['things']
        self.box, m = t['boxed_food_0'][0], matrix(t['boxed_food_0'][1])
        self.box_tilt = float(np.arccos(np.clip(m[2, 2], -1, 1)))
        self.box = self.steady('box', self.box, .008)
        self.box_yaw = float(self.steady('box_yaw', np.arctan2(m[1, 0], m[0, 0]), .05))
        self.bucket, m = t['bucket'][0], matrix(t['bucket'][1])
        # lowest corner of the bucket's base: it hangs a little tilted, and all four corners have to rise
        self.base = float(self.bucket[2] - .08 * m[2, 1] - .17 * abs(m[2, 0]) - .125 * abs(m[2, 2]))
        self.bucket = self.steady('bucket', self.bucket, .008)
        self.bucket_yaw = float(self.steady('bucket_yaw', np.arctan2(-m[1, 0], -m[0, 0]), .05))
        self.B = turn(self.bucket_yaw)
        self.pivot = self.bucket + self.B @ PIVOT
        along = matrix(t['bucket_link_0'][1])[:, 0]
        self.angle = float(np.arctan2(along[2], -(along @ self.B[:, 0])))   # 0 fallen, pi/2 upright
        if self.angle < -1:
            self.angle += 2 * np.pi
        self.pos = obs['R']['pos'].copy()
        self.touch = obs['touch']
        self.lag = self.fingers - obs['R']['fingers']
        self.creep = np.max(np.abs(obs['R']['fingers'] - getattr(self, 'q', obs['R']['fingers'])))
        self.q = obs['R']['fingers'].copy()
        self.trail = (self.trail + [self.pos])[-9:]
        # A tracker may report the box late, so compare it with where the hand was, at the best matching moment.
        want = self.box + turn(self.box_yaw) @ GRIP
        then = min(self.trail, key=lambda p: np.linalg.norm(want - p))
        self.near_box = np.linalg.norm(want - then) < .045
        self.box_now = self.box + self.pos - then if self.near_box else self.box

    def sense(self, obs):
        self.see(obs)
        in_bucket = self.B.T @ (self.box - self.bucket)
        inside = abs(in_bucket[0]) < .17 and abs(in_bucket[1]) < .12 and in_bucket[2] < .09
        self.state = {
            'subject': 'hand',
            'boxed': bool(inside),
            'held': bool(self.box[2] > self.table + HALF_BOX + .03 and self.near_box and not inside),
            'clear': bool(self.box[2] > self.table + .30),
            'at_box': bool(self.near(self.box + turn(self.box_yaw) @ GRIP, .008)),
            'over_bucket': bool(np.linalg.norm((self.box_now - self.drop())[:2]) < .03),
            'ajar': bool(self.angle > .45),
            'slipped': self.slipped,
            'upright': bool(1.15 < self.angle < 1.95),
            'hooked': bool(self.base > self.floor + .015),
            'high': bool(self.base > self.floor + .20),
        }
        return self.state

    def near(self, p, tol):
        return np.linalg.norm(self.pos - p) < tol

    def drop(self):
        return self.bucket + self.B @ np.array([.02, 0, .13])

    def propose(self, s):
        def ways(names, expect, within, **more):
            return {n: dict(act=n, expect=expect, within=within, **more) for n in names}
        if s['high']:
            return None
        if not s['boxed']:
            if s['held'] and s['clear']:
                if s['over_bucket']:
                    return ways(['let_go'], {'boxed': True}, 90)
                return ways(['carry'], {'over_bucket': True}, 200, void={'held': False})
            if s['at_box'] or s['held']:
                return ways(['squeeze', 'squeeze_low'], {'held': True, 'clear': True}, 150)
            return ways(['reach', 'reach_wide'], {'at_box': True}, 260)
        if s['hooked']:
            return ways(['lift'], {'high': True}, 200)
        if s['upright']:
            return ways(['hook', 'hook_front'], {'hooked': True}, 330, until={'ajar': False})
        return ways(['raise_left', 'raise_right'], {'upright': True}, 420, until={'slipped': True})

    # ---- contact, from the fingertips if they can feel and from the fingers' own lag if they cannot
    def gripped(self):
        if self.touch:
            return self.touch['Rth'] > 3 and self.touch['Rff'] + self.touch['Rmf'] + self.touch['Rrf'] > 3
        return self.k > 8 and self.creep < .004

    def leaning(self, finger):
        """Is this fingertip pressed sideways against something?"""
        if self.touch:
            return self.touch['R' + finger] > 1.
        return abs(self.lag[0 if finger == 'ff' else 8]) > .05

    # ---- acts: each returns a flange goal, a heading, finger targets and a speed
    def move(self, obs, bet):
        name = bet['act'] if bet else 'stay'
        if bet is not self.bet:
            self.bet, self.k, self.mem, self.slipped = bet, 0, {'start': self.pos.copy()}, False
        goal, yaw, fingers, speed = getattr(self, 'do_' + name.split('_')[0])(name)
        self.k += 1
        step = goal - self.ref
        far = np.linalg.norm(step)
        step *= min(1, speed * self.dt / max(far, 1e-9))
        self.ref = self.ref + step
        self.yaw += np.clip(yaw - self.yaw, -.8 * self.dt, .8 * self.dt)
        self.fingers = self.fingers + np.clip(fingers - self.fingers, -4 * self.dt, 4 * self.dt)
        lead = .40 * step / self.dt                     # the arm trails its target by about 0.4 s
        if far < .002:
            self.sag[2] = np.clip(self.sag[2] + .02 * (self.ref - self.pos)[2], -.02, .05)
        h = self.yaw / 2
        quat = np.array([0., -np.cos(h), -np.sin(h), 0.])   # heading turn applied to DOWN
        return np.r_[self.ref + lead + self.sag, quat, self.fingers]

    def at(self, goal, tol=.006):
        """True once the flange is there; remembered for the rest of this act."""
        return np.linalg.norm(self.pos - goal) < tol

    def stage(self, goals):
        """Walk through (goal, tolerance) pairs in order and return the index in force."""
        i = self.mem.setdefault('i', 0)
        if i < len(goals) - 1 and self.at(*goals[i]):
            self.mem['i'] = i = i + 1
            self.mem['since'] = self.k
        return i

    def do_stay(self, name):
        return self.ref, self.yaw, self.fingers, .1

    def do_reach(self, name):
        grip = self.box + turn(self.box_yaw) @ GRIP
        high = grip + [0, 0, .14 if name == 'reach' else .22]
        i = self.stage([(high, .02), (grip, .0)])
        return [high, grip][i], self.box_yaw, OPEN, [.7, .3][i]

    def do_squeeze(self, name):
        s = self.mem['start'] - [0, 0, .008 if name == 'squeeze_low' else 0]
        if self.k > 6 and self.gripped():
            self.mem.setdefault('firm', self.k)
        if self.k < min(self.mem.get('firm', 99) + 6, 35):
            return s, self.yaw, SHUT, .1
        return np.r_[s[:2], self.table + .52], self.yaw, SHUT, .4

    def do_carry(self, name):
        goal = self.pos + self.drop() - self.box_now
        goal[2] = self.table + .50
        return goal, self.bucket_yaw, SHUT, .5

    def do_let(self, name):
        s = self.mem['start']
        low = np.r_[s[:2], self.bucket[2] + .13 + GRIP[2]]
        if self.mem.get('open') or self.at(low, .015):
            self.mem['open'] = 1
            return low, self.yaw, OPEN, .3
        return low, self.yaw, SHUT, .4

    def tip(self, finger):
        """Fingertip ball from the flange, in the hand's heading, for the HOOK shape."""
        return {'ff': np.array([.027, .060, -.104]), 'rf': np.array([.027, -.060, -.104])}[finger]

    def bar(self, a, r=BAR_R):
        return self.pivot + self.B @ np.array([-r * np.cos(a), 0, r * np.sin(a)])

    def do_raise(self, name):
        # Lean a fingertip on the inside of the handle's side arm just under it, drag it up by friction, then
        # slide the hooked fingers beneath the bar and carry it over the top.
        finger, way = ('ff', 1.) if name == 'raise_left' else ('rf', -1.)
        if 'nudge' not in self.mem:
            self.mem['nudge'] = NUDGES[self.raises % len(NUDGES)]   # eyes may be off by a constant: vary the aim
            self.raises += 1
        off = self.B @ (self.tip(finger) - self.mem['nudge'])
        inn = way * self.B @ np.array([0, 1., 0])
        side = (ARM_Y - TIP) * inn
        start = self.bar(0, .145) + side - off - [0, 0, .022]
        above = start - .025 * inn + [0, 0, .16]
        i = self.stage([(above, .02), (start - .025 * inn, .008), (start, -1), (start, 0)])
        if i < 2:
            return [above, start - .025 * inn][i], self.bucket_yaw, HOOK, [.6, .3][i]
        if i == 2:
            press = self.mem['press'] = min(self.mem.get('press', -.025) + .12 * self.dt, .045)
            if self.leaning(finger) or press >= .045:
                self.mem['i'] = 3
                self.mem['press'] += .012
            return start + press * inn, self.bucket_yaw, HOOK, .2
        a = self.mem['a'] = min(self.mem.get('a', 0) + .9 * self.dt, np.pi / 2)
        if a > .6 and self.angle < a - .55:
            self.slipped = True
        under = np.clip((a - .15) / .3, 0, 1)              # from beside the arm to beneath the bar
        rise = np.clip((a - .5) / .8, 0, 1)                # then press up, so that the bar settles in the hook
        tip = self.bar(a, .145 + .035 * under) - [0, 0, .022] + [0, 0, .035 * rise] - .012 * under * self.B[:, 0]
        return tip + side + self.mem['press'] * (1 - under) * inn - off, self.bucket_yaw, HOOK, .5

    def do_hook(self, name):
        # The hook is already beneath the bar when the raise ends. Keep the bar resting on it while sliding along to
        # the middle, close the fingers round it, then pull up over the hinge: tension stands the handle up.
        # hook_front lets go and comes in again from the far side, for a hand that is somewhere else.
        bar = self.bar(np.clip(self.angle, 1.1, 1.9))
        seat = bar - self.B @ SEAT
        if name == 'hook_front':
            low = seat - [0, 0, .035]
            goals = [(low + self.B @ np.array([.06, 0, 0]), .012), (low, .01), (seat, .012), (seat, 0)]
        else:
            goals = [(seat, .012), (seat, 0)]
        i = self.stage(goals)
        if i < len(goals) - 1:
            self.mem['p'] = seat
            return goals[i][0], self.bucket_yaw, HOOK, .3
        p, held = self.mem['p'], self.k - self.mem['since']
        if held < 20:
            return p, self.bucket_yaw, CURL, .3
        over = self.bar(np.pi / 2) - self.B @ SEAT
        return np.r_[over[:2], p[2] + .10], self.bucket_yaw, CURL, .12

    def do_lift(self, name):
        s = self.mem['start']
        return s + [0, 0, .32], self.yaw, CURL, .25
