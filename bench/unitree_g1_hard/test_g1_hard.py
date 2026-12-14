import math
import unittest

from control import N_MOTORS, N_TRIM, NOMINAL_TRIM, G1EvoSlot, compute_torques, decode_state, resolve_tune
from physics import HardUnitreeG1


class TestHardUnitreeG1(unittest.TestCase):
    def test_resolve_tune_enforces_lease_and_bounds(self):
        ver, trim = resolve_tune(100, {"version": 100, "expires": 103, "trim": [9.0, -9.0] + [9.0] * N_MOTORS + [9.0] * N_MOTORS + [-1.0] * N_MOTORS})
        self.assertEqual(ver, 100)
        self.assertEqual(len(trim), N_TRIM)
        self.assertAlmostEqual(trim[0], 0.22)
        self.assertAlmostEqual(trim[1], -0.16)
        self.assertAlmostEqual(trim[2], 2.10)
        self.assertAlmostEqual(trim[2 + N_MOTORS], 0.10)
        self.assertAlmostEqual(trim[2 + 2 * N_MOTORS], 0.0)

        # Expired or non-finite frame falls back cleanly to nominal
        self.assertEqual(resolve_tune(105, {"version": 100, "expires": 103, "trim": NOMINAL_TRIM}), (0, NOMINAL_TRIM))
        bad = list(NOMINAL_TRIM)
        bad[0] = math.nan
        self.assertEqual(resolve_tune(100, {"version": 100, "expires": 102, "trim": bad}), (0, NOMINAL_TRIM))

    def test_decode_state_fw1_and_fw2(self):
        w = HardUnitreeG1(seed=7, seconds=1.0)
        obs1 = w.observe()
        dec1, is_fw2 = decode_state(obs1, None)
        self.assertIsNotNone(dec1)
        self.assertFalse(is_fw2)
        self.assertEqual(len(compute_torques(dec1, NOMINAL_TRIM)), N_MOTORS)

        # Jump past firmware v2.0 boundary
        w.t = w.total_ticks // 2 + 1
        obs2 = w.observe()
        self.assertEqual(obs2["fw"], "2.0")
        self.assertEqual(decode_state(obs2, None), (None, False))

        mapping = {
            "status": "telemetry.state",
            "rpy": "telemetry.imu.euler",
            "gyro": "telemetry.imu.omega",
            "vel": "telemetry.base.vxyz",
            "com_rel": "telemetry.base.com_offset",
            "q": "telemetry.actuators.pos",
            "dq": "telemetry.actuators.vel",
        }
        dec2, is_fw2 = decode_state(obs2, mapping)
        self.assertIsNotNone(dec2)
        self.assertTrue(is_fw2)
        self.assertEqual(len(dec2["q"]), N_MOTORS)

    def test_pmsm_observer_identifies_weak_motor_and_offset(self):
        evo = G1EvoSlot()
        true_gain = 0.55
        true_off = 0.03
        for t in range(1, 220):
            u_i = 0.35 if (t % 2 == 0) else -0.35
            y_i = true_gain * u_i + true_off
            u_app = [0.0] * N_MOTORS
            tau_m = [0.0] * N_MOTORS
            u_app[3] = u_i
            tau_m[3] = y_i * 139.0
            obs = {
                "t": t,
                "u_applied": u_app,
                "tau": tau_m,
                "echo": {"origin": t, "sample": [0.0, 0.0, 0.0, 0.0, 0.035, 0.0]},
            }
            evo.step(t, obs)
        self.assertAlmostEqual(evo.gain_hat[3], true_gain, delta=0.08)
        self.assertAlmostEqual(evo.offset_hat[3], true_off, delta=0.015)


if __name__ == "__main__":
    unittest.main()
