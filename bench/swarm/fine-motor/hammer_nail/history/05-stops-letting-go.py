"""Hammer a nail with a Panda arm and an Allegro hand. Every stage is a bet that can fail; a miss sends the hand back a stage."""
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

FACE = np.array([0.097, 0, 0.158])   # centre of the striking face, in the hammer's frame; it looks along +x
OPEN = np.array([0, 0, 0, 0] * 3 + [1.35, 0, 0, 0], float)
WRAP = np.array([0, .55, 1.45, 1.0] * 3 + [1.35, .45, 1.0, 1.0], float)   # round the handle, hardly pressing
FIST = np.array([0, .8, 1.7, 1.4] * 3 + [1.39, .9, 1.6, 1.7], float)
NAIL_TOP = 0.009


def quat(q):
    return R.from_quat(q, scalar_first=True)


def feel(fingers, touch):
    """Hammer pose in the flange frame (position, rotation vector), fitted on development seeds by fit_feel.py."""
    fit = json.loads((Path(__file__).parent / 'feel.json').read_text())['touch' if touch else 'fingers']
    x = np.r_[1, fingers, [np.log1p(touch['R' + f]) for f in ('ff', 'mf', 'rf', 'th', 'palm')] if touch else []]
    return (x - np.r_[0, fit['mean']]) / np.r_[1, fit['std']] @ np.array(fit['weights'])


class Body:
    # where the handle's centre line sits in the flange frame, and how far along the handle (from its middle, to the head) the palm goes
    GRIPS = {'near_head': (0.085, 0.080, 0.045), 'middle': (0.085, 0.080, 0.0), 'far': (0.085, 0.080, -0.035),
             'turned': (0.085, 0.080, 0.0)}

    def reset(self, obs, world):
        self.grip, self.closed, self.inhand, self.since = 'near_head', 0, None, 0
        self.ready = None
        self.nail0 = obs['things']['nail'][0][2]
        self.fingers = OPEN.copy()
        self.rest = None

    # ---- senses -> facts -------------------------------------------------
    def sense(self, obs):
        self.obs = obs
        arm, (hp, hq), (nail, _) = obs['R'], obs['things']['hammer_body'], obs['things']['nail']
        self.p, self.r = arm['pos'], quat(arm['quat'])
        blind = not obs.get('seen', {}).get('hammer_body', True)
        if blind and self.closed > 48:      # the hand hides the hammer: say where it must be from how it feels
            guess = feel(arm['fingers'], obs['touch'])
            hp, hq = self.p + self.r.apply(guess[:3]), (self.r * R.from_rotvec(guess[3:])).as_quat(scalar_first=True)
        self.hp, self.hr, self.nail = hp, quat(hq), nail
        lag = self.fingers - arm['fingers']
        self.stall = np.array([lag[4 * i + 1:4 * i + 4].sum() for i in range(4)])
        # the handle's line, where it crosses the middle of the hand
        a, h = self.r.inv().apply(hp - self.p), self.r.inv().apply(self.hr.apply([0, 0, 1]))
        cross = a - h * a[1] / (h[1] if abs(h[1]) > .3 else .3)
        inside = abs(h[1]) > .7 and .0 < cross[0] < .125 and .05 < cross[2] < .125
        # An empty fist reaches its target, so any lag left over is something in the hand. With skin, ask the skin instead.
        if obs['touch']:
            grips = sum(obs['touch']['R' + f] > .3 for f in ('ff', 'mf', 'rf', 'th', 'palm')) >= 2
        else:
            grips = np.maximum(self.stall, 0).sum() > .45
        held = self.closed > 48 and inside and grips
        if held:
            rel = self.r.inv().apply(hp - self.p), self.r.inv() * self.hr
            if self.inhand is None:
                self.inhand = rel
            slip = np.linalg.norm(rel[0] - self.inhand[0])
            self.inhand = .9 * self.inhand[0] + .1 * rel[0], self.inhand[1] * R.from_rotvec(.1 * (self.inhand[1].inv() * rel[1]).as_rotvec())
        else:
            slip = 0
        gp, gr = self.grasp()
        near = np.linalg.norm((self.p - gp)[:2]) < .012 and (self.r.inv() * gr).magnitude() < .08
        face = self.hp + self.hr.apply(FACE)
        top = nail + [0, 0, NAIL_TOP]
        lean = np.degrees(np.arccos(np.clip(-self.hr.apply([1, 0, 0])[2], -1, 1)))
        self.face, self.top = face, top
        self.depth = self.nail0 - nail[2]
        off = np.linalg.norm((face - top)[:2])
        return {'subject': 'hand', 'over': bool(near and self.p[2] - gp[2] < .13), 'down': bool(near and self.p[2] - gp[2] < .012 and abs(self.stall[3]) < .15),
                'held': bool(held), 'open': self.closed == 0, 'up': bool(held and hp[2] - obs['table_z'] > .16),
                'aimed': bool(held and off < .012 and lean < 12 and .02 < face[2] - top[2] < .09),
                'hits': int(self.depth / .0079), 'slipped': bool(slip > .02),
                'dbg': [round(float(x), 3) for x in (off, lean, face[2] - top[2], *self.stall, *cross, self.depth)]}

    def grasp(self):
        x, z, along = self.GRIPS[self.grip]
        hz = self.hr.apply([0, 0, 1])
        hz[2] = np.clip(hz[2], -.5, .5)
        y = (hz if self.grip == 'turned' else -hz) / np.linalg.norm(hz)
        down = np.array([0, 0, -1.]) + y[2] * y
        down /= np.linalg.norm(down)
        rot = R.from_matrix(np.column_stack([np.cross(y, down), y, down]))
        at = self.hp + self.hr.apply([0, 0, along]) - rot.apply([x, 0, z])
        at[2] = max(at[2], self.obs['table_z'] + .118)   # a hammer on its side: the thumb must clear the table
        return at, rot

    # ---- facts -> bets ---------------------------------------------------
    def propose(self, s):
        if not s['held']:
            if not s['open'] and self.closed > 60:
                return {'let_go': dict(act=['release'], expect={'open': True, 'over': True}, within=80)}
            if s['down']:
                return {f'close:{self.grip}': dict(act=['close'], expect={'held': True}, within=70)}
            if s['over']:
                return {f'lower:{g}': dict(act=['lower', g], expect={'down': True}, within=70) for g in self.GRIPS if (g == 'turned') == (self.grip == 'turned')}
            return {f'reach:{w}': dict(act=['reach', w], expect={'over': True}, within=130, want=q)
                    for w, q in (('straight', 1), ('turned', .8))}
        if s['aimed']:
            return {'strike': dict(act=['strike'], expect={'hits': s['hits'] + 1}, until={'hits': s['hits'] + 1}, within=40)}
        if not s['up'] and s['hits'] == 0 and self.p[0] < 9 and not self.lifted():
            return {'lift': dict(act=['lift'], expect={'up': True}, within=100)}
        return {'aim': dict(act=['aim'], expect={'aimed': True}, within=200)}

    def lifted(self):
        return self.hp[2] - self.obs['table_z'] > .14

    # ---- bet -> motion ---------------------------------------------------
    def move(self, obs, bet):
        act = bet['act'] if bet else ['stay']
        kind = act[0]
        pos, rot = self.p, self.r
        if kind == 'lower':
            self.grip = act[1]
        if kind == 'reach' and (act[1] == 'turned') != (self.grip == 'turned'):
            self.grip = 'turned' if act[1] == 'turned' else 'near_head'
        gp, gr = self.grasp()
        if kind == 'reach':
            self.closed, self.fingers, pos, rot = 0, OPEN.copy(), gp + [0, 0, .10], gr
        elif kind == 'lower':
            pos, rot = gp, gr
        elif kind == 'close':
            self.closed += 1
            if self.closed == 1:
                self.rest = gp, gr
            pos, rot = self.rest
            self.fingers = OPEN + (WRAP - OPEN) * min(1, self.closed / 25)
            if self.closed > 25:
                self.fingers = WRAP + (FIST - WRAP) * min(1, (self.closed - 25) / 25)
        elif kind == 'release':
            self.closed, self.inhand, self.fingers, pos, rot = 0, None, OPEN.copy(), gp + [0, 0, .10], gr
        elif kind == 'lift':
            pos, rot = self.rest[0] + [0, 0, .25], self.rest[1]
        elif kind in ('aim', 'strike'):
            back, turn = self.inhand
            hz = self.hr.apply([0, 0, 1])
            yaw = np.arctan2(hz[1], hz[0])
            want = R.from_matrix(np.column_stack([[0, 0, -1], [-np.sin(yaw), np.cos(yaw), 0], [np.cos(yaw), np.sin(yaw), 0]]))
            rot = want * turn.inv()
            face = self.top + [0, 0, .055 if kind == 'aim' else -.25]
            pos = face - want.apply(FACE) - rot.apply(back)
        if kind not in ('close', 'reach', 'release', 'lower'):
            self.closed += self.closed > 0
        step = pos - self.p
        n = np.linalg.norm(step)
        pos = self.p + step * min(1, .28 / max(n, 1e-9))
        return np.r_[pos, rot.as_quat(scalar_first=True), self.fingers]
