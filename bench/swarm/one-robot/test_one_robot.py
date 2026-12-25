"""python3 test_one_robot.py : the parts that need no simulator."""
import json
import math
import sys
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "body"), str(HERE.parents[1] / "kitchen60/runs/2-unknown-k54/body")]
sys.dont_write_bytecode = True
import swing  # noqa: E402
from bus import NavBus  # noqa: E402
from robot_core import Frame  # noqa: E402
from director import HOLD, Director  # noqa: E402

THROW = json.loads((HERE / "body/throw.json").read_text())


class Swing(unittest.TestCase):
    def test_aim_lands_where_asked(self):
        c = THROW["chart"]
        x0, y0 = c["x"][0], c["y"][0]
        for dx, dy in ((0, 0), (.15, .03), (-.2, -.04)):
            u = swing.terms(*swing.aim(c, x0 + dx, y0 + dy))
            at = [sum(a * b for a, b in zip(c[k], u)) for k in "xy"]
            self.assertLess(math.dist(at, (x0 + dx, y0 + dy)), .02)

    def test_no_jumps(self):
        last = None
        for i in range(int(swing.end(THROW) * 500)):
            q, _ = swing.targets(THROW, i * .002)
            if last: self.assertLess(max(abs(a - b) for a, b in zip(q, last)), .12)
            last = q
        self.assertLess(max(abs(a - b) for a, b in zip(last, swing.READY)), .01)


class Story(unittest.TestCase):
    def body(self, **lessons):
        task = types.SimpleNamespace(born=None, leaving=None, toppling=False, phase="ACT", acting=None, frame=Frame.facing(2., 3., .8, 0., 1.),
                                     servo=types.SimpleNamespace(meas=(0., -.3, 0.)))
        ctx = types.SimpleNamespace(task=task, bus=NavBus())
        d = Director(ctx); d.on = lessons
        self.tick = 0
        return d, task

    def run_ticks(self, d, n, jobs=(), made=0, fallen=False):
        for _ in range(n):
            self.tick += 1
            s = {"tick": self.tick, "body": {"valid": True, "fallen": fallen, "pelvis_pos": [0., 2., .75]}, "jobs": {j: True for j in jobs}, "ball": {"made": made}}
            d.lead(s); d.observe(s)
        return s

    def plan(self, d, *names, **kw):
        d.hear({"name": "story.plan", "payload": {"steps": [{"do": n, "at": [1., 2., 0.], "n": 2} for n in names], **kw}})

    def test_strung_together(self):
        d, _ = self.body()
        self.plan(d, "OpenDrawer", "CloseDrawer")
        s = self.run_ticks(d, 1)
        self.assertEqual((s["task"]["name"], d.ctx.bus.goal), ("OpenDrawer", None))
        self.run_ticks(d, HOLD, ["OpenDrawer"])
        self.assertEqual(self.run_ticks(d, 1)["task"]["name"], "CloseDrawer")

    def test_walks_there_first_and_says_where_it_stands(self):
        d, task = self.body(go=True)
        self.plan(d, "OpenDrawer")
        s = self.run_ticks(d, 2)
        self.assertEqual(s["task"]["name"], "Go")
        d.ctx.bus.report(d.ctx.bus.rev, aligned=True)
        s = self.run_ticks(d, 1)
        self.assertEqual(s["task"]["name"], "OpenDrawer")
        self.assertEqual((task.born["ep"], task.born["task"], task.born["spawn"]), (s["ep"], "OpenDrawer", [1., 2., 0.]))

    def test_takes_its_hand_back(self):
        d, task = self.body(withdraw=True)
        self.plan(d, "OpenDrawer", "CloseDrawer")
        task.acting = "pull"
        self.run_ticks(d, HOLD - 5, ["OpenDrawer"])
        task.acting, task.phase = None, "APPROACH"          # the skill is content and forgets its hand; we do not
        self.run_ticks(d, 6, ["OpenDrawer"])
        self.assertEqual((d.mode, task.leaving), ("clear", "due"))
        self.assertFalse(self.run_ticks(d, 5, ["OpenDrawer"])["task"]["success"])
        task.leaving = None
        self.assertEqual(self.run_ticks(d, 1)["task"]["name"], "CloseDrawer")

    def test_backs_off_before_turning(self):
        d, _ = self.body(back=True, go=True)
        self.plan(d, "OpenDrawer", "CloseDrawer")
        d.mode = "do"
        self.run_ticks(d, HOLD + 1, ["OpenDrawer"])         # the robot stands at x 0, a metre behind a place that faces +x: nothing to leave
        self.assertEqual(d.mode, "go")
        d.last = d.step; d._mode("leave")
        near = {"tick": 1, "body": {"valid": True, "fallen": False, "pelvis_pos": [1.1, 2.2, .75]}}
        d.lead(near); d.observe(near)
        g = d.ctx.bus.goal
        self.assertEqual((round(g.x, 2), round(g.y, 2), g.yaw, d.mode), (.55, 2.2, 0., "leave"))

    def test_remembers_the_drawer_it_opened(self):
        d, task = self.body(go=True, remember=True)
        self.plan(d, "OpenDrawer", "CloseDrawer")
        d._mode("do"); task.acting = "pull"
        self.run_ticks(d, HOLD, ["OpenDrawer"])
        self.assertEqual(d.step["do"], "CloseDrawer")
        d._mode("do"); self.run_ticks(d, 1)
        x, y, z, _ = task.born["fixed"]
        self.assertEqual((round(x, 3), round(y, 3), z, task.born["tried"]), (2., 2.7, .8, 0))
        task.fixed = Frame(*task.born["fixed"])             # as the skill does; now a push that stops 5 cm short
        task.acting, task.servo.meas = "push", (0., .25, 0.); self.run_ticks(d, 1)
        task.acting = None; self.run_ticks(d, 5)
        self.assertEqual(round(task.fixed.y, 3), 2.95)

    def test_later_once(self):
        d, _ = self.body(later=True)
        self.plan(d, "OpenCabinet", "OpenDrawer")
        d._next("failed"); self.assertEqual(d.step["do"], "OpenDrawer")
        d._next("done"); self.assertEqual(d.step["do"], "OpenCabinet")
        d._next("failed"); self.assertTrue(d.over)
        self.assertEqual([e["payload"]["outcome"] for e in d.events if e["name"] == "story.step"], ["later", "done", "failed"])

    def test_waits_until_a_second_on_the_clock(self):
        d, _ = self.body(later=True)
        d.hear({"name": "story.plan", "payload": {"steps": [{"do": "Wait", "until": 200}, {"do": "OpenDrawer", "at": [1., 2., 0.]}]}})
        s = self.run_ticks(d, 199 * 500)
        self.assertEqual((s["task"]["name"], s["task"]["success"]), ("Wait", False))
        self.assertEqual(self.run_ticks(d, 502)["task"]["name"], "OpenDrawer")

    def test_baskets_count_from_the_start_of_the_step(self):
        d, _ = self.body()
        self.plan(d, "Shoot", "OpenDrawer")
        self.assertEqual(self.run_ticks(d, 5, made=3)["task"]["name"], "Shoot")
        self.assertEqual(self.run_ticks(d, 2, made=5)["task"]["name"], "OpenDrawer")


if __name__ == "__main__":
    unittest.main()
