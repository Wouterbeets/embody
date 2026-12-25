"""Checks of version 5 of the walker's world. Every trouble is measured where the robot feels it. About two minutes: python test_rough.py"""
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

import mujoco
import numpy as np

LOOP = next(p for p in Path(__file__).resolve().parents if (p / "loop.py").exists())
KIT = next(p for p in (LOOP / "kit/robo12rough", Path(__file__).resolve().parents[1] / "kit/robo12rough") if p.exists())
sys.path.insert(0, str(LOOP))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("rough", KIT / "play.py")
rough = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rough)
CHAMPION, POSE = LOOP / "kit/robo12/champion", np.array(rough.robo.INIT_Q)
LIMITS = np.array([90, 140, 180, 180, 110, 80] * 2)
NEVER = 1 << 40


def world(events=(), seed=3, relief=False, motor_ms=0., sense_ticks=0, jitter=0):
    w = type("World", (rough.Rough,), dict(relief=relief, motor_ms=motor_ms, sense_ticks=sense_ticks, jitter=jitter))(seed, 40, reset_s=2.)
    w.events = [dict(e, heal_t=NEVER) for e in events]
    return w


def hold(w, ticks, each=lambda w: None):
    """Stand still with stiff joints."""
    for _ in range(ticks):
        q, dq = w.data.qpos[7:19], w.data.qvel[6:18]
        w.command(list((600 * (POSE - q) - 25 * dq) / LIMITS), w.t / 500)
        w.tick(w.t / 500, True)
        each(w)


def load_on_feet(w):
    """Newton on the left and on the right foot."""
    f, out = np.zeros(6), [0., 0.]
    for i in range(w.data.ncon):
        c = w.data.contact[i]
        for k, foot in enumerate((w.l_foot, w.r_foot)):
            if {c.geom1, c.geom2} == {w.floor_id, foot}:
                mujoco.mj_contactForce(w.model, w.data, i, f)
                out[k] += f[0]
    return np.array(out)


def mean_load(w, settle=150, over=50):
    got = []
    hold(w, settle)
    hold(w, over, lambda w: got.append(load_on_feet(w)))
    return np.mean(got, 0)


def body(code):
    d = tempfile.mkdtemp()
    (Path(d) / "controller.py").write_text(code)
    return d


class Old(unittest.TestCase):
    def test_on_level_ground_it_is_version_4_to_the_last_digit(self):
        for family in ("shove", "ice", "new_firmware"):
            motor, sense = rough.late.draw(family, 3)
            old = rough.late.run(CHAMPION, family, 3)
            new = rough.run(CHAMPION, family, 3, motor_ms=motor, sense_ticks=sense, relief=False, jitter=0, pace=2.5)
            self.assertGreater(old["uptime"], .1)
            self.assertEqual(new, old)

    def test_old_troubles_still_reach_the_robot(self):
        plain = mean_load(world())
        heavy = mean_load(world([dict(t=0, kind="payload", mult=1.5)]))
        w = world()
        self.assertAlmostEqual(heavy.sum() - plain.sum(), .5 * w.base_mass * 9.81, delta=.02 * plain.sum())
        for relief in (False, (2, .01, 0)):
            w = world([dict(t=5, kind="ice", fric=.5)], relief=relief)
            hold(w, 40)
            self.assertEqual({round(float(c.friction[0]), 6) for c in w.data.contact[:w.data.ncon]}, {.5})
        w = world([dict(t=0, kind="knee_derate", leg=1, gain=.5)])
        w.command([.4] * 12, 0)
        w.tick(0, True)
        self.assertAlmostEqual(float(w.data.actuator_force[9]), .5 * float(w.data.actuator_force[3]), places=6)
        w = world([dict(t=0, kind="shove", fx=100., fy=0., dur=60)])
        calm = world()
        hold(w, 30), hold(calm, 30)
        self.assertGreater(w.data.qvel[0] - calm.data.qvel[0], .05)


class Floor(unittest.TestCase):
    def test_strength_stays_within_what_the_track_says(self):
        route = world().route
        got = [rough.ground.Ground(s, route) for s in range(12)]
        for g in got:
            self.assertTrue(0 <= g.slope <= 8 and 0 <= g.bump <= .03 and g.edge in (-.05, 0., .05))
        hills = rough.ground.Ground(1, route, 8, 0, 0)
        up, along = np.gradient(hills.z, rough.ground.CELL)
        self.assertAlmostEqual(math.degrees(math.atan(np.hypot(up, along).max())), 8, delta=1)
        bumps = rough.ground.Ground(1, route, 0, .03, 0)
        self.assertAlmostEqual(np.abs(bumps.z).max(), .03, places=3)

    def test_half_of_the_routes_have_an_edge_and_gentle_ground_is_common(self):
        r = [random.Random(f"ground:{s}") for s in range(2000)]
        drawn = [(8 * x.random() ** 2, x.random(), x.random() < .5) for x in r]
        self.assertAlmostEqual(np.mean([e for *_, e in drawn]), .5, delta=.05)
        self.assertAlmostEqual(np.mean([s < 2 for s, *_ in drawn]), .5, delta=.05)

    def test_feet_stand_on_the_floor_that_the_map_shows(self):
        for relief, x in (((8, 0, 0), 20.), ((0, .03, 0), 20.), ((0, 0, .05), 11.), ((0, 0, .05), 51.), ((0, 0, -.05), 51.)):
            w = world(relief=relief)
            w._stand(x, 0., 0.)
            seen = []
            hold(w, 100, lambda w: seen.extend(float(c.pos[2]) - w.floor(*c.pos[:2]) for c in w.data.contact[:w.data.ncon] if c.dist < .0099))
            self.assertTrue(seen)
            self.assertLess(max(map(abs, seen)), .01, relief)
            if relief[2] and x > 50:
                self.assertAlmostEqual(w.floor(x, 0), relief[2], places=6)

    def test_a_tilted_sole_keeps_its_heel(self):
        """The engine's default solver drops it at a third of a degree."""
        w = world(relief=(0, 0, 0))
        w.data.qpos[2] = 0
        w.data.qpos[7:19] = 0
        w.data.qpos[7 + 4] = math.radians(1)
        mujoco.mj_forward(w.model, w.data)
        foot = w.data.geom_xpos[w.l_foot]
        lowest = foot[2] - .025 - .115 * math.sin(math.radians(1))
        w.data.qpos[2] = -lowest - .003
        mujoco.mj_forward(w.model, w.data)
        along = [float(c.pos[0] - w.data.geom_xpos[w.l_foot][0]) for c in w.data.contact[:w.data.ncon] if w.l_foot in (c.geom1, c.geom2)]
        self.assertLess(min(along), -.09)
        self.assertGreater(max(along), .09)

    def test_height_is_told_from_where_the_foot_stands(self):
        level, high = world(relief=(0, 0, 0)), world(relief=(0, 0, .05))
        for w in (level, high):
            w._stand(51., 0., 0.)
            hold(w, 50)
        self.assertAlmostEqual(high.data.qpos[2] - level.data.qpos[2], .05, delta=.002)
        self.assertAlmostEqual(high.obs()["z"], level.obs()["z"], delta=.01)

    def test_a_fall_counts_from_the_floor(self):
        w = world(relief=(8, 0, 0))
        spots = [(x, w.floor(x, 0)) for x in np.arange(10, 50, .5)]
        for x, z in (min(spots, key=lambda s: s[1]), max(spots, key=lambda s: s[1])):
            w._stand(x, 0., 0.)
            hold(w, 20)
            self.assertEqual(w.stats["falls"], 0, (x, z))


class Delays(unittest.TestCase):
    def test_age_comes_and_goes_within_20_ms_and_never_runs_backwards(self):
        got = [rough.draw(f, s) for f in rough.FAMILIES for s in range(200)]
        self.assertTrue(min(m for m, _ in got) < .1 and 9.9 < max(m for m, _ in got) <= 10)
        self.assertEqual({k for _, k in got}, {0, 1, 2, 3, 4})
        w, ages, last = world(sense_ticks=4, jitter=rough.JITTER), [], -1
        for _ in range(1500):
            t = w.obs()["t"]
            self.assertGreaterEqual(t, last)
            ages.append(w.t - t)
            last = t
            w.tick(w.t / 500, True)
        self.assertEqual(set(ages[10:]), {4, 5})
        self.assertAlmostEqual(np.mean(np.array(ages[10:]) == 5), .5, delta=.2)

    def test_torque_lags(self):
        w = world(motor_ms=8.)
        for _ in range(4):
            w.command([.5] * 12, w.t / 500)
            w.tick(w.t / 500, True)
        self.assertAlmostEqual(float(w.data.ctrl[3]), .5 * (1 - math.exp(-1)), places=6)


class New(unittest.TestCase):
    def test_two_at_once_are_two(self):
        apart, pairs = [], set()
        for s in range(300):
            e = rough.troubles("two_at_once", s)
            kinds = list(dict.fromkeys(x["kind"] for x in e))
            self.assertEqual(len(kinds), 2)
            first = [next(x["t"] for x in e if x["kind"] == k) for k in kinds]
            apart.append((first[1] - first[0]) / 500)
            pairs.add(frozenset(kinds))
            self.assertTrue(10 <= first[0] / 500 <= 16)
        self.assertTrue(4 <= min(apart) and max(apart) <= 8)
        self.assertEqual(len(pairs), 15)

    def test_a_bag_hangs_from_one_side(self):
        plain = mean_load(world())
        left, right = (mean_load(world([dict(t=0, kind="side_load", kg=6., y=y)])) for y in (.25, -.25))
        for loaded in (left, right):
            self.assertAlmostEqual(loaded.sum() - plain.sum(), 6 * 9.81, delta=.02 * plain.sum())
        self.assertGreater(left[0] - plain[0], 45)
        self.assertGreater(right[1] - plain[1], 45)

    def test_a_dry_joint_resists(self):
        speed = []
        for e in ([], [dict(t=0, kind="dry_joint", joint=3, nm=40.)]):
            w = world(e)
            w.model.opt.gravity[:] = 0
            w.data.qpos[2], w.data.qpos[10] = 3, .8
            for _ in range(25):
                w.command([0, 0, 0, 30 / 180] + [0] * 8, w.t / 500)
                w.tick(w.t / 500, True)
            speed.append(abs(float(w.data.qvel[9])))
        self.assertLess(speed[1], .1 * speed[0])

    def test_readings_stutter(self):
        w = world([dict(t=0, kind="stutter", ticks=15)])
        told = []
        for _ in range(5000):
            told.append(w.obs()["t"])
            w.tick(w.t / 500, True)
        still = [n for n in np.diff(np.flatnonzero(np.diff(told))) if n > 1]
        self.assertTrue(8 <= len(still) <= 30, len(still))                  # about twice a second for 10 s
        self.assertEqual(max(set(still), key=still.count), 16)

    def test_practice_never_draws_an_unlisted_trouble(self):
        import loop
        self.assertEqual(rough.EXAM, loop.DEV_LIMIT)
        spec, real = json.loads((KIT / "track-v5.json").read_text()), rough.unlisted.plan
        rough.unlisted.plan = lambda *a: self.fail("practice reached the unlisted troubles")
        try:
            practice = loop.dev_trials(spec, 991) + [("strange", s) for s in range(0, loop.DEV_LIMIT, 97)] + [("strange", loop.DEV_LIMIT - 1)]
            kinds = {e["kind"] for f, s in practice for e in rough.troubles(f, s) if f == "strange"}
        finally:
            rough.unlisted.plan = real
        self.assertEqual(kinds, {"side_load", "stutter", "dry_joint"})

    def test_exams_draw_them_in_half_of_the_strange_trials(self):
        import loop
        drawn = [s for f, s in loop.draw("x", rough.FAMILIES, 600) if f == "strange"]
        met = [rough.troubles("strange", s)[0]["kind"] for s in drawn]
        self.assertAlmostEqual(np.mean([k in rough.unlisted.KINDS for k in met]), .5, delta=.07)
        self.assertEqual(len(set(met)), 6)


class Track(unittest.TestCase):
    def test_the_track_names_what_it_depends_on(self):
        spec = json.loads((KIT / "track-v5.json").read_text())
        self.assertEqual(tuple(spec["families"]), rough.FAMILIES)
        for f in spec["world"]:
            self.assertTrue((LOOP / "kit" / f).exists(), f)

    def test_a_still_body_earns_nothing_and_no_body_is_told(self):
        d = body("class Controller:\n    note = None\n    def act(self, s):\n        return [0.] * 12\n")
        log = Path(d) / "log"
        out = rough.run(d, "strange", 5, str(log))
        self.assertLess(out["score"], .02)
        text = log.read_text()
        for word in ("judge", "motor_ms", "sense_ms", "slope", *(e["kind"] for e in rough.troubles("strange", 5))):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
