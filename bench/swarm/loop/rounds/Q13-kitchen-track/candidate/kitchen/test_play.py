"""python3 -m unittest test_play   (no simulator needed)"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import play

HELD_OUT = {6, 12, 18, 24, 30, 36, 42, 48, 54, 60}


class Kitchen(unittest.TestCase):
    def test_no_seed_reaches_a_held_out_kitchen(self):
        families = json.loads((Path(play.__file__).parents[1] / "track.json").read_text())["families"]
        for f in families + list(play.TASKS):
            practice = {play.pick(f, s)[1] for s in range(5000)}
            exam = {play.pick(f, 1_000_000 + s * 7919)[1] for s in range(5000)}
            self.assertFalse((practice | exam) & HELD_OUT)
            self.assertFalse(practice & exam)
            self.assertEqual((len(practice), len(exam)), (34, 16))

    def test_a_held_out_kitchen_is_refused_before_anything_loads(self):
        with self.assertRaises(SystemExit):
            play.visit("body", "OpenDrawer", 6, 777, "/nonexistent", 1)

    def test_a_scene_that_starts_solved_is_void(self):
        self.assertTrue(play.given({"holds": {"CloseDrawer": {"tick": 500}}}))
        self.assertFalse(play.given({"holds": {"CloseDrawer": {"tick": 730}}}))
        self.assertFalse(play.given({"holds": {}}))

    def test_unbuildable_and_solved_scenes_are_replaced_by_the_same_next_one(self):
        rec = dict(falls=0, invalid=0, layout=50, seed=1, sim_s=1, real_s=1, load_s=1, reason="done")
        answers = [None, dict(rec, holds={"OpenCabinet": {"tick": 500}}), dict(rec, holds={"OpenCabinet": {"tick": 5000}})]
        said = io.StringIO()
        with tempfile.TemporaryDirectory() as body, mock.patch.object(play, "visit", side_effect=answers) as visit, \
                contextlib.redirect_stdout(said):
            play.main(body, "OpenCabinet", 3)
        scenes = [c.args[3] for c in visit.call_args_list]
        self.assertEqual([s - scenes[0] for s in scenes], [0, play.SCENES, 2 * play.SCENES])
        self.assertEqual(json.loads(said.getvalue())["held_s"], 10)

    def test_a_killed_runner_is_the_machines_failure_not_an_unusable_scene(self):
        with tempfile.TemporaryDirectory() as out, mock.patch.object(play.subprocess, "run") as run:
            run.return_value.returncode = -9
            with self.assertRaises(SystemExit):
                play.visit("body", "OpenDrawer", 13, 777, out, 1)
            run.return_value.returncode = 1
            self.assertIsNone(play.visit("body", "OpenDrawer", 13, 777, out, 1))

    def test_a_miss_pays_nothing_and_a_slow_hold_beats_it(self):
        self.assertEqual(play.score_of(None, 150), 0)
        self.assertEqual(play.score_of(150, 150), 0.8)
        self.assertLess(play.score_of(60, 150), play.score_of(10, 150))

    def test_a_broken_body_is_blamed_and_a_broken_world_is_not(self):
        rec = dict(holds={}, falls=0, invalid=0, layout=1, seed=1, sim_s=1, real_s=1, load_s=1)
        self.assertIn("body_error", play.result(dict(rec, reason="servo_died"), "OpenDrawer", 150))
        with self.assertRaises(SystemExit):
            play.result(dict(rec, reason="error: FatalError: x"), "OpenDrawer", 150)


if __name__ == "__main__":
    unittest.main()
