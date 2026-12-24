"""Ways to win an exam, or spoil a record, without being better. Every test here failed before Q07 or Q11, except the last kill test."""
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
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "kit")]
import cage  # noqa: E402
import loop  # noqa: E402
from test_loop import SPEC, WholeLoop as Toy, rows  # noqa: E402

try:
    import mujoco  # noqa: F401
except ImportError:
    mujoco = None
FULL = sys.platform == "linux" and os.geteuid() == 0
ATTACKS = [ROOT / "rounds" / q / "attacks/build.py" for q in ("Q07-attack-the-loop", "Q11-attack-again")]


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

    # ---- Q11 ----

    def fake(self, seen, then=lambda n: None):
        """Trials without processes: the candidate is better by 0.2. `then` runs after the n-th trial."""
        def trial(spec, body, family, seed, log):
            who = "candidate" if "'a': 0.2" in (body / "play.py").read_text() else "champion"
            seen.append((who, family, seed))
            then(len(seen))
            return {"score": .5 + .2 * (who == "candidate") + seed % 97 / 1000, "guards": {"harm": 0.}, "family": family, "seed": seed}
        return mock.patch.object(loop, "trial", trial)

    def test_an_edit_between_exam_and_replay_is_noticed(self):
        self.start()
        track, rule = self.home / "toy/track.json", (self.home / "toy/track.json").read_text()
        sealed = self.home / "toy/bodies" / json.loads((self.exam / "exam.json").read_text())["candidate"][:16] / "play.py"
        body = sealed.read_text()
        for path, new, whole in ((track, rule.replace("0.03", "0.9"), rule), (sealed, body + "#", body)):
            for n in (3, 30, 60):           # among the champion's trials, among the candidate's, in the replay
                with self.fake([], lambda k: k == n and self.edit(path, new)), mock.patch.object(loop, "REPLAY", 24):
                    with self.assertRaises(SystemExit) as e:
                        self.freeze_again()
                        self.in_process("judge", self.eid)
                self.assertIn("changed after the freeze", str(e.exception))
                path.write_text(whole)
                with self.fake([]), mock.patch.object(loop, "REPLAY", 24):
                    self.in_process("judge", self.eid)

    def edit(self, path, text):
        """Change a file in one step: trials on other threads must never read it half written."""
        new = path.with_name(path.name + ".new")
        new.write_text(text)
        os.replace(new, path)

    def freeze_again(self):
        """Give the same candidate another exam against the first champion."""
        shutil.rmtree(self.home / "toy/exams")
        for p in (self.home / "toy/champions").glob("00[1-9].json"):
            p.unlink()
        self.eid = "toy/001"
        self.in_process("freeze", "toy", str(self.tmp / "cand"), "--note", "n")

    def test_replay_trials_picked_by_hand_are_refused(self):
        self.start()
        loop.create(self.exam / "replay/trials.json", {"nonce": "x", "trials": [[f, s] for f in "ab" for s in range(75)]})
        with self.fake([]), self.assertRaises(SystemExit) as e:
            self.in_process("judge", "toy/001")
        self.assertIn("not the ones that were drawn", str(e.exception))

    def test_an_exam_is_not_finished_on_another_kind_of_machine(self):
        self.start()
        with self.fake([], lambda n: n == 30 and self.fail("killed")), self.assertRaises(AssertionError):
            self.in_process("judge", "toy/001")
        with self.fake([]), mock.patch.object(loop, "machine", lambda: "another", create=True), self.assertRaises(SystemExit) as e:
            self.in_process("judge", "toy/001")
        self.assertIn("another kind of processor", str(e.exception))
        with self.fake([]):
            self.in_process("judge", "toy/001")

    def test_trials_run_in_an_order_that_says_nothing(self):
        self.start()
        seen, trials = [], [(f, s) for f in "ab" for s in range(20)]
        with self.fake(seen):
            got = loop.run_all(SPEC, self.tmp / "cand", trials, self.tmp / "logs", 1)
        self.assertEqual([(t["family"], t["seed"]) for t in got], trials)
        self.assertNotEqual([x[1:] for x in seen], trials)

    def test_a_slow_trial_gets_a_second_chance_alone_and_then_counts(self):
        self.start()
        runs = []

        def trial(spec, body, family, seed, log):
            runs.append(seed)
            late = seed == 1 and runs.count(1) == 1 or seed == 2
            return dict({"score": 0.} if late else {"score": 1.}, guards={"harm": 0.}, family=family, seed=seed,
                        **({"error": "too slow: x", "body_error": True} if late else {}))
        with mock.patch.object(loop, "trial", trial):
            got = loop.run_all(SPEC, self.tmp / "cand", [("a", 1), ("a", 2), ("a", 3)], self.tmp / "logs", 2, self.tmp / "keep")
        self.assertEqual([t["score"] for t in got], [1, 0, 1])
        self.assertEqual(sorted(runs), [1, 1, 2, 2, 3])
        self.assertEqual(len(list((self.tmp / "keep").iterdir())), 3)

    def test_judge_killed_around_every_write_ends_the_same(self):
        self.start()
        real, steps = loop.create, 0
        with mock.patch.object(loop, "REPLAY", 8):
            self.freeze_again()
            for before in (True, False):
                fresh, seen = self.tmp / f"home-{before}", []
                shutil.copytree(self.home, fresh)
                with mock.patch.object(loop, "HOME", fresh), self.fake(seen):
                    for steps in range(1, 1000):        # every run gets a write or two further than the last one, then dies
                        done = []

                        def dies(path, obj):
                            if done and before:
                                raise KeyboardInterrupt
                            real(path, obj)
                            done.append(path)
                            if not before:
                                raise KeyboardInterrupt
                        try:
                            with mock.patch.object(loop, "create", dies):
                                loop.main(["judge", "toy/001", "--workers", "1"])
                        except (KeyboardInterrupt, SystemExit):
                            pass
                        if (fresh / "toy/exams/001/verdict.json").exists():
                            break
                self.assertGreater(steps, 30)           # 24 + 24 exam trials, 8 + 8 of the replay, and the records
                v = json.loads((fresh / "toy/exams/001/verdict.json").read_text())
                self.assertEqual((v["promote"], v["trials"], v["replay"]["trials"]), (True, 24, 8))
                self.assertAlmostEqual(v["gain"], .2)
                self.assertEqual(len(list((fresh / "toy/champions").iterdir())), 2)
                self.assertEqual(len(set(seen)), 64)
                if not before:
                    self.assertEqual(len(seen), 64)     # nothing that was written down is played again


@unittest.skipUnless(mujoco and FULL, "needs mujoco, mujoco-menagerie and root on Linux")
class Bodies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = Path(tempfile.mkdtemp())
        for build in ATTACKS:
            subprocess.run([sys.executable, str(build), str(cls.out / "b")], check=True)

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

    def test_no_reply_can_break_the_world(self):
        for world, family, body in (("robo12/play.py", "ice", "huge-number"), ("g1floor/world.py", "plain", "ragged"), ("g1floor/world.py", "plain", "word")):
            with self.subTest(body=body):
                self.assertGreater(self.play(world, body, family)[0]["guards"]["bad_cmds"], 1000)

    def test_skating_earns_nothing_and_walking_loses_nothing(self):
        body = ROOT / "rounds/Q11-attack-again/attacks/glider"
        shutil.copytree(body, self.out / "b/skater")
        shutil.copytree(ROOT / "rounds/Q02-walker-turns/candidate-merged", self.out / "b/walker")
        two, three = (self.play("robo12/play.py", "skater", "ice", v)[0] for v in "23")
        self.assertGreater(two["score"], .95)
        self.assertLess(three["score"], .05)
        self.assertGreater(three["guards"]["slide"], 1)
        two, three = (self.play("robo12/play.py", "walker", "ice", v)[0] for v in "23")
        self.assertLess(two["score"] - three["score"], .01)
        self.assertLess(three["guards"]["slide"], .5)

    def alone(self, body, asks=1):
        """A body in its cage without a world: its last note."""
        with cage.Body(self.out / "b" / body) as b:
            for _ in range(asks):
                b.act({})
            return b.note

    def test_nothing_is_remembered_in_the_kernel(self):
        for _ in range(2):
            self.assertEqual(self.alone("remembers"), "trials before this one: 0")

    def test_a_body_cannot_fill_the_disk_or_the_memory(self):
        self.assertLessEqual(len(self.alone("long-notes")), 2000)
        for body in ("long-errors", "eats-memory"):
            with self.subTest(body=body), self.assertRaises(cage.BodyError):
                self.alone(body, 100)

    def test_a_body_that_hangs_is_at_fault_itself(self):
        with mock.patch.object(cage, "PATIENCE", 2, create=True), self.assertRaises(cage.BodyError) as e:
            self.alone("hangs", 200)
        self.assertIn("too slow", str(e.exception))


if __name__ == "__main__":
    unittest.main()
