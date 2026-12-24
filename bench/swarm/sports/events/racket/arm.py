"""Where the racket is, where it can go, and joint paths that get it there on time: waist yaw and the right arm, 8 joints."""
import mujoco
import numpy as np

ARM = np.r_[12, 22:29]


def quintic(q0, v0, a0, q1, v1, a1, T):
    """Coefficients c[k] of q(t) = sum c[k] t^k."""
    T = max(T, 1e-3)
    c = np.array([q0, v0, a0 / 2, 0 * q0, 0 * q0, 0 * q0])
    d = np.array([q1 - (c[0] + c[1] * T + c[2] * T ** 2), v1 - (c[1] + 2 * c[2] * T), a1 - 2 * c[2]])
    c[3] = (10 * d[0] - 4 * d[1] * T + .5 * d[2] * T ** 2) / T ** 3
    c[4] = (-15 * d[0] + 7 * d[1] * T - d[2] * T ** 2) / T ** 4
    c[5] = (6 * d[0] - 3 * d[1] * T + .5 * d[2] * T ** 2) / T ** 5
    return c


def along(c, t):
    p = np.array([[1, t, t ** 2, t ** 3, t ** 4, t ** 5], [0, 1, 2 * t, 3 * t ** 2, 4 * t ** 3, 5 * t ** 4], [0, 0, 2, 6 * t, 12 * t ** 2, 20 * t ** 3]])
    return p @ c


class Arm:
    def __init__(self, rig, col=1):
        """col: which axis of the tool is aimed. 1, the blade's normal; 2, the length of the bat."""
        self.col = col
        self.m, self.d = rig.m, mujoco.MjData(rig.m)
        self.qa, self.va, self.site = rig.qa, rig.va, rig.sweet
        self.lo, self.hi, self.vmax, self.cap = rig.lo[ARM] + .03, rig.hi[ARM] - .03, .8 * rig.rated[ARM], rig.cap[ARM]
        self.d.qpos[rig.bq:rig.bq + 7] = [0, 0, 50, 1, 0, 0, 0]
        self.jp, self.jr = np.zeros((3, rig.m.nv)), np.zeros((3, rig.m.nv))

    def body(self, pos, quat, q):
        """Set the rest of the body once; arm calls then only move the arm."""
        self.d.qpos[:3], self.d.qpos[3:7], self.d.qpos[self.qa] = pos, quat, q

    def fk(self, qa, jac=False):
        """Sweet spot, aimed axis and their Jacobians."""
        m, d = self.m, self.d
        d.qpos[self.qa[ARM]] = qa
        mujoco.mj_kinematics(m, d)
        R = d.site_xmat[self.site].reshape(3, 3)
        if not jac:
            return d.site_xpos[self.site].copy(), R[:, self.col].copy()
        mujoco.mj_comPos(m, d)
        mujoco.mj_jacSite(m, d, self.jp, self.jr, self.site)
        n = R[:, self.col].copy()
        Jp, Jr = self.jp[:, self.va[ARM]], self.jr[:, self.va[ARM]]
        Jn = -np.array([[0, -n[2], n[1]], [n[2], 0, -n[0]], [-n[1], n[0], 0]]) @ Jr
        return d.site_xpos[self.site].copy(), n, Jp.copy(), Jn

    def ik(self, p, n, q, rest, iters=25, wp=1.0, wn=.25, waist=False):
        """Damped least squares to blade centre p and normal n, leaning towards the rest pose. Returns joints, errors.
        Without waist, the waist stays at its rest angle: turning it late in a swing spins the hips the other way."""
        q = q.copy()
        if not waist:
            q[0] = rest[0]
        for i in range(iters):
            x, a, Jp, Jn = self.fk(q, True)
            e = np.r_[wp * (p - x), wn * (n - a)]
            J = np.vstack([wp * Jp, wn * Jn])
            if not waist:
                J[:, 0] = 0
            lam = 1e-4
            JT = J.T @ np.linalg.inv(J @ J.T + lam * np.eye(6))
            dq = JT @ e + (np.eye(8) - JT @ J) @ (rest - q) * (.25 if i < iters - 6 else 0)
            q = np.clip(q + np.clip(dq, -.4, .4), self.lo, self.hi)
        x, a = self.fk(q)
        return q, float(np.linalg.norm(p - x)), float(np.arccos(np.clip(a @ n, -1, 1)))

    def rates(self, q, v, waist=False, runup=.15):
        """Joint speeds that move the blade centre at v (relative to a still pelvis) while the blade turns as little as is cheap.
        A joint without room for its run-up, about speed x runup, leaves the work to the others."""
        _, _, Jp, Jn = self.fk(q, True)
        if not waist:
            Jp[:, 0] = Jn[:, 0] = 0
        W = 1 / np.array([1.5, 1, 1, 1, 1, 1.5, 1.5, 1.5]) ** 2
        J = np.vstack([Jp, .15 * Jn])
        for _ in range(3):
            JT = (W[:, None] * J.T) @ np.linalg.inv(J @ (W[:, None] * J.T) + np.diag([1e-5] * 3 + [3e-2] * 3))
            dq = JT @ np.r_[v, 0, 0, 0]
            dq += (W[:, None] * Jp.T) @ np.linalg.solve(Jp @ (W[:, None] * Jp.T) + 1e-5 * np.eye(3), v - Jp @ dq)
            start = q - runup * dq
            short = np.maximum(0, np.maximum(self.lo - start, start - self.hi)) / np.maximum(1e-6, runup * np.abs(dq))      # share of the run-up missing
            if short.max() < .05:
                break
            W = W * np.clip(1 - short, .05, 1) ** 2
        return dq * min(1, 1 / max(1e-9, np.max(np.abs(dq) / self.vmax)))
