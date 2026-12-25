"""STOP if you build, tune or grow bodies for this track: don't read on, and don't quote this file in a card, a brief or a report.

These are the tests of the troubles that only exams draw.




















"""
import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

import mujoco

from test_rough import KIT, CHAMPION, hold, rough, world


class Unlisted(unittest.TestCase):
    def test_wind_leans_on_the_robot_with_the_force_it_says(self):
        for angle in (0., 2.):
            still, blown = world(), world([dict(t=0, kind="wind", n=30., angle=angle)])
            speed = []
            for w in (still, blown):
                w.model.opt.gravity[:] = 0
                w.data.qpos[2] = 3
                for _ in range(100):
                    w.command([0.] * 12, w.t / 500)
                    w.tick(w.t / 500, True)
                mujoco.mj_subtreeVel(w.model, w.data)
                speed.append(w.data.subtree_linvel[0][:2] * w.model.body_mass.sum())
            pushed = speed[1] - speed[0]
            self.assertAlmostEqual(pushed[0], 30 * .2 * math.cos(angle), delta=.1)      # 30 N for 0.2 s
            self.assertAlmostEqual(pushed[1], 30 * .2 * math.sin(angle), delta=.1)

    def test_a_caught_cable_pulls_on_its_joint(self):
        speed = []
        for e in ([], [dict(t=0, kind="caught_cable", joint=3, nm=15.)]):
            w = world(e)
            w.model.opt.gravity[:] = 0
            w.data.qpos[2], w.data.qpos[10] = 3, .8
            for _ in range(5):
                w.command([0.] * 3 + [0. if e else 15 / 180] + [0.] * 8, w.t / 500)       # without the cable the motor pulls as much
                w.tick(w.t / 500, True)
            speed.append(float(w.data.qvel[9]))
        self.assertGreater(abs(speed[0]), .1)
        self.assertAlmostEqual(speed[1] / speed[0], 1, delta=.02)

    def test_a_broken_toe_carries_nothing_in_front(self):
        for foot in (0, 1):
            w = world([dict(t=0, kind="broken_toe", foot=foot, lost=.07)])
            hold(w, 40)
            reach = []
            for geom in (w.l_foot, w.r_foot):
                spots = [w.data.geom_xmat[geom].reshape(3, 3).T @ (c.pos - w.data.xpos[w.model.geom_bodyid[geom]]) for c in w.data.contact[:w.data.ncon] if geom in (c.geom1, c.geom2)]
                reach.append((round(max(x[0] for x in spots), 2), round(min(x[0] for x in spots), 2)))
            self.assertEqual(reach[foot], (.08, -.08))
            self.assertEqual(reach[1 - foot], (.15, -.08))

    def test_all_three_last_through_a_fall(self):
        for e in (dict(kind="wind", n=30., angle=0.), dict(kind="caught_cable", joint=3, nm=15.), dict(kind="broken_toe", foot=0, lost=.07)):
            w = world([dict(e, t=0)])
            hold(w, 5)
            before = w.data.qfrc_applied.copy(), w.model.geom_size[w.l_foot].copy()
            w.data.qpos[2] = .3
            hold(w, 1100)                       # down for two seconds, then stood up again
            self.assertEqual(w.stats["resets"], 1)
            self.assertEqual([list(x) for x in before], [list(w.data.qfrc_applied), list(w.model.geom_size[w.l_foot])])

    def test_only_the_printed_result_carries_the_mark(self):
        seed = next(s for s in range(rough.EXAM, rough.EXAM + 99) if rough.troubles("strange", s)[0]["kind"] in rough.unlisted.KINDS)
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "log"
            r = subprocess.run([sys.executable, str(KIT / "play.py"), str(CHAMPION), "strange", str(seed), str(log)], capture_output=True, text=True)
            self.assertEqual(json.loads(r.stdout)["judge"], "unlisted")
            for word in ("unlisted", "judge", *rough.unlisted.KINDS):
                self.assertNotIn(word, log.read_text())


if __name__ == "__main__":
    unittest.main()
