"""What a body's own folder and a machine's missing files may do to a kitchen trial: nothing unseen.   python3 test_sound.py   (no simulator)

Both fail on the kit as it was before Q37. KIT points at the folder with play.py.
"""
import gzip
import io
import contextlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KIT = Path(os.environ.get("KIT") or next(p for p in Path(__file__).resolve().parents if (p / "loop.py").exists()) / "kit/kitchen")
sys.path[:0] = [str(KIT)]
import play  # noqa: E402

REC = dict(falls=0, invalid=0, layout=56, seed=1147, sim_s=10, real_s=1, load_s=1, reason="cap", holds={})


class Sound(unittest.TestCase):
    def trial(self, fill):
        """One trial in which the body leaves behind what `fill` puts into its state folder. Returns the log and the result line."""
        def visit(body, task, kitchen, scene, out, cap_s):
            (Path(out) / "state/archive").mkdir(parents=True)
            fill(Path(out) / "state")
            return dict(REC, start="abc")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(play, "visit", side_effect=visit), \
                mock.patch.object(play, "unsound", return_value=[], create=True), contextlib.redirect_stdout(io.StringIO()) as said:
            self.secret = Path(d) / "secret"
            self.secret.write_text("the judge's own file")
            play.main(d, "OpenCabinet", 5000, f"{d}/log")
            return (Path(d) / "log").read_text(), json.loads(said.getvalue())

    def test_a_link_in_the_bodys_folder_does_not_bring_a_file_of_the_judge_into_the_log(self):
        def fill(state):
            (state / "archive/seg-0001.jsonl").symlink_to(self.secret)
            (state / "events.jsonl").symlink_to(self.secret)
        self.assertNotIn("judge's own", self.trial(fill)[0])

    def test_a_linked_archive_is_not_followed_either(self):
        def fill(state):
            (self.secret.parent / "seg-9").write_text("the judge's own file")
            (state / "archive").rmdir()
            (state / "archive").symlink_to(self.secret.parent)
        self.assertNotIn("judge's own", self.trial(fill)[0])

    def test_half_a_packed_file_and_a_pipe_do_not_stop_the_trial(self):
        def fill(state):
            (state / "archive/seg-0001.jsonl.gz").write_bytes(gzip.compress(os.urandom(9000))[:4000])
            os.mkfifo(state / "archive/seg-0002.jsonl")
            (state / "events.jsonl").write_text('{"kept": 1}\n')
        log, got = self.trial(fill)
        self.assertIn('{"kept": 1}', log)
        self.assertEqual(got["score"], 0)

    def test_a_scene_is_named_by_what_was_built(self):
        a, b = (play.result(dict(REC, start=s), "OpenCabinet", 150)["scene"] for s in ("abc", "abd"))
        self.assertNotEqual(a, b)


if __name__ == "__main__":
    unittest.main()
