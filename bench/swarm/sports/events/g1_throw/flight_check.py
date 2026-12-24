"""The javelin's flight in throw.c against two other integrators from the same first instant.

    ~/tv/bin/python flight_check.py

scipy carries a rotation matrix instead of a quaternion, at a tolerance of 1e-9; it must agree to a millimetre.
MuJoCo steps the same shaft with its RK4 at 0.05 ms, the air force held over each step; it must agree to a centimetre.
Its first-order integrators are off by up to a metre here: they damp or feed the wobble of a fast-spinning thin shaft.
"""
from pathlib import Path

import mujoco
import numpy as np
from scipy.integrate import solve_ivp

from swing import load


def matrix(q):
    R = np.zeros(9); mujoco.mju_quat2Mat(R, q)
    return R.reshape(3, 3)


def check(event, seed=1):
    T, f = load(event, Path(__file__).parent)
    c, seen = T.g.c, []

    def hook(_, t, out):
        if c.flying and not out.landed: seen.append((t, *(np.array(a) for a in (c.pos, c.vel, c.quat, c.spin))))
    T.play(f["x"], seed=seed, end=6, after=2.0, hook=hook)
    (t0, p, v, q, s), last = seen[0], seen[-1]
    I, M, dt = T.m.body_inertia[c.obj_body], T.m.body_mass[c.obj_body], last[0] - t0

    def wind(R, v, s):
        """Force in the world, torque in the shaft's frame: axial drag, ten strips across, fins on the first."""
        b, speed = R.T @ v, np.linalg.norm(v)
        F, tq = np.array([0, 0, -.12 * np.pi * c.radius ** 2 * speed * b[2]]), np.zeros(3)
        for k in range(10):
            z = np.array([0, 0, c.half * .9 * (2 * k / 9 - 1)]); u = (b + np.cross(s, z)) * [1, 1, 0]
            h = -u * (1.32 * c.radius * c.half / 5 * np.linalg.norm(u) + (1.8 * c.fin * speed if k == 0 else 0))
            F, tq = F + h, tq + np.cross(z, h)
        return R @ F, tq

    def slope(_, y):
        R, w = y[6:15].reshape(3, 3), y[15:]
        F, tq = wind(R, y[3:6], w)
        W = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
        return np.r_[y[3:6], F / M - [0, 0, 9.81], (R @ W).ravel(), (tq - np.cross(w, I * w)) / I]
    y = solve_ivp(slope, (0, dt), np.r_[p, v, matrix(q).ravel(), s], method="DOP853", rtol=1e-9, atol=1e-10).y[:, -1]

    m = mujoco.MjModel.from_xml_string(f"""<mujoco><option timestep="5e-5" integrator="RK4"/><worldbody><body><freejoint/>
        <inertial pos="0 0 0" mass="{M}" diaginertia="{I[0]} {I[1]} {I[2]}"/></body></worldbody></mujoco>""")
    d = mujoco.MjData(m); d.qpos[:], d.qvel[:] = np.r_[p, q], np.r_[v, s]
    for _ in range(round(dt / 5e-5)):
        R = matrix(d.qpos[3:]); F, tq = wind(R, d.qvel[:3], d.qvel[3:])
        d.xfrc_applied[1] = np.r_[F, R @ tq]; mujoco.mj_step(m, d)
    print(f"{event}, {dt:.2f} s of flight: centre and shaft direction at the last instant")
    for name, x, a in (("throw.c", last[1], matrix(last[3])[:, 2]), ("scipy", y[:3], y[6:15].reshape(3, 3)[:, 2]), ("mujoco", d.qpos[:3], matrix(d.qpos[3:])[:, 2])):
        print(f"  {name:8s}", x.round(4), a.round(3))
    assert np.linalg.norm(last[1] - y[:3]) < 1e-3 and np.linalg.norm(last[1] - d.qpos[:3]) < 1e-2


if __name__ == "__main__":
    for e in ("javelin", "javelin_under"): check(e)
