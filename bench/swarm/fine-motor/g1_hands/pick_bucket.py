"""Put a box of food in a bucket, then lift the bucket by its handle, with the G1's three-finger hand.

The handle is a thin bar lying just below the rim. The hand straddles the wall, the two fingers press on the bar from inside and
drag it up by friction; once it is clear the fingers close into a fist around it and the bar turns freely inside."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hand import Hand, Held, frame, mat  # noqa: E402

OPEN = np.array([0, .55, 0, .55, .35, .55, .35])
SHUT = np.array([0, -.9, -1.2, 1.5, 1.5, 1.5, 1.5])
FIST = np.array([0, -.9, -1.4, 1.57, 1.74, 1.57, 1.74])
HOOK = np.array([0, .55, 0, 1.5, 1.0, 1.5, 1.0])   # fingers only: the thumb would hold on to the wall and lift the bucket by it
SOFT = np.array([2.0, 1.2, 1.2, .5, .5, .5, .5])
FULL = np.array([2.0, 1.2, 1.2, 1.2, 1.2, 1.2, 1.2])
HALF = np.array([.028, .073, .045])               # the food box
BAR = np.array([.108, .062, 0])                  # handle bar in the hand when straddling the wall
CORNERS = np.array([[x, -.08, z] for x in (-.18, .16) for z in (-.13, .12)])
PIVOT, ARM = np.array([-.0072, .0900, -.005]), .180


class Body:
    def reset(self, obs, world):
        self.h, self.held = Hand(obs), Held()
        self.bet, self.left = None, 0
        self.flags = dict.fromkeys(('above', 'around', 'placed', 'over', 'astride'), False)
        self.top, self.box, self.fumbles = False, np.array([.102, .062, 0]), 0
        self.table, self.z0 = obs['table_z'], None

    def bar(self, theta):
        """Centre of the handle bar in the world with the hinge at theta."""
        p, R = self.bucket
        return p + R @ (PIVOT + ARM * np.array([np.cos(theta), np.sin(theta), 0]))

    def sense(self, obs):
        h, f = self.h, self.flags
        h.update(obs)
        self.t, th = obs['t'], obs['things']
        self.food = th['boxed_food_0'][0], mat(th['boxed_food_0'][1])
        self.bucket = th['bucket'][0], mat(th['bucket'][1])
        self.theta = obs['hinges']['bucket_joint_0']
        if obs['t'] == 24:
            self.z0 = (self.bucket[0] + CORNERS @ self.bucket[1].T)[:, 2].min()
        inb = self.bucket[1].T @ (self.food[0] - self.bucket[0])
        inside = abs(inb[0] + .01) < .16 and abs(inb[2] + .005) < .115 and -.08 < inb[1] < .06
        fin = h.rot.T @ (self.food[0] - h.pos) - self.box
        pinch = h.force['thumb'] > 2 and h.force['index'] + h.force['middle'] > 2
        gripped = pinch and np.abs(fin).max() < .045 and not (h.f == OPEN).all()
        bar = h.rot.T @ (self.bar(self.theta) - h.pos)
        fist = pinch or h.force['index'] + h.force['middle'] + h.force['palm'] > 1
        hooked = self.theta > .15 and min(h.ang[4], h.ang[6]) > 1.4      # curled round it: it can rest where there are no cells
        slack = .05 if hooked and h.slow < 8 else 0                       # a late camera leaves the bar behind a moving hand
        got = bool((fist or hooked) and .06 - slack < bar[0] < .16 + slack and -slack < bar[1] < .105 + slack and abs(bar[2]) < .06 + slack)
        up = 0 if self.z0 is None else (self.bucket[0] + CORNERS @ self.bucket[1].T)[:, 2].min() - self.z0
        self.top = bool(got and self.theta > (.5 if self.top else 1.25))
        s = {'subject': 'hand', 'settled': obs['t'] >= 25, 'gripped': bool(gripped), 'inside': bool(inside), 'bar': got,
             'boxup': bool(self.food[0][2] > self.table + .12), 'turn': int(np.clip(self.theta / .25, 0, 8)),
             'top': self.top, 'free': bool(self.theta > .3), 'lifted': bool(up > .05), 'high': bool(up > .19)}
        s |= {k: bool(v) for k, v in f.items()}
        s['stage'] = 'box' if not inside or (gripped and not f['placed']) else 'handle'
        return s

    def propose(self, s):
        bet = lambda name, within, want=1.0, act=None, **e: {name: {'act': act or name, 'expect': e, 'within': within, 'want': want}}
        if not s['settled']:
            return bet('wait', 30, settled=True)
        if s['stage'] == 'box':
            if s['gripped']:
                if not s['boxup'] and not s['placed']:
                    return bet('raise', 60, boxup=True)
                if s['placed']:
                    return bet('drop', 40, inside=True, gripped=False)
                return bet('carry', 150, placed=True)
            if s['around']:
                return bet('close', 40, gripped=True)
            if s['above']:
                return bet('down', 80, around=True) | bet('down-low', 80, .9, around=True)
            return bet('reach', 150, above=True)
        if s['bar']:
            if s['top']:
                return bet('lift', 120, high=True) if s['lifted'] else bet('hoist', 100, lifted=True)
            if s['free']:
                return bet('swing', 100, top=True)
            return bet('drag', 60, free=True)
        if s['astride']:
            return bet('press', 40, bar=True)
        if s['over']:
            return bet('straddle', 80, astride=True) | bet('straddle-left', 80, .9, astride=True)
        return bet('rim', 150, over=True)

    def move(self, obs, bet):
        h, f = self.h, self.flags
        name = bet['act'] if bet else None
        if bet and (name != self.bet or bet['within'] > self.left):       # a new bet, even if it is the same one again
            self.start(name)
        self.bet, self.left = name, bet['within'] if bet else 0
        for k, by in (('above', ('reach', 'down', 'down-low')), ('around', ('down', 'down-low', 'close')), ('placed', ('carry', 'drop')),
                      ('over', ('rim', 'straddle', 'straddle-left')), ('astride', ('straddle', 'straddle-left', 'press'))):
            f[k] &= name in by
        if name == 'wait':                       # back and up while things settle: the hand starts right beside the bucket
            h.shape(OPEN)
            h.to([-.50, h.p[1], self.table + .40], h.R, v=.8)
        elif name in ('reach', 'down', 'down-low'):
            c, R = self.goal
            h.shape(OPEN)
            if name == 'reach' and h.p[2] < self.table + .38 and np.linalg.norm((c - h.p)[:2]) > .10:
                h.to([-.50, h.p[1], self.table + .40], h.R, v=.8)              # up first: the bucket may stand in the way
            elif name == 'reach':
                d, a = h.to(c + [0, 0, .14], R, v=.8, w=4)
                f['above'] |= d < .02 and a < .1 and h.lag < .02
            else:
                d, a = h.to(c, R, v=.4)
                f['around'] |= d < .004 and h.lag < .012
        elif name == 'close':
            h.squeeze(FULL, SHUT)
        elif name == 'raise':
            h.squeeze(FULL, SHUT)
            h.to(self.p0 + [0, 0, .25], self.R0, v=.3 if self.t - self.t0 > 5 else .1)
        elif name == 'carry':
            h.squeeze(FULL, SHUT)
            self.held.learn(h, (obs['things']['boxed_food_0']))
            p, B = self.bucket
            W = np.stack([-B[:, 0], B[:, 2], B[:, 1]], 1)            # the box as the bucket would like it: long side along the bar
            W = W if W[:, 0] @ self.food[1][:, 0] > 0 else W @ np.diag([-1, -1, 1])
            spot = p + B @ [-.045, 0, -.005]
            q, R = self.held.wrist_for(spot + [0, 0, .075], W)
            far = np.linalg.norm((q - h.p)[:2])
            high = .13 if far > .04 else 0
            if h.p[2] < q[2] + high - .06 and far > .12:             # up before across: the box must clear the rim
                h.to([h.p[0], h.p[1], q[2] + high], h.R, v=.5)
            else:
                d, a = h.to(q + [0, 0, high], R, v=.5, w=2)
                f['placed'] |= d < .01 and high == 0
        elif name == 'drop':
            h.shape(OPEN)
        elif name == 'rim':
            c, R = self.wall()
            h.shape(OPEN)
            if h.p[2] < c[2] + .10 and np.linalg.norm((c - h.p)[:2]) > .05:
                h.to([h.p[0], h.p[1], c[2] + .16], h.R, v=.6)
            else:
                d, a = h.to(c + [0, 0, .13], R, v=.7, w=4)
                f['over'] |= d < .015 and a < .08 and h.lag < .02
        elif name in ('straddle', 'straddle-left'):
            c, R = self.wall(.03 if name.endswith('left') else 0)
            h.shape(OPEN)
            d, a = h.to(c, R, v=.3)
            f['astride'] |= d < .006 and h.lag < .012
        elif name == 'press':
            h.squeeze(SOFT, HOOK)
        elif name in ('drag', 'swing', 'hoist', 'lift'):
            if self.theta < .35:  # once the bar is over the rim the fingertips curl in under it
                h.squeeze(SOFT, HOOK if self.theta < .07 else np.r_[HOOK[:3], 1.5, 1.74, 1.5, 1.74])
            else:                  # the thumb stays out until the bar is up, or it clamps the bar and the bucket turns with it
                h.squeeze(FULL, FIST if name in ('hoist', 'lift') else np.r_[HOOK[:3], FIST[3:]])
            if name in ('drag', 'swing'):
                here = h.rot.T @ (self.bar(self.theta) - h.pos)
                lead = min(self.theta + (.15 if self.theta < .35 else .35), 1.62)
                tilt = np.radians(30) * np.clip((self.theta - .3) / 1.0, 0, 1)
                R = self.wall()[1] @ frame(y=[0, 1, 0], x=[1, 0, 0])
                R = R @ np.array([[np.cos(tilt), np.sin(tilt), 0], [-np.sin(tilt), np.cos(tilt), 0], [0, 0, 1]])
                h.to(self.bar(lead) - R @ here, R, v=.12 if self.theta < .35 else .25, w=1.5)
            else:
                h.to(self.pull, self.R0, v=.25)
        return h.action()

    def wall(self, side=0.0):
        """Wrist pose that has the near wall and the bar between thumb (outside) and fingers (inside)."""
        p, B = self.bucket
        x = -B[:, 0] * [1, 1, 0]
        R = frame(y=[0, 0, -1], x=x)
        return self.bar(0) + B[:, 2] * side - R @ BAR, R

    def start(self, name):
        h, self.t0 = self.h, self.t
        self.p0, self.R0 = h.p.copy(), h.R.copy()
        if name in ('reach', 'down', 'down-low'):
            p, F = self.food                     # clamp the thinnest side that is not on top; deep, but fingertips off the table
            top = int(np.argmax(np.abs(F[2])))
            thin = min((i for i in range(3) if i != top), key=lambda i: HALF[i])
            x = F[:, thin] if F[0, thin] > 0 else -F[:, thin]
            R = frame(y=[0, 0, -1], x=x * [1, 1, 0])
            self.box = np.array([.102, max(HALF[top] + .017, .107 - HALF[top]), 0])
            self.goal = p - R @ self.box - [0, 0, .008 if name == 'down-low' else 0], R
        if name == 'hoist' or name == 'lift' and self.bet != 'hoist':  # one target for the whole way up: a new one each time
            self.pull = np.array([-.38, -.13, self.table + .60])       # climbs out of the arm's reach. In towards the shoulder,
                                                                       # where a palm-down wrist can go 5 cm higher
        if name == 'close':
            self.fumbles += 1
            if self.fumbles % 3 == 0:            # twice closed on nothing: go up and look again
                self.flags['around'] = self.flags['above'] = False
        if name == 'reach':
            self.held = Held()
