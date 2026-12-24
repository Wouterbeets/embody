"""What every Dex3-1 body here shares: smooth wrist motion, finger shapes, what the hand feels, and what it holds.

Wrist frame: x to the fingers, y out of the palm, z to the index side. The thumb closes towards +x, the fingers towards -x,
so the hand is a clamp along x with the palm as its third wall. A 5 cm bar fits between them with the fingers at 1.6 rad.
"""
import numpy as np
from scipy.spatial.transform import Rotation as Ro

THUMB, MIDDLE, INDEX, PALM = slice(0, 7), slice(7, 14), slice(14, 21), slice(21, 33)
KP = 500.0                                       # Nm/rad of the finger motors: a target this far past contact is a torque


def mat(quat):
    return Ro.from_quat(quat, scalar_first=True).as_matrix()


def frame(x=None, y=None, z=None):
    """Rotation from two of the three hand axes given in the world; the first given is kept exact, order y, x, z."""
    unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)
    if y is not None:
        y = unit(y)
        if x is not None:
            x = unit(np.asarray(x, float) - np.dot(x, y) * y)
        else:
            x = unit(np.cross(y, z))
    else:
        x = unit(x)
        z = unit(np.asarray(z, float) - np.dot(z, x) * x)
        y = np.cross(z, x)
    return np.stack([x, y, np.cross(x, y)], 1)


class Hand:
    dt = 0.02

    def __init__(self, obs):
        self.p, self.R = np.array(obs['R']['pos']), mat(obs['R']['quat'])
        self.f, self.stuck, self.closing = np.array(obs['R']['fingers']), np.zeros(7, int), np.zeros(7, bool)
        self.slow = 0                            # ticks since the wrist last went faster than 7 cm/s
        self.update(obs)

    def update(self, obs):
        r = obs['R']
        ang = np.array(r['fingers'])
        self.moved, self.ang = ang - getattr(self, 'ang', ang), ang
        self.stuck = np.where(self.closing & (np.abs(self.moved) < 0.01), self.stuck + 1, 0)
        self.slow = self.slow + 1 if np.linalg.norm(r['pos'] - getattr(self, 'pos', r['pos'])) < 0.0015 else 0
        self.pos, self.rot = r['pos'], mat(r['quat'])
        self.torque = np.array(r['finger_torque'])
        self.lag = float(np.linalg.norm(self.p - self.pos))
        cells = None if obs['touch'] is None else obs['touch']['cells']
        self.cells = cells
        if cells is not None:
            self.force = {'thumb': cells[THUMB].sum(), 'index': cells[INDEX].sum(), 'middle': cells[MIDDLE].sum(), 'palm': cells[PALM].sum()}
        else:                                    # motors only: torque beyond the joint's own 0.3 Nm of friction, over a 7 cm
            t = np.maximum(0, np.abs(self.torque) - .35) / .07        # lever, once the finger has stopped. Blind to the palm.
            t = np.where(np.abs(self.moved) < .01, t, 0)
            self.force = {'thumb': t[1], 'index': t[3], 'middle': t[5], 'palm': 0.0}

    def to(self, p, R, v=0.4, w=2.5, soft=8.0):
        """Move the commanded wrist pose towards (p, R): speed limits, and an exponential landing at rate `soft`."""
        e = np.asarray(p) - self.p
        d = np.linalg.norm(e)
        self.p = self.p + e * min(1.0, soft * self.dt, v * self.dt / max(d, 1e-9))
        r = Ro.from_matrix(np.asarray(R) @ self.R.T).as_rotvec()
        a = np.linalg.norm(r)
        self.R = Ro.from_rotvec(r * min(1.0, soft * self.dt, w * self.dt / max(a, 1e-9))).as_matrix() @ self.R
        return d, a

    def shape(self, target, rate=6.0):
        step, self.closing = rate * self.dt, np.zeros(7, bool)
        self.f = self.f + np.clip(np.asarray(target, float) - self.f, -step, step)

    def squeeze(self, torque, toward, rate=4.0):
        """Close towards `toward`; a joint that feels resistance holds `torque` (Nm, one per joint) and goes no further."""
        torque, toward = np.asarray(torque, float), np.asarray(toward, float)
        way = np.sign(toward - self.ang)
        met = self.stuck >= 3                    # it was told to move and did not
        self.closing = np.abs(toward - self.ang) > 0.02
        lead = np.where(met, torque / KP, rate * self.dt)
        self.f = np.where(np.abs(toward - self.ang) < lead, toward, self.ang + way * lead)

    def action(self):
        q = Ro.from_matrix(self.R).as_quat(scalar_first=True)
        return np.r_[self.p, q, self.f]


class Held:
    """Where the held thing sits in the hand, learned while the hand is slow so that a late camera does no harm."""

    def __init__(self):
        self.p = self.r = None
        self.n = 0                               # looks taken with the hand slow

    def learn(self, hand, thing, rate=0.15):
        if self.p is not None and hand.slow < 6:
            return
        self.n += hand.slow >= 6
        p, R = hand.rot.T @ (thing[0] - hand.pos), hand.rot.T @ mat(thing[1])
        if self.p is None:
            self.p, self.r = p, R
        else:
            self.p = self.p + rate * (p - self.p)
            self.r = Ro.from_rotvec(rate * Ro.from_matrix(R @ self.r.T).as_rotvec()).as_matrix() @ self.r

    def wrist_for(self, p, R):
        """The wrist pose that puts the held thing at (p, R)."""
        W = R @ self.r.T
        return p - W @ self.p, W

    def now(self, hand):
        return hand.pos + hand.rot @ self.p, hand.rot @ self.r
