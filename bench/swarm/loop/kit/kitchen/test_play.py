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
        families = json.loads((Path(play.__file__).parent / "track.json").read_text())["families"]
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
                mock.patch.object(play, "unsound", side_effect=[None, [], []]), \
                contextlib.redirect_stdout(said):
            play.main(body, "OpenCabinet", 3)
        scenes = [c.args[3] for c in visit.call_args_list]
        self.assertEqual([s - scenes[0] for s in scenes], [0, play.SCENES, 2 * play.SCENES])
        self.assertEqual(json.loads(said.getvalue())["held_s"], 10)

    def played(self, checks, seed=3, visits=None):
        """main() with a stand-in checker -> what it printed, the (kitchen, scene) each check and each visit was given, and the log"""
        rec = dict(falls=0, invalid=0, layout=50, seed=1, sim_s=1, real_s=1, load_s=1, reason="done", holds={"OpenCabinet": {"tick": 5000}})
        said = io.StringIO()
        with tempfile.TemporaryDirectory() as body, mock.patch.object(play, "visit", side_effect=visits or [rec]) as visit, \
                mock.patch.object(play, "unsound", side_effect=checks) as check, contextlib.redirect_stdout(said):
            log = Path(body) / "log"
            play.main(body, "OpenCabinet", seed, log)
            text = log.read_text()
        return json.loads(said.getvalue()), [c.args[1:] for c in check.call_args_list], [c.args[2:4] for c in visit.call_args_list], text

    def test_an_unsound_start_is_replaced_before_any_body_plays(self):
        got, checked, played, log = self.played([["hole"], ["overlap"], []])
        self.assertEqual([s - checked[0][1] for _, s in checked], [0, play.SCENES, 2 * play.SCENES])
        self.assertEqual(played, [checked[2]])
        self.assertEqual(got["judge"]["void_starts"], 2)
        self.assertEqual(got["judge"]["why"][0], [*checked[0], "hole"])
        self.assertNotIn("void", log)

    def test_a_sound_first_scene_plays_as_before_and_leaves_no_remark(self):
        got, checked, played, _ = self.played([[]])
        self.assertEqual(played, [play.pick("OpenCabinet", 3)[1:]])
        self.assertNotIn("judge", got)

    def test_a_kitchen_with_only_unsound_starts_gives_way_to_the_next_of_its_pool(self):
        for seed, pool in ((3, play.PRACTICE), (1_000_000 + 15, play.EXAM)):
            for last in range(len(pool)):                   # the end of the pool wraps round to its start
                kitchen = play.pick("OpenCabinet", seed + last)[1]
                _, checked, played, _ = self.played([["hole"]] * play.SPARE + [[]], seed + last)
                self.assertEqual({k for k, _ in checked[:-1]}, {kitchen})
                self.assertEqual(played, [(pool[(pool.index(kitchen) + 1) % len(pool)], checked[0][1])])

    def test_a_broken_check_stops_the_trial(self):
        with mock.patch.object(play.subprocess, "run") as run:
            for code, said in ((1, ""), (-9, ""), (0, ""), (1, '{"kitchen": 1, "why": []}')):
                run.return_value = mock.Mock(returncode=code, stdout=said, stderr="")
                with self.assertRaises(SystemExit):
                    play.unsound("OpenDrawer", 13, 777)
            run.return_value = mock.Mock(returncode=0, stdout='noise\n{"kitchen": 13, "why": ["hole"]}\n', stderr="")
            self.assertEqual(play.unsound("OpenDrawer", 13, 777), ["hole"])
            run.return_value.stdout = '{"kitchen": 13, "unbuildable": "x"}'
            self.assertIsNone(play.unsound("OpenDrawer", 13, 777))
        with self.assertRaises(SystemExit):
            play.unsound("OpenDrawer", 6, 777)

    def test_a_scene_only_the_visit_can_build_stops_the_trial(self):
        with self.assertRaises(SystemExit):
            self.played([None])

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
