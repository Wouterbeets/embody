import json
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP / "kit"))
try:
    import importlib.util

    spec = importlib.util.spec_from_file_location("late", LOOP / "kit/robo12late/play.py")
    late = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(late)
except ImportError:
    late = None

STILL = "class Controller:\n    note = None\n    def act(self, s):\n        return [%s] * 12\n"


@unittest.skipUnless(late, "needs mujoco")
class Late(unittest.TestCase):
    def world(self, motor_ms, sense_ticks):
        return type("World", (late.Late,), {"motor_ms": motor_ms, "sense_ticks": sense_ticks})(5, 40)

    def body(self, code):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        (Path(d.name) / "controller.py").write_text(code)
        return d.name

    def test_without_delay_it_is_version_3_to_the_last_digit(self):
        body = LOOP / "kit/robo12/champion"
        for family in ("shove", "payload"):
            new = late.run(body, family, 3, motor_ms=0, sense_ticks=0, pace=2.)
            old = late.play.run(body, family, 3, scoring=3)
            self.assertGreater(old["uptime"], .5)
            self.assertEqual({k: new[k] for k in old}, old)

    def test_marks_grow_up_to_the_new_pace(self):
        body = LOOP / "kit/robo12/champion"
        slow, fast = (late.run(body, "payload", 3, motor_ms=0, sense_ticks=0, pace=p) for p in (2., 2.5))
        self.assertAlmostEqual(slow["score"], 1.25 * fast["score"], places=4)
        self.assertEqual(late.play.PACE, 2.)

    def test_ice_reaches_the_contacts(self):
        w = self.world(0, 0)
        w.events = [dict(t=20, kind="ice", fric=.25, heal_t=60)]
        felt = []
        for t in range(100):
            w.tick(t / 500, True)
            felt.append({float(c.friction[0]) for c in w.data.contact})
        self.assertEqual((felt[15], felt[40], felt[90]), ({1.}, {.25}, {1.}))

    def test_ice_is_as_slippery_as_the_track_says(self):
        import random
        got = [late.plan("ice", random.Random(f"ice:{s}"))[0]["fric"] for s in range(300)]
        self.assertTrue(.4 <= min(got) < .41 and .59 < max(got) <= .6)

    def test_readings_are_as_old_as_drawn(self):
        now, then = self.world(0, 0), self.world(0, 3)
        for w in (now, then):
            w.told = []
            for t in range(40):
                w.told.append(w.obs())
                w.command([.1] * 12, t / 500)
                w.tick(t / 500, True)
        self.assertEqual(then.told[3:], now.told[:-3])
        self.assertEqual(then.told[0], then.told[2])

    def test_torque_reaches_63_percent_after_one_time_constant(self):
        w = self.world(8., 0)
        w.obs()
        for t in range(4):
            w.command([.5] * 12, t / 500)
            w.tick(t / 500, True)
        self.assertAlmostEqual(float(w.data.ctrl[3]), .5 * (1 - 2.718281828 ** -1), places=6)

    def test_every_trial_draws_both_delays_and_repeats_them(self):
        got = [late.draw(f, s) for f in late.play.FAMILIES for s in range(200)]
        self.assertEqual({d for _, d in got}, {1, 2, 3, 4})
        self.assertTrue(2 <= min(m for m, _ in got) < 2.1 and 7.9 < max(m for m, _ in got) <= 8)
        self.assertEqual(late.draw("ice", 7), late.draw("ice", 7))

    def test_the_track_names_the_files_it_depends_on(self):
        import loop
        spec = json.loads((LOOP / "kit/robo12late/track-v4.json").read_text())
        old = json.loads((LOOP / "kit/robo12/track-v3.json").read_text())
        for k in set(old) - {"about", "run", "world"}:
            self.assertEqual(spec[k], old[k])
        for f in spec["world"]:
            self.assertTrue((LOOP / "kit" / f).exists(), f)
        self.assertEqual(len(loop.world_of(spec)), 64)

    def test_the_body_is_not_told(self):
        body = self.body(STILL % "0.")
        log = Path(body) / "log"
        out = late.run(body, "ice", 2, str(log))
        self.assertIn("motor_ms", out)
        for line in log.read_text().splitlines()[:-1]:
            self.assertFalse({"motor_ms", "sense_ms"} & set(json.loads(line)["state"]))


if __name__ == "__main__":
    unittest.main()
