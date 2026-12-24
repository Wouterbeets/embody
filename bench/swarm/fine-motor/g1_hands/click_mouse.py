"""Sweep a mouse onto its pad with the back of the G1's hand, then press the left button with the index finger.

The mouse is 23 x 11 cm and weighs 1.1 kg: too wide to clamp, so it is pushed, not carried. The back of the hand is the
longest flat face this hand has, and pushing in line with the mouse's own axis keeps the mouse from turning."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hand import Hand, frame, mat  # noqa: E402

FLAT = np.array([0, 0, 0, 0, 0, 0, 0.])
POINT = np.array([0, .72, -1.5, .6, .4, .1, .1])     # index leads, the rest is out of the way
SIDE, BACK = .058, .026                              # half the mouse's width; how far the back of the hand is from the wrist axis
BUTTON = np.array([.075, .030, .036])                # middle of the left button's top, along the mouse, to its left, up
GO = .20                                             # how far to sweep. The pad starts 11 cm away and ends 39 cm away


class Body:
    def reset(self, obs, world):
        self.h = Hand(obs)
        self.bet, self.seen, self.zero = None, -9, None
        self.flags = dict.fromkeys(('beside', 'down', 'back', 'over'), False)

    def sense(self, obs):
        h, f = self.h, self.flags
        h.update(obs)
        self.t, self.table = obs['t'], obs['table_z']
        p, q = obs['things']['link_3']
        B = mat(q)
        ahead = B[:, 2] * [1, 1, 0]
        self.p, self.ahead = p, ahead / np.linalg.norm(ahead)
        self.left = np.array([-self.ahead[1], self.ahead[0], 0])
        pad = obs['things']['mousepad'][0]
        mid = p - .052 * self.ahead                                # what the pad must hold is the middle of the mouse
        self.togo = float(mid[1] - (pad[1] + .25 - GO))
        press = obs['hinges']['mouse_joint_0']
        if self.zero is None:
            self.zero = press
        self.tip = obs['R']['tips']['index']
        s = {'subject': 'hand', 'settled': obs['t'] >= 10, 'onpad': bool(np.linalg.norm((mid - pad)[:2]) < .125),
             'arrived': bool(self.togo < .01), 'clicked': bool(press - self.zero > .0015), 'touch': bool(h.force['index'] > .5)}
        return s | {k: bool(v) for k, v in f.items()}

    def propose(self, s):
        bet = lambda name, within, want=1.0, **e: {name: {'act': name, 'expect': e, 'within': within, 'want': want}}
        if not s['settled']:
            return bet('wait', 15, settled=True)
        if not s['onpad'] or (s['down'] and not s['arrived']):
            if s['down']:
                return bet('sweep', 120, arrived=True) | bet('sweep-low', 120, .9, arrived=True)
            if s['beside']:
                return bet('lower', 60, down=True)
            return bet('beside', 150, beside=True)
        if s['over']:
            return bet('press', 60, clicked=True) | bet('press-far', 60, .9, clicked=True) | bet('press-near', 60, .8, clicked=True)
        if s['down'] and not s['back']:
            return bet('back', 40, back=True)
        return bet('over', 150, over=True)

    def move(self, obs, bet):
        h, f = self.h, self.flags
        name = bet['act'] if bet else None
        if bet and (name != self.bet or self.t - self.seen > 1):
            self.p0, self.R0 = h.p.copy(), h.R.copy()
        self.bet, self.seen = name, self.t
        for k, by in (('beside', ('beside', 'lower')), ('down', ('lower', 'sweep', 'sweep-low', 'back')), ('back', ('back', 'over')),
                      ('over', ('over', 'press', 'press-far', 'press-near'))):
            f[k] &= name in by or name is None
        if name in ('beside', 'lower'):
            h.shape(FLAT)
            R = frame(y=self.left, x=self.ahead)
            c = self.p + self.left * (SIDE + BACK + .03) - self.ahead * .125
            c[2] = self.table + (.052 if name == 'lower' else .17)
            d, a = h.to(c, R, v=.7, w=4)
            if name == 'beside':
                f['beside'] |= d < .015 and a < .1 and h.lag < .02
            else:
                f['down'] |= d < .006 and h.lag < .015
        elif name in ('sweep', 'sweep-low'):
            h.shape(FLAT)
            R = frame(y=self.left, x=self.ahead)
            c = self.p + self.left * (SIDE + BACK - .02) - self.ahead * .125 - [0, min(max(self.togo, 0), .05), 0]
            c[2] = self.table + (.052 if name == 'sweep' else .046)
            h.to(c, R, v=.25)
        elif name == 'back':
            d, _ = h.to(self.p0 + self.left * .04, self.R0, v=.3)
            f['back'] |= d < .006
        elif name in ('over', 'press', 'press-far', 'press-near'):
            h.shape(POINT)
            x = self.ahead - [0, 0, .8]
            R = frame(x=x, z=self.left)
            aim = {'press-far': .02, 'press-near': -.03}.get(name, 0)
            spot = self.p + self.ahead * (BUTTON[0] + aim) + self.left * BUTTON[1]
            spot[2] = self.p[2] + BUTTON[2] + (.05 if name == 'over' else -.03)
            tip = R @ (h.rot.T @ (self.tip - h.pos))
            c = spot - tip
            if name == 'over':
                away = np.linalg.norm((c - h.p)[:2])
                if h.p[2] < self.table + .16 and away > .06:
                    h.to([h.p[0], h.p[1], self.table + .22], h.R, v=.6)
                else:
                    d, a = h.to(c, R, v=.6, w=4)
                    f['over'] |= d < .012 and a < .1 and h.lag < .02
            else:
                h.to(c, R, v=.12)
        return h.action()
