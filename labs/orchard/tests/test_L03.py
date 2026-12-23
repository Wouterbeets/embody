"""Run from the kit folder: python3 -I -B tests/test_L03.py"""

import copy
import inspect
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "public"), str(ROOT / "studies")]
import L03
import prim_bodyview as eye
from catalog import LABS

REGIMES = LABS["L03"]["regimes"]


def world(regime=REGIMES[0], seed=5, **k):
    return L03.World(regime, seed, dict(L03.KNOBS, **k))


class Recorder(L03.Policy):
    def __init__(self, *a):
        super().__init__(*a)
        self.log = []

    def act(self, now, slot):
        out = super().act(now, slot)
        self.log.append((now, out))
        return out


class Checks(unittest.TestCase):
    def test_geometry_matches_public_body_view(self):
        q7 = [h + 0.1 for h in L03.HOME]
        q = [0.0] * 43
        q[12:15] = (0.2, -0.05, 0.1)
        q[22:29] = q7
        seen = eye.arm_in_view(q, "right")[0]["palm"]
        for a, b in zip(seen, L03.project(L03.arm(q7)[0])):
            self.assertAlmostEqual(a, b, places=6)
        cam = eye.camera_pose(q, L03.PELVIS, L03.UNIT)[0]
        self.assertLess(math.dist(cam, L03.to_world(L03.torso(q[12:15]), eye.CAM_POS)), 1e-9)
        x = (0.4, -0.1, 0.2)
        self.assertLess(math.dist(x, L03.unproject(L03.project(x))), 1e-7)
        pose = L03.torso((0.2, 0.1, -0.1))
        self.assertLess(math.dist(x, L03.to_torso(pose, L03.to_world(pose, x))), 1e-9)

    def test_world_and_scoring_never_see_the_method(self):
        for f in (L03.World.__init__, L03.World.look, L03.World.target, L03.episode):
            self.assertNotIn("method", inspect.signature(f).parameters)
            self.assertNotIn("method", inspect.getsource(f))

    def test_message_has_no_capture_time_or_truth(self):
        w = world()
        m = w.look(w.frames[20], L03.HOME)
        self.assertEqual(set(m), {"stamp", "id", "target", "palm", "marks"})
        self.assertNotAlmostEqual(m["stamp"], w.frames[20]["t"], places=4)

    def test_frames_arrive_in_order_and_after_capture(self):
        for r in REGIMES:
            for s in range(30):
                fs = world(r, s).frames
                self.assertTrue(all(f["arrival"] >= f["t"] + L03.MIN_LAG - 1e-9 for f in fs))
                self.assertTrue(all(a["arrival"] < b["arrival"] for a, b in zip(fs, fs[1:])))

    def test_no_future_frame_changes_an_earlier_action(self):
        cut = 1.7
        for m in ["base", *"ABCDEFGH"]:
            logs = []
            for spoil in (False, True):
                w = world(REGIMES[1])
                if spoil:
                    w.frames = [copy.deepcopy(f) for f in w.frames]
                    for f in w.frames:
                        if f["arrival"] > cut:
                            f["noise"] = [(90, -70, 0.3)] * 6
                            f["stamp"] += 1.0
                p = Recorder(m, w.map)
                L03.episode(p, w)
                logs.append(p.log)
            early = [[x for x in log if x[0] < cut] for log in logs]
            self.assertEqual(*early, m)
            self.assertNotEqual(*logs, m)

    def test_every_clock_is_causal(self):
        for m in ["base", *"ABCDEFGH"]:
            w = world(REGIMES[2], 8)
            p = L03.Policy(m, w.map)
            hear = p.hear

            def check(msg, now, truth=None):
                hear(msg, now, truth)
                self.assertLessEqual(p.clock, now)

            p.hear = check
            L03.episode(p, w)

    def test_order_and_repeat_do_not_matter(self):
        first = {m: L03.block(m, REGIMES[1], 9, episodes=2) for m in ("base", "B", "G")}
        again = {m: L03.block(m, REGIMES[1], 9, episodes=2) for m in ("G", "base", "B")}
        self.assertEqual(first, again)

    def test_accounting(self):
        for m in ("base", "H"):
            x = L03.block(m, REGIMES[1], 11, episodes=6)
            k = x["metrics"]
            self.assertEqual(k["targets"], 24)
            self.assertEqual(x["score"], k["good"] / 24)
            self.assertLessEqual(k["good"] + k["wrong_close"] + k["no_close"], 24)

    def test_fused_clock_fails_outside_its_bound(self):
        """The favourite arm must fail when the real delay is further off than its bound; the palm clock can still find it."""
        def error(method):
            total = 0
            for s in range(8):
                w = world(REGIMES[0], s, delay_sd=0.0)
                for f in w.frames:
                    f["arrival"] += 0.095
                x = L03.episode(L03.Policy(method, w.map), w)
                total += x["lag"] / x["frames"] / 8
            return total

        self.assertGreater(error("G"), 0.030)
        self.assertLess(error("E"), error("base"))

    def test_palm_clock_falls_back_when_the_hand_is_still(self):
        w = world(REGIMES[0], 3)
        for m in ("E", "base"):
            p = L03.Policy(m, w.map)
            for i in range(40):
                p.feel(L03.HOME, w.waist(i * L03.DT))
            f = dict(w.frames[2], foreign=None)
            p.hear(w.look(f, L03.HOME), 0.39)
            self.assertAlmostEqual(p.clock, 0.39 - L03.MEAN_DELAY)

    def test_palm_clock_recovers_a_known_delay_when_the_hand_moves(self):
        w = world(REGIMES[0], 3, noise=0.0)
        w.bias = (0.0, 0.0)
        p = L03.Policy("E", w.map)
        pose = lambda t: tuple(h + 1.0 * t * (i in (0, 3)) for i, h in enumerate(L03.HOME))
        for i in range(60):
            p.feel(pose(i * L03.DT), w.waist(i * L03.DT))
        f = dict(w.frames[2], t=0.44, foreign=None)
        p.hear(w.look(f, pose(0.44)), 0.59)
        self.assertAlmostEqual(p.clock, 0.44, places=6)

    def test_unknown_method_is_rejected(self):
        for m in ("oracle", "lagfit", "AB", ""):
            with self.assertRaises(ValueError):
                L03.evaluate(m, REGIMES[0], 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
