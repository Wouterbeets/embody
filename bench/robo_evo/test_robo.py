import unittest

from control import Search, decode, resolve
from physics import LiveHumanoid, plan
from run import SCRIPT


class Contract(unittest.TestCase):
    def test_expiry_and_clamps(self):
        frame = {"version": 20, "expires": 23, "trim": [5, -3, 1]}
        self.assertEqual(resolve(22, frame), (20, [0.17, -0.12, 0.12]))
        for t, proposal in [
            (18, frame),
            (23, frame),
            (20, None),
            (20, dict(frame, expires=100)),
            (20, dict(frame, trim=[0, float("nan"), 0])),
            (20, dict(frame, trim=[1])),
        ]:
            self.assertEqual(resolve(t, proposal), (0, [0, 0, 0]))

    def test_sample_credit(self):
        learner = Search()
        echo = {"sample": [0, 0, 0, 0, 1], "trim": [0, 0, 0], "version": 1, "origin": 0}
        for t in range(300):
            learner.step(t, echo)
        self.assertEqual(len(learner.credit), 1)
        for t in range(300, 549):
            frame = learner.step(t, dict(echo, origin=t - 1, version=t))
        self.assertGreater(frame["trim"][2], 0)
        learner.step(549, dict(echo, origin=548, version=549))
        self.assertFalse(learner.credit)

    def test_gyro_compensated_trim(self):
        learner = Search()
        echo = {"sample": [0, 0, 0, 0, 0], "version": 0}
        learner.step(1, echo)
        frame = learner.step(2, dict(echo, sample=[0.14, -0.07, 10, 0, 0]))
        self.assertAlmostEqual(frame["trim"][0], 0.12)
        self.assertAlmostEqual(frame["trim"][1], -0.07)
        self.assertEqual(learner.step(3, echo)["trim"][1], 0)

    def test_real_schema_round_trip(self):
        w = LiveHumanoid(7, 60)
        self.assertEqual(plan(w, 30), plan(LiveHumanoid(7, 60), 30))
        state = w.noise.getstate()
        flat = w.obs()
        w.schema = 2
        w.noise.setstate(state)
        packet = w.obs()
        self.assertIsNone(decode(packet, None))
        restored = decode(packet, SCRIPT)
        self.assertEqual(
            restored, {k: v for k, v in flat.items() if k not in ("t", "goal")}
        )
        with self.assertRaises(ValueError):
            decode(packet, dict(SCRIPT, q="base.pos"))
