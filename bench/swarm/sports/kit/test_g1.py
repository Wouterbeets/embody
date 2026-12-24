"""Does the G1 rig match the policy's robot, obey the motor curves, and does the training model move like the judged one?"""
import unittest

import mujoco
import numpy as np

import g1
from ppo import Policy

RUN = Policy(g1.HERE / "g1_run.npz")


class Rig(unittest.TestCase):
    def test_same_robot(self):
        a, b = g1.build(train=True), g1.build(fingers=False)
        self.assertEqual([a.actuator(i).name for i in range(29)], g1.JOINTS)
        self.assertAlmostEqual(a.body_mass.sum(), g1.build().body_mass.sum(), places=6)
        rng, M = np.random.default_rng(0), []
        q = rng.uniform(-0.4, 0.4, a.nq - 7)
        for m in (a, b):
            d = mujoco.MjData(m); d.qpos[7:] = q; mujoco.mj_forward(m, d)
            M.append(np.zeros((m.nv, m.nv))); mujoco.mj_fullM(m, M[-1], d.qM)
        self.assertLess(np.abs(M[0] - M[1]).max(), 1e-6)

    def test_motor_curve(self):
        e = g1.G1(1, 0, train=False, vary=False)
        s, d, rng = e.servo, e.d[0], np.random.default_rng(1)
        for _ in range(300):
            before = d.qvel[s.va].copy()
            s.step(rng.uniform(-2, 2, (1, s.nu)), 1)
            t, v = d.ctrl[s.act], np.abs(before)
            top = np.where(t * before > 0, s.y1, s.y2) * np.clip((s.x2 - v) / (s.x2 - s.x1), 0, 1)
            self.assertTrue((np.abs(t) <= top + 1e-9).all())

    def test_runs_in_both_models(self):
        class Jog(g1.Lane):
            SPEED = 3.0
        for train in (True, False):
            e = Jog(2, 0, train=train)
            for _ in range(250):
                e.step(RUN(e.obs()))
                self.assertFalse(e.fallen().any())
            self.assertGreater(e.qpos[:, 0].min(), 10)


if __name__ == "__main__":
    unittest.main()
