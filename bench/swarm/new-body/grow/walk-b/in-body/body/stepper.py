"""Model-based stepping core of the walk, numpy only, vectorised over n robots (n = 1 on the robot).

Everything is computed in a mirrored world in which the stance leg is always the LEFT one, so whatever is
learned on top is exactly left-right symmetric. Each 50 Hz decision is two calls:

    obs = s.pre(pos, quat, vel, angvel_body, q29, dq29, contact2, cmd3)   # plan, features for the network
    target29 = s.post(action)                                             # network's corrections -> joint targets

Plan: linear inverted pendulum. The swing foot goes to where the divergent component of motion (DCM, pelvis + v/omega)
will be at touchdown, minus the offset that gives the commanded velocity. Legs by numerical IK, gravity by a torque
feed-forward expressed as a joint offset (tau/kp), torso upright through the stance hip.
"""
import numpy as np

KP = np.array([99.098, 99.098, 40.179, 99.098, 28.501, 28.501] * 2 + [40.179, 28.501, 28.501] + [14.251] * 5 + [16.778] * 2 + [14.251] * 5 + [16.778] * 2)
KD = np.array([6.309, 6.309, 2.558, 6.309, 1.814, 1.814] * 2 + [2.558, 1.814, 1.814] + [.907] * 5 + [1.068] * 2 + [.907] * 5 + [1.068] * 2)
TAU = np.array([88, 88, 88, 139, 50, 50] * 2 + [88, 50, 50] + [25] * 5 + [5] * 2 + [25] * 5 + [5] * 2, float)
QMIN = np.array([-2.5307, -.5236, -2.7576, -.0873, -.8727, -.2618, -2.5307, -2.9671, -2.7576, -.0873, -.8727, -.2618, -2.618, -.52, -.52,
                 -3.0892, -1.5882, -2.618, -1.0472, -1.9722, -1.6144, -1.6144, -3.0892, -2.2515, -2.618, -1.0472, -1.9722, -1.6144, -1.6144])
QMAX = np.array([2.8798, 2.9671, 2.7576, 2.8798, .5236, .2618, 2.8798, .5236, 2.7576, 2.8798, .5236, .2618, 2.618, .52, .52,
                 2.6704, 2.2515, 2.618, 2.0944, 1.9722, 1.6144, 1.6144, 2.6704, 1.5882, 2.618, 2.0944, 1.9722, 1.6144, 1.6144])
PERM = np.r_[6:12, 0:6, 12, 13, 14, 22:29, 15:22]
_leg, _arm = [1, -1, -1, 1, 1, -1], [1, -1, -1, 1, -1, 1, -1]
SIGN = np.array(_leg + _leg + [-1, -1, 1] + _arm + _arm, float)
LEGSIGN = np.array(_leg, float)
ARMS = np.array([.2, .3, 0, .1, 0, 0, 0, .2, -.3, 0, .1, 0, 0, 0])      # forearms level, hands above the swinging thighs
SCALE = np.r_[.25 * TAU / KP]
DT, G = 0.02, 9.81
MG = 34.0 * G
NJ = 29
NA = NJ + 4          # joints, foot placement x y, step rate, leg choice when a step starts from standing
YM = np.array([1., -1., 1.])

# left leg chain: origin, pitch of the fixed rotation, axis
ORG = np.array([[0, .064452, -.1027], [0, .052, -.030465], [.025001, 0, -.12412], [-.078273, .0021489, -.17734], [0, -9.4445e-5, -.30001], [0, 0, -.017558]])
FIX = np.array([0, -.1749, 0, .1749, 0, 0])
AX = np.array([1, 0, 2, 1, 1, 0])
SOLE = np.array([.035, 0, -.035])

P = dict(T=.36, height=.745, clear=.07, width=.20, look=.06, ff=.9, com_x=.033, com_y=0., kx=1.0, ky=1.0, lean=.03, swing_look=.05,
         cop_stand=1.6, cop_step=1.0, ank_d=.7, lag=.8, k_pitch=.6, d_pitch=.06, shift=.085, trig=.0, reach_x=.55, reach_y=.6, minsep=.13,
         stance_w=.25, learn=.35, ki=.6, k_anchor=3.0, settle=.4, quiet=.8, pin_far=.22)


def rot(ax, a):
    """Rotation matrices about coordinate axis ax for angles a (any shape)."""
    c, s = np.cos(a), np.sin(a)
    R = np.zeros(a.shape + (3, 3)); i, j = (ax + 1) % 3, (ax + 2) % 3
    R[..., ax, ax] = 1; R[..., i, i] = c; R[..., j, j] = c; R[..., i, j] = -s; R[..., j, i] = s
    return R


def quat_mat(q):
    w, x, y, z = q[..., 0], q[..., 1], q[..., 2], q[..., 3]
    R = np.empty(q.shape[:-1] + (3, 3))
    R[..., 0, 0] = 1 - 2 * (y * y + z * z); R[..., 0, 1] = 2 * (x * y - w * z); R[..., 0, 2] = 2 * (x * z + w * y)
    R[..., 1, 0] = 2 * (x * y + w * z); R[..., 1, 1] = 1 - 2 * (x * x + z * z); R[..., 1, 2] = 2 * (y * z - w * x)
    R[..., 2, 0] = 2 * (x * z - w * y); R[..., 2, 1] = 2 * (y * z + w * x); R[..., 2, 2] = 1 - 2 * (x * x + y * y)
    return R


def cross(a, b):
    r = np.empty(np.broadcast(a, b).shape)
    r[..., 0] = a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1]
    r[..., 1] = a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2]
    r[..., 2] = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    return r


_FIXR = [rot(1, np.array(f)) for f in FIX]


def fk(q):
    """Left leg. q (...,6) -> sole position, foot rotation, joint origins (...,6,3), joint axes (...,6,3), in the pelvis frame."""
    R = np.broadcast_to(np.eye(3), q.shape[:-1] + (3, 3)); p = np.zeros(q.shape[:-1] + (3,))
    O, A = np.empty(q.shape + (3,)), np.empty(q.shape + (3,))
    for k in range(6):
        p = p + R @ ORG[k]
        if FIX[k]: R = R @ _FIXR[k]
        O[..., k, :], A[..., k, :] = p, R[..., :, AX[k]]
        R = R @ rot(AX[k], q[..., k])
    return p + R @ SOLE, R, O, A


def ik(q, pt, Rt, iters=2):
    """Damped Gauss-Newton from q to a sole pose in the pelvis frame."""
    for _ in range(iters):
        p, R, O, A = fk(q)
        e = np.empty(q.shape)
        e[..., :3] = np.clip(pt - p, -.15, .15)
        E = Rt @ np.swapaxes(R, -1, -2)
        e[..., 3] = (E[..., 2, 1] - E[..., 1, 2]) / 2; e[..., 4] = (E[..., 0, 2] - E[..., 2, 0]) / 2; e[..., 5] = (E[..., 1, 0] - E[..., 0, 1]) / 2
        J = np.empty(q.shape + (6,))                       # (..., joint, 6)
        J[..., :3] = cross(A, p[..., None, :] - O); J[..., 3:] = .3 * A
        e[..., 3:] *= .3
        H = J @ np.swapaxes(J, -1, -2); H[..., range(6), range(6)] += 2e-4
        q = q + np.linalg.solve(H, J @ e[..., None])[..., 0]
        q[..., 3] = np.clip(q[..., 3], .08, 2.4)
        q[..., 0] = np.clip(q[..., 0], -2.2, 1.2); q[..., 1] = np.clip(q[..., 1], -.5, 1.2); q[..., 2] = np.clip(q[..., 2], -1.2, 1.2)
        q[..., 4] = np.clip(q[..., 4], -.86, .51); q[..., 5] = np.clip(q[..., 5], -.26, .26)
    return q


def yaw_of(R): return np.arctan2(R[..., 1, 0], R[..., 0, 0])
def wrap(a): return (a + np.pi) % (2 * np.pi) - np.pi


class Stepper:
    def __init__(self, n=1, **par):
        self.n, self.p = n, dict(P, **par)
        self.side = np.ones(n); self.phi = np.zeros(n); self.stand = np.ones(n, bool)
        self.p0 = np.zeros((n, 3)); self.y0 = np.zeros(n)
        self.qik = np.zeros((n, 2, 6)); self.cmd = np.zeros((n, 3)); self.last = np.zeros((n, NA)); self.fresh = np.ones(n, bool)
        # a wanted stance: midpoint between the soles and heading, in the raw world
        self.goal = np.zeros((n, 3)); self.has = np.zeros(n, bool); self.tries = np.zeros(n); self.placed = np.zeros(n, bool)
        self.pin = np.zeros(n); self.bias = np.zeros((n, 3)); self.I = np.zeros((n, 2)); self.slack = 1.0; self.anchor = np.zeros((n, 2, 4)); self.held = np.zeros(n, bool); self.halt = np.zeros(n, bool); self.rest = np.zeros(n); self.exact = np.zeros(n, bool); self.landed = np.zeros(n, bool); self.land = np.zeros((n, 3))

    def reset(self, i):
        self.fresh[i] = True; self.phi[i] = 0; self.stand[i] = True; self.cmd[i] = 0; self.last[i] = 0; self.side[i] = 1; self.held[i] = False; self.rest[i] = 0
        self.has[i] = False; self.tries[i] = 0; self.placed[i] = False; self.pin[i] = 0; self.bias[i] = 0; self.I[i] = 0

    def set_goal(self, i, goal):
        """goal (k, 3) for robots i, or None to go back to velocity commands."""
        self.has[i] = goal is not None; self.tries[i] = 0; self.placed[i] = False; self.pin[i] = 0
        if goal is not None: self.goal[i] = goal

    def _prints(self):
        """Where the feet are to stand, mirrored world: left (stance) and right (swing) sole, and the error of each in the heading frame."""
        g = self.goal * np.stack([np.ones(self.n), self.side, self.side], 1); w = self.p["stance_w"] / 2
        h = self.halt                          # told to stop: any square stance beside the foot that is down will do
        if h.any():
            y = self.yf[h, 0]; g[h, 0] = self.pf[h, 0, 0] + np.sin(y) * w; g[h, 1] = self.pf[h, 0, 1] - np.cos(y) * w; g[h, 2] = y
        self.g = g; c, s = np.cos(g[:, 2]), np.sin(g[:, 2])
        self.gp = np.stack([np.stack([g[:, 0] - s * w, g[:, 1] + c * w], 1), np.stack([g[:, 0] + s * w, g[:, 1] - c * w], 1)], 1)
        e = np.empty((self.n, 2, 3))
        for k in (0, 1):
            e[:, k, 0], e[:, k, 1] = self._h(self.gp[:, k] - self.pf[:, k, :2]); e[:, k, 2] = wrap(g[:, 2] - self.yf[:, k])
        self.fe = e

    def _approach(self):
        """Velocity command towards the wanted stance."""
        c, s = np.cos(self.yaw), np.sin(self.yaw); self.cs = c, s
        self._prints(); ex, ey = self._h(self.g[:, :2] - self.pf[:, :, :2].mean(1)); a = wrap(self.g[:, 2] - self.yaw)
        d = np.hypot(ex, ey) + 1e-6; v = np.minimum(1.6 * d, np.sqrt(1.0 * d)); vx, vy = ex / d * v, ey / d * v
        f = np.minimum(1, np.minimum(np.where(vx > 0, .9, .5) / np.maximum(np.abs(vx), 1e-6), .4 / np.maximum(np.abs(vy), 1e-6)))
        return np.stack([vx * f, vy * f * self.side, np.clip(1.6 * a, -1, 1) * self.side], 1) * ~self.placed[:, None]

    def _mirror_state(self, m):
        """Relabel robots m so that the other leg is 'left'; everything stored lives in the mirrored world."""
        self.side[m] *= -1
        self.pos[m] *= YM; self.vel[m] *= YM; self.quat[m] *= (1, -1, 1, -1); self.w[m] *= (-1, 1, -1)
        self.q[m] = self.q[m][:, PERM] * SIGN; self.dq[m] = self.dq[m][:, PERM] * SIGN
        self.con[m] = self.con[m][:, ::-1]; self.c[m] *= (1, -1, -1)
        self.p0[m] *= YM; self.y0[m] *= -1; self.qik[m] = self.qik[m][:, ::-1]
        self.last[m] = self.mirror_action(self.last[m]); self.I[m] *= (1, -1)
        self.anchor[m] = self.anchor[m][:, ::-1] * (1, -1, 1, -1)

    @staticmethod
    def mirror_action(a):
        b = a.copy(); b[:, :NJ] = a[:, PERM] * SIGN; b[:, NJ + 1] *= -1
        return b

    def _kin(self):
        self.R = quat_mat(self.quat); self.yaw = yaw_of(self.R)
        legs = self.q[:, :12].reshape(-1, 2, 6).copy(); legs[:, 1] *= LEGSIGN
        self.legs = legs
        p, R, O, A = fk(legs)
        p[:, 1] *= YM; R[:, 1] = R[:, 1] * YM[:, None] * YM
        self.pf = self.pos[:, None] + (self.R[:, None] @ p[..., None])[..., 0]      # soles in the world
        self.Rf = self.R[:, None] @ R; self.yf = yaw_of(self.Rf)

    def pre(self, pos, quat, vel, w, q, dq, con, cmd):
        P = self.p
        self.pos, self.quat, self.vel, self.w = pos.copy(), quat.copy(), vel.copy(), w.copy()
        self.q, self.dq, self.con, self.c = q.copy(), dq.copy(), con.astype(float), np.zeros((self.n, 3))
        side = self.side < 0
        if side.any():                         # raw -> mirrored world, without touching the stored part
            m = side
            self.pos[m] *= YM; self.vel[m] *= YM; self.quat[m] *= (1, -1, 1, -1); self.w[m] *= (-1, 1, -1)
            self.q[m] = self.q[m][:, PERM] * SIGN; self.dq[m] = self.dq[m][:, PERM] * SIGN
            self.con[m] = self.con[m][:, ::-1]
        self._kin()
        if self.has.any(): cmd = np.where(self.has[:, None], self._approach(), cmd)
        self.cmd += np.clip(cmd - self.cmd, [-.03, -.03, -.08], [.03, .03, .08])     # 1.5 m/s^2, 4 rad/s^2
        self.c = self.cmd * np.stack([np.ones(self.n), self.side, self.side], 1)
        self.halt = ~self.has & (np.abs(self.c[:, :2]).max(1) < .04) & (np.abs(self.c[:, 2]) < .08)
        f = self.fresh
        if f.any():
            self.qik[f] = self.legs[f]; self.qik[f, :, 3] = np.maximum(self.qik[f, :, 3], .3); self.p0[f] = self.pf[f, 1]; self.y0[f] = self.yf[f, 1]; self.fresh[f] = False
        # a step ends on the clock (waiting a little for contact) or on early contact
        moving = ~self.stand
        end = moving & ((self.phi >= 1.25) | ((self.phi >= 1) & (self.con[:, 1] > .5)) | ((self.phi > .7) & (self.con[:, 1] > .5)))
        self.landed = end & (self.pin > .9)
        if self.landed.any():                  # learn the swing's steady miss
            m = self.landed; self.land[m] = self.fe[m, 1]; self.tries[m] += 1
            self.bias[m] = np.clip(self.bias[m] + P["learn"] * self.fe[m, 1], [-.13, -.13, -.45], [.13, .13, .45])
        if end.any():
            self._mirror_state(end); self.phi[end] = 0
            self._kin()
            self.p0[end] = self.pf[end, 1]; self.y0[end] = self.yf[end, 1]
        c, s = np.cos(self.yaw), np.sin(self.yaw); self.cs = c, s
        om = np.sqrt(G / P["height"]); self.om = om
        lead = self.R[:, :, 0] * P["com_x"]
        com = self.pos + lead; self.com = com
        self.dcm = com[:, :2] + self.vel[:, :2] / om
        idle = (np.abs(self.c[:, :2]).max(1) < .04) & (np.abs(self.c[:, 2]) < .08)
        mid = self.pf[:, :, :2].mean(1); self.mid = mid
        self._prints()
        tol = np.minimum(.005 + .0005 * self.tries, .009) * self.slack                 # training starts lenient
        miss, turn = np.hypot(self.fe[..., 0], self.fe[..., 1]).max(1), np.abs(self.fe[..., 2]).max(1); on = self.stand | (self.phi == 0)
        self.exact = self.has & (miss < .01) & (turn < .0175) & on
        # once there, a foot that slips a little under load is left alone: stepping again would cost the hand its base
        self.placed = self.has & on & np.where(self.placed & self.stand, (miss < .03) & (turn < .12), (miss < tol) & (turn < 1.8 * tol))
        idle = np.where(self.has, self.placed, idle)
        ex, ey = self._h(self.dcm - mid)
        fx, fy = self._h(self.pf[:, 1, :2] - self.pf[:, 0, :2])
        inside = (np.abs(ex) < .075 + P["trig"]) & (np.abs(ey) < np.abs(fy) / 2 + .02 + P["trig"])
        square = (np.abs(fx) < .07) & (fy < -.13) & (fy > -.34) & (np.abs(wrap(self.yf[:, 1] - self.yf[:, 0])) < .25)
        calm = np.hypot(*self._h(self.vel[:, :2])) < .25
        was = self.stand.copy()
        at0 = self.phi == 0
        loaded = self._h(self.dcm - self.pf[:, 0, :2])[1] > -P["shift"]              # weight has moved onto the stance foot
        self.shift = was & inside & ~idle
        self.stand = np.where(was, inside & (idle | ~loaded), idle & inside & square & calm & at0 & (self.con.min(1) > .5))
        self.start = was & ~self.stand
        self.phi[self.stand] = 0
        hold = self.stand & ~self.shift
        new = hold & ~self.held                                        # planted: the legs hold the feet where they stood down
        if new.any(): self.anchor[new] = np.concatenate([self.pf[new], self.yf[new][:, :, None]], 2)
        slid = np.linalg.norm(self.anchor[:, :, :2] - self.pf[:, :, :2], axis=2).max(1) > .03
        self.held = hold & ~slid
        self.rest = np.where(self.held, np.minimum(self.rest + DT / P["settle"], 1), 0)
        self.I = np.where(hold[:, None], np.clip(self.I + P["ki"] * DT * np.stack([ex, ey], 1), -.04, .04), 0)
        self.p0[self.start] = self.pf[self.start, 1]; self.y0[self.start] = self.yf[self.start, 1]
        self._plan()
        return self._obs()

    def _h(self, d):
        c, s = self.cs
        return c * d[:, 0] + s * d[:, 1], c * d[:, 1] - s * d[:, 0]

    def _cop(self):
        """Centre of pressure wanted now, heading frame, relative to the left sole; and the left foot's share of the load."""
        P, st = self.p, self.stand
        rx, ry = self._h(self.pf[:, 1, :2] - self.pf[:, 0, :2]); ry = np.minimum(ry, -.05)
        E, T, W = np.exp(self.om * P["T"]), P["T"], P["width"]; g = np.exp(self.om * np.clip(1 - self.phi, .05, 1) * T)
        # standing: hold the DCM over the middle, or over the stance foot just before the first step
        gx, gy = rx / 2, np.where(self.shift, -.04, ry / 2)
        k = P["cop_stand"]
        sx, sy = self.dx + k * (self.dx - gx), self.dy + k * (self.dy - gy)
        sx, sy = sx + self.I[:, 0], sy + self.I[:, 1]                             # a steady pull on the hand moves the pressure for good
        lx = np.clip(sx, np.minimum(rx, 0) - .075, np.maximum(rx, 0) + .075); ly = np.clip(sy, ry - .02, .02)
        # stepping: nudge the DCM towards the path that makes the nominal step right
        nx = (self.c[:, 0] * T * E / (E - 1)) / g; ny = (-W * E / (1 + E) + self.c[:, 1] * T * E / (E - 1)) / g
        kx = np.clip(P["cop_step"] * (self.dx - nx), -.075, .075); ky = np.clip(P["cop_step"] * (self.dy - ny), -.022, .022)
        share = np.where(st, np.clip(1 - ly / ry, 0, 1), 1.0)
        return np.where(st, lx, kx), np.where(st, ly, ky), share, rx, ry

    def _plan(self):
        """Touchdown point of the right (swing) foot relative to the left sole, in the heading frame."""
        P, om, T = self.p, self.om, self.p["T"]
        dx, dy = self._h(self.dcm - self.pf[:, 0, :2])
        left = np.clip(1 - self.phi, 0.05, 1) * T
        g = np.exp(om * left); E = np.exp(om * T)
        vx, vy, wz = self.c.T
        self.tx = P["kx"] * (dx * g - vx * T / (E - 1))                           # steady two-step gait: DCM at touchdown minus
        self.ty = P["ky"] * (dy * g) - P["width"] / (1 + E) - vy * T / (E - 1)    # the offset it must have from the new foot
        self.dx, self.dy = dx, dy
        # near the wanted stance the foot goes exactly onto its print, unless balance wants it far from there
        self._prints(); hx, hy = self._h(self.gp[:, 1] - self.pf[:, 0, :2])
        off = np.hypot(hx - self.tx, hy - self.ty)
        self.pin = np.where(self.has | self.halt, np.clip((P["pin_far"] - off) / .08, 0, 1) * (np.abs(hx) < .45) * (hy < -P["minsep"]) * (hy > -.45), 0)
        self.tx += self.pin * (hx - self.tx); self.ty += self.pin * (hy - self.ty)

    def _obs(self):
        R, P = self.R, self.p
        v = self._h(self.vel[:, :2])
        rel = self.pf[:, 1] - self.pf[:, 0]; rx, ry = self._h(rel)
        ph = np.minimum(self.phi, 1.25)
        cols = [R[:, 2, :], self.w * .25, v[0][:, None], v[1][:, None], self.vel[:, 2:], (self.pos[:, 2] - np.minimum(self.pf[:, 0, 2], self.pf[:, 1, 2]) - P["height"])[:, None] * 5,
                self.c * (1, 1, 1), np.sin(np.pi * ph)[:, None], np.cos(np.pi * ph)[:, None], self.stand[:, None], self.start[:, None], self.con,
                np.clip(self.dx, -1, 1)[:, None] * 2, np.clip(self.dy, -1, 1)[:, None] * 2, np.clip(self.tx, -1, 1)[:, None], np.clip(self.ty, -1, 1)[:, None],
                rx[:, None] * 2, ry[:, None] * 2, rel[:, 2:] * 5, wrap(self.yf - self.yaw[:, None]) * 2,
                self.q - NOM, self.dq * .05, self.last,
                np.stack([self.has, self.pin, self.placed], 1), (np.clip(self.fe, -.3, .3) * (self.has | self.halt)[:, None, None] * 8).reshape(self.n, 6)]
        return np.concatenate(cols, 1).astype(np.float32)

    def post(self, act):
        P, n = self.p, self.n
        act = np.clip(np.asarray(act, float), -4, 4)
        sw = self.start & (self._choice(act) > 0)
        if sw.any():                                    # step with the other leg first
            act[sw] = self.mirror_action(act[sw]); self._mirror_state(sw); self._kin()
            c, s = np.cos(self.yaw), np.sin(self.yaw); self.cs = c, s
            self.com = self.pos + self.R[:, :, 0] * P["com_x"]; self.dcm = self.com[:, :2] + self.vel[:, :2] / self.om; self.mid = self.pf[:, :, :2].mean(1)
            self.p0[sw] = self.pf[sw, 1]; self.y0[sw] = self.yf[sw, 1]
            self._plan()
        act = act.copy(); act[:, :15] *= (1 - P["quiet"] * self.rest)[:, None]        # planted legs belong to the model; the network's constant offsets make feet creep
        self.last = act
        c, s = self.cs; st = self.stand; vx, vy, wz = self.c.T
        rate = np.clip(1 + .3 * act[:, NJ + 2], .6, 1.8)
        phi = np.minimum(self.phi + DT / P["T"] * rate, 1.3)
        free = 1 - self.pin; b = self.bias * self.pin[:, None]
        tx = np.clip(self.tx + .1 * free * act[:, NJ] + b[:, 0], -P["reach_x"], P["reach_x"])
        ty = np.clip(self.ty + .1 * free * act[:, NJ + 1] + b[:, 1], -P["reach_y"], -P["minsep"])
        td = np.stack([self.pf[:, 0, 0] + c * tx - s * ty, self.pf[:, 0, 1] + s * tx + c * ty], 1); self.td = td
        # swing foot, a little ahead of time to make up for the servo's lag
        ph = np.clip(phi + P["swing_look"] / P["T"], 0, 1)
        u = np.clip(ph / .85, 0, 1); u = u * u * (3 - 2 * u)
        swp = np.empty((n, 3)); swp[:, :2] = self.p0[:, :2] + u[:, None] * (td - self.p0[:, :2])
        zg = self.pf[:, 0, 2]
        swp[:, 2] = zg + P["clear"] * np.sin(np.pi * np.clip(ph, 0, 1)) + (self.p0[:, 2] - zg) * (1 - u) - .03 * np.clip(phi - .85, 0, .4) / .4
        y1 = self.yf[:, 0] + wz * P["T"]; y1 = y1 + self.pin * wrap(self.g[:, 2] + b[:, 2] - y1)
        yd_sw = self.y0 + u * wrap(y1 - self.y0)
        # pelvis: upright, at height, horizontally where it is going anyway (stance leg does not fight the pendulum)
        yaw_des = np.where(st, self.yf[:, 0] + wrap(self.yf[:, 1] - self.yf[:, 0]) / 2, self.yf[:, 0] + wz * P["T"] * (phi - .5))
        yaw_des = self.yaw + np.clip(wrap(yaw_des - self.yaw), -.3, .3)
        c1 = -self.R[:, 2, 0]                                                    # sine of the forward pitch
        lean = np.where(st, 0, P["lean"]); lean = lean + P["k_pitch"] * (lean - c1) - P["d_pitch"] * self.w[:, 1]
        roll = -P["k_pitch"] * self.R[:, 2, 1] - P["d_pitch"] * self.w[:, 0]
        Rd = rot(2, yaw_des) @ rot(1, np.clip(lean, -.3, .3)) @ rot(0, np.clip(roll, -.3, .3))
        body = np.empty((n, 3))
        body[:, :2] = self.pos[:, :2] + P["look"] * self.vel[:, :2]
        body[:, 2] = np.where(st, self.pf[:, :, 2].mean(1), zg) + P["height"]
        foot = np.empty((n, 2, 3)); foot[:, 0] = self.pf[:, 0]; foot[:, 1] = np.where(st[:, None], self.pf[:, 1], swp)
        an = (st & self.held)[:, None]
        foot[..., :2] = np.where(an[..., None], self.pf[..., :2] + P["k_anchor"] * (self.anchor[..., :2] - self.pf[..., :2]), foot[..., :2])
        yf = np.stack([self.yf[:, 0], np.where(st, self.yf[:, 1], yd_sw)], 1)
        yf = np.where(an, self.yf + P["k_anchor"] * wrap(self.anchor[..., 3] - self.yf), yf)
        Rt = np.swapaxes(Rd, 1, 2)
        pt = (Rt[:, None] @ (foot - body[:, None])[..., None])[..., 0]
        Rl = Rt[:, None] @ rot(2, yf)
        pt[:, 1] *= YM; Rl[:, 1] = Rl[:, 1] * YM[:, None] * YM
        r = np.sqrt((pt[..., :1] ** 2 + pt[..., 1:2] ** 2 + pt[..., 2:] ** 2)); pt *= np.minimum(1, .85 / r)
        old = self.qik; self.qik = ik(old, pt, Rl)
        legs = self.qik.copy()
        lag = np.clip(self.qik[:, 1] - old[:, 1], -.25, .25) / DT * (KD[:6] / KP[:6]) * P["lag"]       # the servo damps towards zero speed
        legs[:, 1] += lag * (~st & (phi > .12))[:, None]
        # the ground force that puts the centre of pressure where wanted, through the actual pose, as joint torque / kp
        px, py, share, rx, ry = self._cop()
        _, _, O, A = fk(self.legs); Rp = np.swapaxes(self.R, 1, 2); dql = self.dq[:, :12].reshape(n, 2, 6)
        for k in (0, 1):
            sh = share if k == 0 else 1 - share
            if k and not st.any(): break
            cop = self.pf[:, k].copy()                                           # each foot carries its load at its own part of it
            ox = np.where(st, np.clip(px - (0 if k == 0 else rx), -.075, .075), px)
            oy = np.where(st, np.clip(py - (0 if k == 0 else ry), -.02, .02), py)
            cop[:, 0] += c * ox - s * oy; cop[:, 1] += s * ox + c * oy
            tot = np.stack([self.pf[:, 0, 0] + c * px - s * py, self.pf[:, 0, 1] + s * px + c * py, self.pf[:, 0, 2]], 1)
            F = self.com - tot; F = F * (MG / np.maximum(F[:, 2:], .4)); F[:, :2] = np.clip(F[:, :2], -150, 150)
            Fp = (Rp @ F[..., None])[..., 0]; sp = (Rp @ (cop - self.pos)[..., None])[..., 0]
            if k: Fp = Fp * YM; sp = sp * YM
            t = -(A[:, k] * cross(sp[:, None] - O[:, k], Fp[:, None])).sum(-1) * sh[:, None]
            legs[:, k, :4] += P["ff"] * t[:, :4] / KP[:4]
            on = np.where(st, 1.0, 1.0 if k == 0 else 0.0)[:, None]              # stance ankles are torque controlled
            dqa = dql[:, k, 4:] * (1 if k == 0 else LEGSIGN[4:])
            ank = self.legs[:, k, 4:] + (np.clip(t[:, 4:], -45, 45) + P["ank_d"] * KD[4:6] * dqa) / KP[4:6]
            legs[:, k, 4:] += on * (ank - legs[:, k, 4:])
        q = np.empty((n, NJ)); legs[:, 1] *= LEGSIGN
        q[:, :12] = legs.reshape(n, 12); q[:, 12:15] = 0; q[:, 15:] = ARMS
        # arms swing against the legs
        sg = np.where(st, 0, np.clip(self._h(self.pf[:, 1, :2] - self.pf[:, 0, :2])[0], -.4, .4))
        q[:, 15] += .8 * sg; q[:, 22] -= .8 * sg
        self.base = q.copy()
        q += act[:, :NJ] * SCALE
        q = np.clip(q, QMIN, QMAX)
        self.phi = np.where(st, 0, phi)
        m = self.side < 0
        if m.any(): q[m] = q[m][:, PERM] * SIGN
        return q

    def override(self, q, arms, m):
        """Robots m have their 14 arm targets (raw left 7, right 7) set by someone else; the network remembers what was really applied."""
        q[m, 15:] = arms[m]; full = q[m].copy(); f = self.side[m] < 0
        full[f] = full[f][:, PERM] * SIGN
        self.last[m, 15:NJ] = np.clip((full[:, 15:] - self.base[m, 15:]) / SCALE[15:], -4, 4)
        return q

    def _choice(self, act):
        """Positive: swing the canonical stance leg instead. By default the leg on the side the robot is falling to stays down."""
        ey = self._h(self.dcm - self.mid)[1]
        prior = np.where(np.abs(ey) > .03, np.where(ey > 0, -1, 1), np.where(self.c[:, 1] > .05, 1, -1))
        return prior + act[:, NJ + 3]


NOM = np.r_[-.312, 0, 0, .669, -.363, 0, -.312, 0, 0, .669, -.363, 0, 0, 0, 0, ARMS]
