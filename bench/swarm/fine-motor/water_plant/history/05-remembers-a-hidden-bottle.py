"""Water the plant: pinch the bottle's body between two fingers and the thumb, keep the index finger off the trigger
until the nozzle is over the pot, then pull. Pulling early ends the episode, so that order is the whole task."""
import numpy as np
from scipy.spatial.transform import Rotation as Rot

# Bottle frame while it lies on its side: u = nozzle direction, v = towards the neck, up. Metres from the bottle's origin.
FLANGE = np.array([-0.069, -0.033,  0.09 ])                    # where the wrist sits, in (u, v, up)
TILT = Rot.from_rotvec([-0.03 , -0.029, -0.012])                # small wrist tilt that lets the thumb reach
PALM_DOWN = Rot.from_matrix([[1, 0, 0], [0, -1, 0], [0, 0, -1]])
FF_OFF = np.array([.061, .483, .001, .002])                   # index finger clear of the trigger
FF_AIM = np.array([.057, .667, 0, .001])                      # below its edge
FF_PULL = np.array([.194, 1.058, 1.256, .807])                # through it
SQUEEZE = np.array([0, .2, .25, .15])                         # when the trigger is held but not far enough
OPEN = np.r_[FF_OFF, [0.045, 0.095, 0.842, 0.893], [-0.088,  0.137,  0.764,  0.825], [1.396, 1.163, 0.626, 1.719]]
HOLD = np.r_[FF_OFF, [0.028, 0.894, 1.451, 1.08 ], [-0.23 ,  0.842,  1.406,  1.076], [1.396, 0.781, 1.234, 0.45 ]]
PULL_SPEED = .6                                                # rad/s: the trigger is damped, a fast finger skids off it
NOZZLE = np.array([0, .095, .09])                             # the point the task scores, in the bottle's own frame


def rot(q):
    return Rot.from_quat(q, scalar_first=True)


class Body:
    def reset(self, obs, world):
        self.dt = world.dt
        self.pos, self.rot = obs['R']['pos'].copy(), rot(obs['R']['quat'])   # commanded pose, slewed towards goals
        self.fing = np.clip(obs['R']['fingers'], 0, .263)
        self.rest = None
        self.grasped, self.carried = False, None
        self.last = None
        self.still = self.shut = 0

    # ---- what is where
    def see(self, obs):
        p, q = obs['things']['link_2']
        self.bottle, self.brot = p, rot(q)
        seen = obs.get('seen', {}).get('link_2', True) and obs.get('seen', {}).get('link_0', True)
        self.trigger = (self.brot.inv() * rot(obs['things']['link_0'][1])).as_rotvec()[0]
        self.plant = obs['things']['plant'][0]
        if self.rest is None:
            self.rest = p.copy()
        hand = rot(obs['R']['quat'])
        self.hpos, self.hrot = obs['R']['pos'], hand
        if self.carried and not seen:                         # the hand hides the bottle: it is where the grip holds it
            self.bottle, self.brot = self.hpos + hand.apply(self.carried[0]), hand * self.carried[1]
            p = self.bottle
        self.nozzle = p + self.brot.apply(NOZZLE)
        self.touch = obs['touch']
        f = obs['R']['fingers']
        moving = 9 if self.last is None else np.abs(f - self.last).max()
        self.last = f.copy()
        self.still = self.still + 1 if moving < .004 else 0
        self.lag = self.fing - f
        self.shut = self.shut + 1 if (self.fing[1:4] > FF_PULL[1:4] - .02).all() else 0
        if not seen:                                          # cannot see the trigger move: does it push back?
            back = self.touch.get('Rff', 0) > 2.5 if self.touch else self.lag[1:4].max() > .12
            self.trigger = .35 if self.shut > 15 and back else 0.

    def frame(self):
        u = self.brot.as_matrix()[:, 2].copy()
        u[2] = 0
        u /= np.linalg.norm(u)
        up = np.array([0, 0, 1.])
        return np.column_stack([u, np.cross(up, u), up])

    def grasp(self, rise=0., back=0.):
        F = self.frame()
        pos = self.bottle + F @ (FLANGE + [-back, 0, rise])
        return pos, Rot.from_matrix(F) * TILT * PALM_DOWN

    def holding(self):
        if self.touch:                                        # all three pads press on something
            return min(self.touch.get('R' + f, 0) for f in ('mf', 'rf', 'th')) > 2
        return min(self.lag[5], self.lag[9]) > .1             # no skin: the fingers stopped short of where they were sent

    def sense(self, obs):
        self.see(obs)
        goal, turn = self.grasp(0, .02)
        d = self.frame().T @ (self.hpos - goal)
        ang = (self.hrot * turn.inv()).magnitude()
        side = np.linalg.norm(d[:2])
        off = self.nozzle - self.plant
        firm = self.grasped and self.still >= 5 and self.holding()
        if firm and not self.carried:
            self.carried = self.hrot.inv().apply(self.bottle - self.hpos), self.hrot.inv() * self.brot
        return {'subject': 'hand',
                'over': bool(side < .03 and ang < .12),
                'down': bool(side < .025 and abs(d[2]) < .012 and ang < .12),
                'open': bool(np.abs(self.lag).max() < .15 and np.abs(self.fing[4:] - OPEN[4:]).max() < .05),
                'gripped': bool(firm),
                'lifted': bool(self.grasped and self.holding() and self.bottle[2] - self.rest[2] > .06),
                'inside': bool(np.hypot(*off[:2]) < .175 and abs(off[2]) < .17),
                'aimed': bool(np.abs(self.fing[:4] - FF_AIM).max() < .02),
                'finger_in': bool(self.shut > (15 if self.touch else 40) and self.trigger < .2),
                'pulled': bool(self.trigger > .3),
                'watered': False}

    def propose(self, s):
        if s['lifted'] and s['inside']:
            if s['pulled']:
                return {'keep_spraying': {'act': 'pull', 'expect': {'watered': True}, 'within': 100},
                        'squeeze': {'act': 'squeeze', 'expect': {'watered': True}, 'within': 100, 'want': .9}}
            if s['finger_in']:                                # the finger skidded past the trigger: take it out and try again
                return {'reaim': {'act': 'aim', 'expect': {'aimed': True, 'finger_in': False}, 'within': 150}}
            return {'pull': {'act': 'pull', 'expect': {'pulled': True}, 'within': 150, 'until': {'finger_in': True}},
                    'pull_gently': {'act': 'gently', 'expect': {'pulled': True}, 'within': 300, 'want': .8,
                                    'until': {'finger_in': True}}}
        if s['lifted']:
            return {'carry': {'act': 'carry', 'expect': {'inside': True}, 'within': 350, 'until': {'lifted': False}}}
        if s['gripped']:
            return {'lift': {'act': 'lift', 'expect': {'lifted': True}, 'within': 120}}
        if s['down'] and s['open']:
            return {'close': {'act': 'close', 'expect': {'gripped': True}, 'within': 120}}
        if s['over'] and s['open']:
            return {'lower': {'act': 'lower', 'expect': {'down': True}, 'within': 120}}
        return {'reach': {'act': 'reach', 'expect': {'over': True, 'open': True}, 'within': 200}}

    # ---- moving
    def slew(self, pos, turn, fing, v=.35, w=1.5, f=2.0):
        d = pos - self.pos
        n = np.linalg.norm(d)
        self.pos = self.pos + d * min(1, v * self.dt / max(n, 1e-9))
        r = (turn * self.rot.inv()).as_rotvec()
        n = np.linalg.norm(r)
        self.rot = Rot.from_rotvec(r * min(1, w * self.dt / max(n, 1e-9))) * self.rot
        self.fing = self.fing + np.clip(fing - self.fing, -f * self.dt, f * self.dt)
        return np.concatenate([self.pos, self.rot.as_quat(scalar_first=True), self.fing])

    def move(self, obs, bet):
        act = bet['act'] if bet else None
        if act == 'reach':
            self.grasped, self.carried = False, None
            return self.slew(*self.grasp(.10, .02), OPEN)
        if act == 'lower':
            return self.slew(*self.grasp(0, .02), OPEN, v=.15)
        if act == 'close':
            if not self.grasped:
                self.grasped, self.spot = True, self.grasp()
            return self.slew(*self.spot, HOLD)
        if act == 'lift':
            return self.slew(self.spot[0] + [0, 0, .15], self.spot[1], HOLD, v=.15)
        if act in ('carry', 'aim', 'pull', 'gently', 'squeeze'):
            fing = HOLD.copy()
            fing[:4] = FF_AIM if act in ('carry', 'aim') else FF_PULL + SQUEEZE * (act == 'squeeze')
            if act != 'carry':
                return self.slew(self.pos, self.rot, fing, f=PULL_SPEED * (.5 if act == 'gently' else 1))
            away = self.nozzle[:2] - self.plant[:2]
            away /= np.linalg.norm(away)
            want = np.r_[self.plant[:2] + .15 * away, self.plant[2] + .08]
            return self.slew(self.hpos + (want - self.nozzle), self.spot[1], fing, v=.2)
        return self.slew(self.pos, self.rot, self.fing)

