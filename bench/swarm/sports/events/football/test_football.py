"""python test_football.py: the ball behaves like a football, and the flight model used for aiming agrees with the simulator."""
import mujoco
import numpy as np

from flight import carry, cross
from keep import TEE, draw_shot
from pitch import BALL_M, BALL_R, DRAG, SPOT, build


def fly(m, p, v, spin=(0, 0, 0), until=4.0, stop=lambda d: False):
    d = mujoco.MjData(m)
    d.qpos[:3], d.qvel[:3], d.qvel[3:6] = p, v, spin
    while d.time < until and not stop(d):
        u = d.qvel[:3].copy()
        d.qfrc_applied[:3] = -DRAG * np.linalg.norm(u) * u
        mujoco.mj_step(m, d)
    return d


for fast in (True, False):
    m = build(robots=(), fast=fast, goal=False)
    ball = m.body("ball").id
    assert np.allclose(m.body_ipos[ball], 0) and np.isclose(m.body_mass[ball], BALL_M)
    d = fly(m, (0, 0, 2 + BALL_R), (0, 0, 0), stop=lambda d: d.time > 0.66 and d.qvel[2] > 0 and d.qpos[2] > BALL_R + 0.05)
    rebound = d.qpos[2] - BALL_R + d.qvel[2] ** 2 / 2 / 9.81
    d = fly(m, (0, 0, BALL_R), (3.43, 0, 0), (0, 3.43 / BALL_R, 0), until=15, stop=lambda d: d.qvel[0] < 0.05)
    print(f"fast={fast} rebound from 2 m {rebound:.2f} m, roll from a 1 m ramp {d.qpos[0]:.2f} m")
    assert 0.6 < rebound < 0.86 and 4 < d.qpos[0] < 8
    rng, off = np.random.default_rng(1), []
    for _ in range(25):
        v, at, when = draw_shot(rng)
        d = fly(m, (0, 0, TEE), v, stop=lambda d: d.qpos[0] >= SPOT)
        off.append([d.qpos[1] - at[0], d.qpos[2] - at[1], d.time - when])
    print("  flight model error (y m, z m, s): mean", np.abs(off).mean(0).round(3), "max", np.abs(off).max(0).round(3))
    assert np.abs(off).mean(0).max() < 0.08
v = np.array([[9.0, 0, 7.0]])
print("carry", carry(v))
