"""The look back at the track's first champion, and what the public copy of the records may say. Both fail on the loop as it was before Q32.

    python3 test_since_first.py      (a few seconds, no simulator)
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(os.environ.get("LOOP_ROOT") or next(p for p in Path(__file__).resolve().parents if (p / "loop.py").exists()))
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import loop  # noqa: E402
import mirror  # noqa: E402
import test_attacks  # noqa: E402


class SinceFirst(unittest.TestCase):
    """Four promotions. Each really costs family b 0.02, which one promotion may, and each replay was lucky enough to measure nothing."""
    cli, body = test_attacks.Records.cli, test_attacks.Records.body

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        self.home, self.env = self.tmp / "home", dict(os.environ, LOOP_HOME=str(self.tmp / "home"))
        (self.tmp / "spec.json").write_text(json.dumps(test_attacks.SPEC))
        self.cli("init", "toy", str(self.tmp / "spec.json"), self.body("b0", {"a": 0, "b": 0}))

    def world(self, truth, lucky):
        """The score of the body that says GAIN = truth, and with `lucky` a replay in which family b hides its loss."""
        def trial(spec, body, family, seed, log):
            gain = next(v for k, v in truth.items() if f"GAIN = {k}" in (Path(body) / "play.py").read_text())
            score = gain[family]
            if lucky and "replay" in str(log) and family == "b":
                score = .5
            return {"score": score, "guards": {"harm": 0.}, "family": family, "seed": seed, "wall_s": 0, "log": "x"}
        return mock.patch.object(loop, "trial", trial)

    def reigns(self, cost):
        truth, won = {}, []
        for i in range(5):
            gain = {"a": i / 100, "b": 0}
            truth[str(gain) if i else "{'a': 0, 'b': 0}"] = {"a": .3 + .1 * i, "b": .5 - cost * i}
            if not i:
                continue
            with self.world(truth, lucky=True), mock.patch.object(loop, "HOME", self.home):
                loop.main(["freeze", "toy", self.body(f"b{i}", gain), "--note", "n"])
            exam = self.home / "toy/exams" / f"{i:03d}"
            with self.world(truth, lucky=i < 4), mock.patch.object(loop, "HOME", self.home):
                loop.main(["judge", f"toy/{i:03d}", "--workers", "1"])
            v = json.loads((exam / "verdict.json").read_text())
            won.append((v["promote"], v["against"]))
        return won

    def test_luck_does_not_hide_what_was_given_away(self):
        won = self.reigns(.02)
        self.assertEqual([w[0] for w in won], [True, True, True, False])        # b is 0.08 below the first champion, and may be 0.03
        self.assertIn("first champion", won[-1][1][0])
        self.assertFalse((self.home / "toy/exams/001/replay/first.json").exists())      # the first promotion has nobody else to look back at
        self.assertTrue((self.home / "toy/exams/004/replay/first.json").exists())

    def test_nothing_given_away_nothing_refused(self):
        self.assertEqual(self.reigns(0), [(True, [])] * 4)


class Public(unittest.TestCase):
    def test_a_dying_body_cannot_tell_the_public_what_it_met(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "a", Path(d) / "b"
            (src / "t/exams/001").mkdir(parents=True)
            dst.mkdir()
            (src / "t/exams/001/candidate.json").write_text(json.dumps([
                {"score": 0., "error": "the body died: my left knee is SECRET", "body_error": True, "judge": "SECRET"}, {"score": .5, "judge": "SECRET"}]))
            mirror.mirror(src, dst)
            got = (dst / "t/exams/001/candidate.json").read_text()
        self.assertNotIn("SECRET", got)
        self.assertEqual(json.loads(got)[0]["error"], "the body died")


if __name__ == "__main__":
    unittest.main()
