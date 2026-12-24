"""Franka Panda kinematics (public link lengths) + damped least-squares IK + joint servo. numpy only."""
import numpy as np

def _q(w, x, y, z):
    return np.array([[1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)], [2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)], [2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)]])
def _e(x, y, z):
    cx, sx, cy, sy, cz, sz = np.cos(x), np.sin(x), np.cos(y), np.sin(y), np.cos(z), np.sin(z)
    return np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]]) @ np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]]) @ np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]])
H = np.sqrt(.5)
BASE = (np.array([0, 0, 1.8]), _e(0, 0, 1.57))
LINKS = [((0, 0, .333), np.eye(3)), ((0, 0, 0), _q(H, -H, 0, 0)), ((0, -.316, 0), _q(H, H, 0, 0)), ((.0825, 0, 0), _q(H, H, 0, 0)),
         ((-.0825, .384, 0), _q(H, -H, 0, 0)), ((0, 0, 0), _e(1.57, 0, 1.57)), ((.088, 0, 0), _e(1.57, 0, .7854))]
LINKS = [(np.array(p, float), R) for p, R in LINKS]
HAND = _q(.92388, 0, 0, -.382683)          # finger slide axis = hand y
TIP = 0.245                                # between the finger pads (ee site is at 0.210)
LO = np.array([-2.85, -1.75, -2.85, -3.0, -2.85, 0.02, -2.85]); HI = np.array([2.85, 1.75, 2.85, -.42, 2.85, 2.1, 2.85])

def fk(q, tip=TIP):
    p, R = BASE; ax, og = [], []
    for (lp, lR), a in zip(LINKS, q):
        p = p + R @ lp; R = R @ lR; ax.append(R[:, 2]); og.append(p)
        c, s = np.cos(a), np.sin(a); R = R @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    return p + R[:, 2] * tip, R @ HAND, np.array(ax), np.array(og)

def rot(z, y):
    """Hand orientation with approach direction z and finger axis y."""
    z = np.array(z, float); z /= np.linalg.norm(z); y = np.array(y, float); y -= z * (y @ z); y /= np.linalg.norm(y)
    return np.stack([np.cross(y, z), y, z], 1)

def ik_step(q, p, R, vmax=.05, wmax=.25, wr=.3, lam=.03, qn=None, kn=.1, free=None):
    """One resolved-rate step toward pose (p, R). `free` = world axis about which rotation error is ignored."""
    x, X, ax, og = fk(q)
    e = p - x; n = np.linalg.norm(e); e = e * min(1, vmax / (n + 1e-9))
    w = .5 * sum(np.cross(X[:, i], R[:, i]) for i in range(3))
    if (X * R).sum() < -.5: w = w + .3 * X[:, 0]
    if free is not None: w = w - free * (w @ free)
    w = w * min(1, wmax / (np.linalg.norm(w) + 1e-9))
    J = np.concatenate([np.cross(ax, x - og).T, wr * ax.T])
    if free is not None: J[3:] -= np.outer(free, free @ J[3:])
    t = np.concatenate([e, wr * w]); on = np.ones(7, bool)
    for _ in range(4):                          # joints that would leave their range are locked and the rest re-solved
        K = J * on; A = K.T @ K + lam**2 * np.eye(7)
        dq = np.linalg.solve(A, K.T @ t)
        if qn is not None: dq += (np.eye(7) - np.linalg.solve(A, K.T @ K)) @ (kn * (qn - q) * on)
        dq *= on; dq *= min(1, .085 / (np.abs(dq).max() + 1e-9))
        bad = on & ((q + dq > HI) | (q + dq < LO))
        if not bad.any(): break
        on &= ~bad
    return np.clip(q + dq, LO, HI)

class Servo:
    """Track q_des through the 'ctrl = q + 0.16 u' plant; the integral term carries gravity and motor bias."""
    def __init__(self): self.I = np.zeros(7); self.last = None
    def __call__(self, q, qd, grip):
        ff = np.zeros(7) if self.last is None else qd - self.last
        self.last = qd.copy(); e = qd - q
        self.I = np.clip(self.I + .3 * np.clip(e - ff, -.04, .04), -.12, .12)
        u = (1.2 * e + .8 * ff + self.I) / .16
        return [round(float(v), 4) for v in np.clip(u, -1, 1)] + [grip, grip]
