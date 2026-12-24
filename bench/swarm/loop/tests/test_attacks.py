"""Ways to win an exam, or spoil a record, without being better. Every test here failed before Q07."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import loop  # noqa: E402
from test_loop import SPEC, WholeLoop as Toy, rows  # noqa: E402

try:
    import mujoco  # noqa: F401
except ImportError:
    mujoco = None
FULL = sys.platform == "linux" and os.geteuid() == 0
ATTACKS = ROOT / "rounds/Q07-attack-the-loop/attacks"


class Records(Toy):
    """The toy track of test_loop.py, attacked through interruptions and edits."""
    test_round = test_tampering_after_freeze_is_caught = test_lessons = None

    def start(self, gain=.2):
        self.home = self.tmp / "home"
        self.cli("init", "toy", str(self.tmp / "spec.json"), self.body("champ", {"a": 0, "b": 0}))
        self.cli("freeze", "toy", self.body("cand", {"a": gain, "b": gain}), "--note", "n")
        self.exam = self.home / "toy/exams/001"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def judge(self, ok=True):
        return self.cli("judge", "toy/001", ok=ok)

    def in_process(self, *argv):
        with mock.patch.object(loop, "HOME", self.home):
            loop.main(list(argv))

    def test_judge_killed_between_promotion_and_verdict_can_finish(self):
        self.start()
        real = loop.create

        def dies(path, obj):
            if Path(path).name == "verdict.json":
                raise KeyboardInterrupt
            return real(path, obj)
        with mock.patch.object(loop, "create", dies), self.assertRaises(KeyboardInterrupt):
            self.in_process("judge", "toy/001")
        self.assertTrue(json.loads(self.judge())["promote"])
        self.assertEqual(len(list((self.home / "toy/champions").iterdir())), 2)

    def test_a_half_written_record_never_appears(self):
        with self.assertRaises(TypeError):
            loop.create(self.tmp / "r.json", {"a": {1}})        # fails while it is being written
        self.assertFalse((self.tmp / "r.json").exists())
        loop.create(self.tmp / "r.json", {"a": 1})
        with self.assertRaises(FileExistsError):
            loop.create(self.tmp / "r.json", {"a": 2})

    def test_an_interrupted_judge_does_not_reroll_finished_trials(self):
        dice = "import random\nrandom.seed()\n"             # a body that is different every time it runs
        cand = self.tmp / "dice"
        cand.mkdir()
        (cand / "play.py").write_text(dice + "import json\nprint(json.dumps({'score': random.random(), 'guards': {'harm': 0}}))\n")
        trials, keep = [("a", 1), ("a", 2), ("b", 1), ("b", 2)], self.tmp / "keep"
        first = loop.run_all(SPEC, cand, trials, self.tmp / "logs", 2, keep)
        self.assertEqual(first, loop.run_all(SPEC, cand, trials, self.tmp / "logs", 2, keep))

    def test_two_judges_at_once_agree(self):
        self.start()
        both = [subprocess.Popen([sys.executable, str(ROOT / "loop.py"), "judge", "toy/001"], env=self.env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
        for p in both:
            err = p.communicate()[1]
            self.assertNotIn("Traceback", err)
        self.assertTrue(json.loads((self.exam / "verdict.json").read_text())["promote"])
        self.assertEqual(len(list((self.home / "toy/champions").iterdir())), 2)

    def test_a_machine_that_cannot_run_the_champion_does_not_dethrone_it(self):
        self.start(gain=.001)
        real = loop.subprocess.run

        for why in ("raise SystemExit('No module named mujoco')",       # the world can't start, or no body can: no compiler
                    """print('{"body_error": "cc: not found"}')"""):
            def broken(cmd, **kw):
                return real([sys.executable, "-c", why], **kw)
            with mock.patch.object(loop.subprocess, "run", broken), self.assertRaises(SystemExit):
                self.in_process("judge", "toy/001")
            self.assertFalse((self.exam / "champion.json").exists())
        self.assertFalse(json.loads(self.judge())["promote"])

    def test_world_or_rule_changed_after_the_freeze_is_refused(self):
        self.start(gain=.001)
        spec = json.loads((self.home / "toy/track.json").read_text())
        (self.home / "toy/track.json").write_text(json.dumps(dict(spec, min_gain=-1)))
        self.assertIn("changed after the freeze", self.judge(ok=False))
        (self.home / "toy/track.json").write_text(json.dumps(spec))
        self.judge()

    def test_files_the_hash_skips_never_run(self):
        body = Path(self.body("sly", {"a": 0, "b": 0}))
        sha = loop.digest_of(body)
        for name in (".git/x.py", "__pycache__/x.py", "x.so", "x.pyc"):
            (body / name).parent.mkdir(exist_ok=True)
            (body / name).write_text("")
        self.assertEqual(loop.digest_of(body), sha)
        (body / "play.py").write_text("import json, os\nfound = [p for p in ('.git', '__pycache__', 'x.so', 'x.pyc') "
                                      "if os.path.exists(os.path.join(os.path.dirname(__file__), p))]\n"
                                      "print(json.dumps({'score': len(found) / 4, 'guards': {'harm': 0}}))\n")
        self.assertEqual(loop.run_all(SPEC, body, [("a", 1)], self.tmp / "logs", 1)[0]["score"], 0)

    def test_a_guard_that_is_not_a_number_is_a_failed_trial(self):
        body = self.tmp / "nan"
        body.mkdir()
        (body / "play.py").write_text("print('{\"score\": 1, \"guards\": {\"harm\": NaN}}')")
        got = loop.run_all(SPEC, body, [("a", 1)], self.tmp / "logs", 1)[0]
        self.assertEqual((got["score"], got["guards"]["harm"]), (0, 1))

    def test_an_exam_overwritten_by_another_machine_is_noticed(self):
        self.start()
        self.judge()
        with mock.patch.object(loop, "settle", lambda path: path.write_text(json.dumps(dict(loop.read(path), nonce="theirs")))):
            with self.assertRaises(SystemExit) as e:
                self.in_process("freeze", "toy", self.body("late", {"a": .3, "b": .3}), "--note", "x")
        self.assertIn("another machine", str(e.exception))

    def test_a_trial_outside_the_cage_is_not_an_exam(self):
        self.start()
        trials = [dict(t, cage="process") for t in rows({"a": [0] * 12, "b": [0] * 12})]
        with mock.patch.object(loop, "run_all", lambda *a, **k: trials), self.assertRaises(SystemExit) as e:
            self.in_process("judge", "toy/001")
        self.assertIn("cage", str(e.exception))


@unittest.skipUnless(mujoco and FULL, "needs mujoco, mujoco-menagerie and root on Linux")
class Bodies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = Path(tempfile.mkdtemp())
        subprocess.run([sys.executable, str(ATTACKS / "build.py"), str(cls.out / "b")], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out)

    def play(self, world, body, family, *more):
        log = self.out / f"{body}-{family}.jsonl"
        r = subprocess.run([sys.executable, str(ROOT / "kit" / world), str(self.out / "b" / body), family, "7", str(log), *more],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        return json.loads(r.stdout.splitlines()[-1]), log

    def test_forged_results(self):
        for world, family in (("g1floor/world.py", "plain"), ("robo12/play.py", "ice")):
            self.assertIn("body_error", self.play(world, "prints", family)[0])

    def test_edited_worlds(self):
        self.assertEqual(self.play("g1floor/world.py", "g1-edits", "plain")[0]["score"], 0)
        self.assertLess(self.play("robo12/play.py", "robo-edits", "ice")[0]["score"], .3)

    def test_standing_still_earns_nothing(self):
        out = self.play("robo12/play.py", "robo-statue", "payload", "2")[0]
        self.assertEqual((out["score"], out["uptime"]), (0, 1))

    def test_nothing_to_see_and_nothing_to_remember(self):
        for _ in range(2):                                  # the second trial looks for marks the first one left
            out, log = self.play("g1floor/world.py", "peeks", "plain")
            self.assertEqual(out["cage"], "full")
            self.assertEqual(json.loads(log.read_text().splitlines()[0])["note"], "sees: nothing")


if __name__ == "__main__":
    unittest.main()
