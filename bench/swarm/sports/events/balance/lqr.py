"""Model-based balancer: find a balanced pose, linearise MuJoCo around it, solve the Riccati equation.

    python lqr.py simple|hard --out simple_lqr.npz

The benchmark's foot mesh touches the board at one point that jumps between heel and toe from step to step, so its
derivative is useless. The design model puts four small spheres under each foot instead (`design_model`). Only the
design uses it: the gains are then judged on the unchanged benchmark model.
"""
import argparse
import os
import re
import tempfile
from pathlib import Path

import mujoco
import numpy as np
from scipy.linalg import solve_discrete_are
from scipy.optimize import least_squares

from h1 import ASSETS, N, Q0

DECAY = 0.998          # yaw and the ball's own spin cannot be controlled; let the design forget them
PAD = "".join(f'<geom type="sphere" size="0.01" pos="{x} {y} -0.06" class="collision"/>' for x in (-0.09, 0.19) for y in (-0.014, 0.014))


def design_model(kind, robot="h1"):
    robots = ASSETS.parent / "robots"
    text = (robots / f"{robot}_pos.xml").read_text()
    text, n = re.subn(r'<geom class="collision" mesh="(left|right)_ankle_link"\s*/>', PAD, text)
    assert n == 2
    a, b = robots / f"_design_{os.getpid()}.xml", ASSETS / f"_design_{os.getpid()}.xml"
    try:
        a.write_text(text)
        b.write_text((ASSETS / f"{robot}_pos_balance_{kind}.xml").read_text().replace(f"robots/{robot}_pos.xml", f"robots/{a.name}"))
        m = mujoco.MjModel.from_xml_path(str(b))
    finally:
        a.unlink(missing_ok=True); b.unlink(missing_ok=True)
    return m


def balanced_pose(m, start):
    """The nearest state with zero acceleration, feet where they start: solve for a small move of every coordinate
    and the motor targets."""
    d, nv, nu = mujoco.MjData(m), m.nv, m.nu
    jv, jq = m.jnt_dofadr[m.actuator_trnid[:, 0]], m.jnt_qposadr[m.actuator_trnid[:, 0]]
    M = np.zeros((nv, nv))
    mujoco.mj_resetDataKeyframe(m, d, 0); d.qpos[:] = start; mujoco.mj_forward(m, d)
    scale = np.sqrt(d.qM[m.dof_Madr])

    sites = [m.site(f"{s}_foot").id for s in ("left", "right")]
    foot0 = d.site_xpos[sites, :2].copy()

    def put(z):
        q = start.copy()
        mujoco.mj_integratePos(m, q, z[:nv], 1)
        d.qpos[:], d.qvel[:], d.ctrl[:] = q, 0, q[jq] + z[nv:]
        mujoco.mj_forward(m, d)

    def f(z):
        put(z)
        return np.concatenate([d.qacc * scale, 20 * (d.site_xpos[sites, :2] - foot0).ravel(), 0.02 * z[:nv], 0.02 * z[nv:]])

    z = np.zeros(nv + nu)
    z = least_squares(f, z, x_scale=np.concatenate([np.full(nv, 0.05), np.full(nu, 0.1)]), diff_step=1e-6, max_nfev=200).x
    # settle exactly: drop the regulariser
    g = lambda dz: f(z + dz)[:nv]
    z = z + least_squares(lambda dz: np.concatenate([g(dz), 1e-4 * dz]), np.zeros_like(z), max_nfev=100).x
    put(z)
    return d.qpos.copy(), d.ctrl.copy(), float(np.abs(d.qacc).max())


def linearise(m, q, u, steps=10):
    d, nv, nu = mujoco.MjData(m), m.nv, m.nu
    d.qpos[:], d.ctrl[:] = q, u
    mujoco.mj_forward(m, d)
    A, B = np.zeros((2 * nv, 2 * nv)), np.zeros((2 * nv, nu))
    mujoco.mjd_transitionFD(m, d, 1e-6, True, A, B, None, None)
    An, Bn = np.eye(2 * nv), np.zeros_like(B)
    for _ in range(steps):
        Bn = A @ Bn + B
        An = A @ An
    jc = np.zeros((3, nv)); mujoco.mj_jacSubtreeCom(m, d, jc, 1)
    return An, Bn, jc


def cost(m, jc, w):
    """Quadratic cost: weight over the ball, its velocity, joints near the pose, board level, all with weights w."""
    nv = m.nv
    ball = m.body("rolling_pivot").id
    free = m.body_dofnum[ball] > 0
    bv = m.jnt_dofadr[m.body_jntadr[m.body("stand_board").id]]
    J = jc[:2].copy()
    if free:
        sv = m.jnt_dofadr[m.body_jntadr[ball]]
        J[0, sv] -= 1; J[1, sv + 1] -= 1
    Q = np.eye(2 * nv) * 1e-6
    Q[:nv, :nv] += w["com"] * J.T @ J
    Q[nv:, nv:] += w["comv"] * jc[:2].T @ jc[:2]
    i = np.arange(6, 6 + N) if m.nu == N else m.jnt_dofadr[m.actuator_trnid[m.actuator_trntype == 0, 0]]
    Q[i, i] += w["joint"]; Q[nv + i, nv + i] += w["jointv"]
    for a in (3, 4):
        Q[a, a] += w["pelvis"]; Q[nv + a, nv + a] += w["pelvisv"]
        Q[bv + a, bv + a] += w["board"]; Q[nv + bv + a, nv + bv + a] += w["boardv"]
    if free:
        for a in (0, 1):
            Q[sv + a, sv + a] += w["ball"]; Q[nv + sv + a, nv + sv + a] += w["ballv"]
    return Q


def level(m, qpos, qvel, bq, bv, ball=None):
    """The state seen from the ball, facing the way the board faces."""
    q, v = qpos.copy(), qvel.copy()
    w, x, y, z = q[bq + 3:bq + 7]
    yaw = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    c, s, turn = np.cos(yaw), np.sin(yaw), np.array([np.cos(yaw / 2), 0, 0, -np.sin(yaw / 2)])
    R, o = np.array([[c, s], [-s, c]]), (q[ball:ball + 2].copy() if ball else np.zeros(2))
    for a, b in [(0, 0), (bq, bv)] + ([(ball, bv + 6)] if ball else []):
        q[a:a + 2], v[b:b + 2] = R @ (q[a:a + 2] - o), R @ v[b:b + 2]
        out = np.zeros(4); mujoco.mju_mulQuat(out, turn, q[a + 3:a + 7] / np.linalg.norm(q[a + 3:a + 7])); q[a + 3:a + 7] = out
    return q, v


class LQR:
    def __init__(self, m, q, u, K):
        self.m, self.q, self.u, self.K = m, q, u, K
        j = m.body_jntadr[m.body("stand_board").id]
        self.bq, self.bv = m.jnt_qposadr[j], m.jnt_dofadr[j]
        self.ball = self.bq + 7 if m.nq > self.bq + 7 else None
        self.K = K.copy()
        if self.ball:
            self.K[:, self.bv + 9:self.bv + 12] = 0   # the ball looks the same however it is turned

    def error(self, qpos, qvel):
        q, v = level(self.m, qpos, qvel, self.bq, self.bv, self.ball)
        e = np.zeros(self.m.nv)
        mujoco.mj_differentiatePos(self.m, e, 1, self.q, q)
        return np.concatenate([e, v])

    def __call__(self, qpos, qvel):
        return self.u - self.K @ self.error(qpos, qvel)


def gains(A, B, Q, R):
    s = np.sqrt(DECAY)
    P = solve_discrete_are(s * A, s * B, Q, R)
    return np.linalg.solve(R + DECAY * B.T @ P @ B, DECAY * B.T @ P @ A)


W = dict(com=300, comv=30, joint=1, jointv=0.01, pelvis=10, pelvisv=0.3, board=3, boardv=0.1, ball=5, ballv=1)


def pose(m, knee=0.4, spread=0.0):
    d = mujoco.MjData(m)
    mujoco.mj_resetDataKeyframe(m, d, 0)
    q = d.qpos.copy()
    for s in ("left", "right"):
        q[m.joint(f"{s}_hip_pitch").qposadr[0]] = -knee / 2
        q[m.joint(f"{s}_knee").qposadr[0]] = knee
        q[m.joint(f"{s}_ankle").qposadr[0]] = -knee / 2
    d.qpos[:] = q; mujoco.mj_forward(m, d)
    foot = d.site_xpos[m.site("left_foot").id]
    q[2] += 0.40 + 0.02 - foot[2] - 0.0005            # soles on the board (site is 2 cm above the sole)
    return q


def design(kind, robot="h1", w=None, r=1.0, knee=0.4, m=None):
    m = m or design_model(kind, robot)
    start = pose(m, knee)
    if kind == "hard":                                # same stance, solved with the ball fixed first
        easy = design_model("simple", robot)
        start[:-7] = balanced_pose(easy, pose(easy, knee))[0]
    q, u, res = balanced_pose(m, start)
    A, B, jc = linearise(m, q, u)
    K = gains(A, B, cost(m, jc, {**W, **(w or {})}), r * np.eye(m.nu))
    return m, q, u, K, A, B, jc, res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("kind"); ap.add_argument("--out"); ap.add_argument("--knee", type=float, default=0.4)
    a = ap.parse_args()
    m, q, u, K, A, B, jc, res = design(a.kind, knee=a.knee)
    ev = np.abs(np.linalg.eigvals(A)); ec = np.abs(np.linalg.eigvals(A - B @ K))
    np.set_printoptions(precision=3, suppress=True, linewidth=160)
    print("residual acc", res, "\nq", q, "\nu", u)
    print("open", np.sort(ev)[::-1][:12], "\nclosed", np.sort(ec)[::-1][:12], "\n|K|", np.abs(K).max())
    if a.out:
        np.savez(a.out, q=q, u=u, K=K)
