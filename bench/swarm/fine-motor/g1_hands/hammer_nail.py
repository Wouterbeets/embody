"""Pick up a hammer with the G1's three-finger hand and drive a nail. Eyes: hammer and nail pose. Touch: 33 cells.

The clamp is palm-down over the handle, thumb on one side, two fingers on the other. The face already points down where the
hammer lies, so the hand never has to turn it."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hand import Hand, Held, frame, mat  # noqa: E402

OPEN = np.array([0, .55, 0, .55, .35, .55, .35])
SHUT = np.array([0, -.9, -1.2, 1.5, 1.5, 1.5, 1.5])
TORQUE = np.array([2.0, 1.2, 1.2, 1.2, 1.2, 1.2, 1.2])
MID = np.array([.100, .050, 0])                  # where a 5 cm bar sits in the hand: clamp middle, just off the palm
FACE = np.array([.0976, 0, .1575])               # hammer face in the hammer's frame
HEAD = .0084                                     # nail origin to the top of its head


class Body:
    def reset(self, obs, world):
        self.h, self.held = Hand(obs), Held()
        self.bet, self.clock, self.t0, self.swings, self.aims = None, 0, 0, 0, 0
        self.gripped = self.above = self.around = self.aimed = False
        self.near = self.fumbles = 0
        self.nail0 = obs['things']['nail'][0][2]
        self.table = obs['table_z']
        self.low = None

    # ---- what is true now
    def sense(self, obs):
        h = self.h
        h.update(obs)
        self.things, self.clock = obs['things'], obs['t']
        ham, nail = self.things['hammer_body'], self.things['nail']
        ax = mat(ham[1])
        inhand = h.rot.T @ (ham[0] - h.pos) - MID
        axis = h.rot.T @ ax[:, 2]
        inside = abs(inhand[0]) < .035 and abs(inhand[1]) < .035 and abs(inhand @ [0, 0, 1]) < .13
        pinch = any(f['thumb'] > 3 and f['index'] + f['middle'] > 3 for f in (h.force, h.motor))     # a bar can miss the cells
        self.gripped = bool(inside and pinch and h.ang[3] < 1.45)
        up = ham[0][2] - self.table
        state = {'subject': 'hand', 'settled': obs['t'] >= 25, 'gripped': self.gripped, 'up': bool(up > .15 and self.gripped),
                 'above': self.above, 'around': self.around, 'aimed': self.aimed, 'high': bool(h.pos[2] > nail[0][2] + .17),
                 'depth': int(round((self.nail0 - nail[0][2]) / .008)), 'swing': self.swings, 'stage': self.stage(up)}
        state['deeper'] = bool(self.low is not None and self.low - nail[0][2] > .004)
        return state

    def stage(self, up):
        if not self.gripped:
            return 'fetch'
        return 'strike' if up > .13 else 'lift'

    # ---- what might work
    def propose(self, s):
        if not s['settled']:
            return {'wait': {'act': 'wait', 'expect': {'settled': True}, 'within': 30}}
        if s['stage'] == 'fetch':
            if s['around']:
                return {'close': {'act': 'close', 'expect': {'gripped': True}, 'within': 40}}
            if s['above']:
                return {f'down{g}': {'act': ('down', g), 'expect': {'around': True}, 'within': 80} for g in (5, 3)}
            return {'over': {'act': 'over', 'expect': {'above': True}, 'within': 150}}
        if s['stage'] == 'lift':
            return {'lift': {'act': 'lift', 'expect': {'up': True}, 'within': 80}}
        if s['aimed']:
            return {f'hit{v}': {'act': ('hit', v), 'expect': {'deeper': True}, 'within': 40} for v in (10, 7)}
        return {f'aim{y}': {'act': ('aim', y), 'expect': {'aimed': True}, 'within': 150, 'want': w}
                for y, w in ((45, 1.0), (25, .9), (70, .9))}

    # ---- the hands
    def move(self, obs, bet):
        h, ham, nail = self.h, self.things['hammer_body'], self.things['nail']
        act = bet['act'] if bet else None
        fresh = bet is not None and (bet['id'] != self.bet or bet['within'] > self.left)      # also the same bet again
        name, arg = act if isinstance(act, tuple) else (act, None)
        if fresh:
            self.near = 0
            self.start(name, arg, ham, nail)
        self.bet, self.left = (bet['id'], bet['within']) if bet else (None, 0)
        self.above &= name in ('over', 'down', 'close')
        self.around &= name in ('down', 'close')
        self.aimed &= name in ('aim', 'hit')
        if name in ('over', 'down', 'close'):
            c, R = self.grasp
        if name == 'wait':
            h.shape(OPEN)
            h.to([h.p[0], h.p[1], self.table + .28], h.R, v=.8)
        elif name == 'over':
            h.shape(OPEN)
            if h.p[2] < self.table + .26 and np.linalg.norm((c - h.p)[:2]) > .08:
                h.to([h.p[0], h.p[1], self.table + .28], h.R, v=.8)            # up first, over the hammer
                return h.action()
            d, a = h.to(c + [0, 0, .16], R, v=.8, w=4)
            self.above = self.above or bool(d < .02 and a < .1 and h.lag < .02)
        elif name == 'down':
            h.shape(OPEN)
            d, a = h.to(c, R, v=.4)
            self.around = self.around or bool(d < .004 and h.lag < .012)
        elif name == 'close':
            h.squeeze(TORQUE, SHUT)
        elif name == 'lift':
            h.squeeze(TORQUE, SHUT)
            h.to(self.p0 + [0, 0, .25], self.R0, v=.3 if self.clock - self.t0 > 5 else .1)
        elif name in ('aim', 'hit'):
            h.squeeze(TORQUE, SHUT)
            if self.held.p is None or name == 'aim':
                self.held.learn(h, ham)
            y = np.radians(self.yaw)
            H = np.stack([[0, 0, -1], np.cross([np.cos(y), np.sin(y), 0], [0, 0, -1]), [np.cos(y), np.sin(y), 0]], 1)
            top = nail[0] + [0, 0, HEAD]
            lift = .07 if name == 'aim' else -.05
            p, W = self.held.wrist_for(top + [0, 0, lift] - H @ FACE, H)
            if name == 'aim':
                far = np.linalg.norm((p - h.p)[:2])
                d, a = h.to(p + [0, 0, .06 if far > .08 else 0], W, v=.6, w=3)
                now, R = self.held.now(h)
                off = np.linalg.norm((now + R @ FACE - top)[:2])
                self.near = self.near + 1 if off < .008 and d < .01 and a < .08 and self.held.n >= 8 else 0
                self.aimed = self.near >= 5
                side = (now + R @ FACE - top)[:2]
                if self.clock - self.t0 < 40 and (now + R @ FACE)[2] < top[2] + .01 and np.linalg.norm(side) < .09:
                    self.p0 = h.pos + [0, 0, .0]             # the head is beside or under the nail: step aside before going up
                    away = side / (np.linalg.norm(side) + 1e-6)
                    h.to(self.p0 + np.r_[away * .05, 0], h.R, v=.4)
            else:
                h.to(p, W, v=arg / 10, w=3, soft=50)
                if self.clock - self.t0 > 14:
                    self.aimed = False
        if name != 'hit':
            self.low = None
        return h.action()

    def start(self, name, arg, ham, nail):
        h, self.t0 = self.h, self.clock
        self.p0, self.R0 = h.p.copy(), h.R.copy()
        if name in ('over', 'down'):
            H = mat(ham[1])
            sides = [H[:, 0], H[:, 1], -H[:, 0], -H[:, 1]]
            down = min(sides, key=lambda v: v[2])                       # palm on whichever face of the handle is on top
            R = frame(y=down, z=H[:, 2])
            if R[:, 0] @ [.3, -1, 0] < 0:                               # fingers point away from the body
                R = frame(y=down, z=-H[:, 2])
            grip = (arg or 5) / 100
            self.grasp = ham[0] + H[:, 2] * grip - R @ MID, R
        if name == 'close':
            self.fumbles += 1
            if self.fumbles % 3 == 0:                                  # closed on nothing: go up and look again
                self.above = self.around = False
        if name == 'aim':
            self.yaw, self.aimed = arg, False
            if self.held.p is not None and not self.gripped:
                self.held = Held()
        if name == 'over':
            self.held = Held()
            self.above = self.around = False
        if name == 'hit':
            self.swings += 1
            self.low = nail[0][2]
