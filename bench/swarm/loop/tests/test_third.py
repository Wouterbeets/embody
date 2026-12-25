"""What a machine's failure may do to a verdict: nothing. Every test here fails on the loop as it was before Q32.

    python3 test_third.py      (about half a minute, no simulator)
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(os.environ.get("LOOP_ROOT") or next(p for p in Path(__file__).resolve().parents if (p / "loop.py").exists()))
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import loop  # noqa: E402
from test_attacks import Records as Toy  # noqa: E402
from test_loop import SPEC  # noqa: E402

DOWN = {"score": 0.0, "guards": {"harm": 1}, "error": "the machine stopped the visit (exit -9, memory kills 1)"}


def quiet(cls):
    """The toy's own tests are run elsewhere."""
    for name in dir(cls):
        if name.startswith("test_") and name not in vars(cls):
            setattr(cls, name, None)
    return cls


@quiet
class Machine(Toy):
    def world(self, fails, count=None, extra=None):
        """Both bodies as in the toy, except where fails(body, family, seed, n-th attempt) says what went wrong."""
        tries = {} if count is None else count

        def trial(spec, body, family, seed, log):
            who = "cand" if "'a': 0.2" in (Path(body) / "play.py").read_text() or '"a": 0.2' in (Path(body) / "play.py").read_text() else "champ"
            key = who, family, seed
            tries[key] = tries.get(key, 0) + 1
            bad = fails(who, family, seed, tries[key])
            good = {"score": .7 if who == "cand" else .5, "guards": {"harm": 0.0}, **(extra(who, family, seed, tries[key]) if extra else {})}
            return dict(bad or good, family=family, seed=seed, wall_s=0, log="x")
        return mock.patch.object(loop, "trial", trial)

    def verdict(self):
        return json.loads((self.exam / "verdict.json").read_text())

    def try_judge(self, runs=1):
        for _ in range(runs):
            try:
                self.in_process("judge", "toy/001", "--workers", "2")
            except SystemExit as err:
                self.said = str(err)
            if (self.exam / "verdict.json").exists():
                return True
        return False

    def test_a_machine_failure_is_no_zero_for_the_candidate(self):
        self.start()
        first = json.loads((self.exam / "exam.json").read_text())["trials"][0]
        with self.world(lambda who, f, s, n: DOWN if who == "cand" and [f, s] == first and n == 1 else None):
            self.assertTrue(self.try_judge(2))
        self.assertAlmostEqual(self.verdict()["candidate"], .7)
        self.assertFalse([t for t in json.loads((self.exam / "candidate.json").read_text()) if "error" in t])

    def test_a_machine_that_breaks_down_halfway_judges_nothing_and_loses_nothing(self):
        for who_plays, n in (("champ", 0), ("cand", 24)):       # champion trials that survive, and the list written when it breaks down later
            with self.subTest(who_plays):
                self.start()
                plays = []

                def fails(who, f, s, k):
                    plays.append(who)
                    return DOWN if who_plays in plays and len(plays) > 10 + n else None
                with self.world(fails):
                    self.assertFalse(self.try_judge())
                self.assertFalse((self.exam / "candidate.json").exists())
                kept = len(list((self.exam / "trials/champion").glob("*.json"))) + len(list((self.exam / "trials/candidate").glob("*.json")))
                self.assertGreaterEqual(kept, 9 + n)
                with self.world(lambda *a: None):
                    self.assertTrue(self.try_judge())
                self.assertAlmostEqual(self.verdict()["candidate"], .7)
                self.tearDown()
                self.setUp()

    def test_a_candidate_that_always_crashes_does_not_block_the_track(self):
        self.start()
        plays = []
        with self.world(lambda who, f, s, n: plays.append(who) or (DOWN if who == "cand" else None)):
            self.assertTrue(self.try_judge())
        self.assertEqual(self.verdict()["candidate"], 0)
        self.assertLess(plays.count("cand"), 24 + 11)           # and doesn't play every hopeless trial three times

    def test_a_body_that_always_kills_its_machine_in_one_trial_can_still_be_judged(self):
        """A hang in the kitchen ends as a timeout. A champion with one of those was immortal, a candidate blocked the track."""
        for who_fails in ("champ", "cand"):
            with self.subTest(who_fails):
                self.start()
                first = json.loads((self.exam / "exam.json").read_text())["trials"][0]
                with self.world(lambda who, f, s, n: DOWN if who == who_fails and [f, s] == first else None):
                    self.assertTrue(self.try_judge())
                name = {"champ": "champion", "cand": "candidate"}[who_fails]
                bad = [t for t in json.loads((self.exam / f"{name}.json").read_text()) if "error" in t]
                self.assertEqual([(t["score"], t["body_error"]) for t in bad], [(0, True)])
                self.tearDown()
                self.setUp()

    def test_a_machine_without_a_compiler_does_not_reject_the_candidate(self):
        """The champion was scored on another machine; here no body can start."""
        self.start()
        with self.world(lambda who, f, s, n: None), mock.patch.object(loop, "create_or_agree", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.in_process("judge", "toy/001")
        with self.world(lambda who, f, s, n: None):
            exam = json.loads((self.exam / "exam.json").read_text())
            loop.create(self.exam / "champion.json", [loop.read(self.exam / f"trials/champion/{f}-{s}.json") for f, s in exam["trials"]])
        blame = dict(DOWN, error="cc: not found", body_error=True)
        with self.world(lambda who, f, s, n: blame):
            self.assertFalse(self.try_judge())
        self.assertFalse((self.exam / "candidate.json").exists())
        with self.world(lambda who, f, s, n: None):
            self.assertTrue(self.try_judge())
        self.assertAlmostEqual(self.verdict()["candidate"], .7)

    def test_both_bodies_must_have_met_the_same_scene(self):
        """When a scene can't be built the kit takes the next one. If only one body's machine had that trouble, they played different worlds."""
        self.start()
        first = json.loads((self.exam / "exam.json").read_text())["trials"][0]
        with self.world(lambda *a: None, extra=lambda who, f, s, n: {"scene": 2 if who == "cand" and [f, s] == first and n == 1 else 1}):
            self.assertFalse(self.try_judge())
            self.assertTrue(self.try_judge())
        self.assertEqual({t["scene"] for who in ("champion", "candidate") for t in json.loads((self.exam / f"{who}.json").read_text())}, {1})

    def test_scores_that_another_machine_overwrote_are_the_ones_judged(self):
        """A network folder without hard links lets two machines both believe that they wrote a list."""
        self.start()

        def settle(path):
            if Path(path).name == "candidate.json" and "replay" not in str(path):
                rows = json.loads(Path(path).read_text())
                Path(path).write_text(json.dumps([dict(r, score=.6) for r in rows]))
        with self.world(lambda *a: None), mock.patch.object(loop, "settle", settle):
            self.assertTrue(self.try_judge())
        self.assertAlmostEqual(self.verdict()["candidate"], .6)

    def test_a_second_judge_does_not_count_the_same_promotion_twice(self):
        self.start()
        real, wrote = loop.drift, []

        def drift(spec, earlier, latest):
            wrote.append(len(earlier))
            return real(spec, earlier, latest)
        (self.exam / "verdict.json").unlink(missing_ok=True)
        with self.world(lambda *a: None):
            self.try_judge()
            v = (self.exam / "verdict.json").read_text()
            (self.exam / "verdict.json").unlink()
            score_both = loop.score_both

            def slower(*a):                 # the other judge finishes while this one is in its replay
                got = score_both(*a)
                if "replay" in str(a[4]):
                    (self.exam / "verdict.json").write_text(v)
                return got
            with mock.patch.object(loop, "score_both", slower), mock.patch.object(loop, "drift", drift):
                self.try_judge()
        self.assertEqual(wrote, [0])


del Toy


class Clock(unittest.TestCase):
    """The real trial(), with a stand-in for the kitchen's play.py."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)

    def play(self, code, timeout_s):
        (self.tmp / "play.py").write_text(code)
        return loop.trial(dict(SPEC, timeout_s=timeout_s), self.tmp, "a", 1, self.tmp / "log")

    def test_waiting_for_a_place_is_not_playing(self):
        got = self.play("""import json, os, time
flag = os.environ.get('LOOP_WAITING')
flag and open(flag, 'w').close()
time.sleep(3)
flag and os.remove(flag)
print(json.dumps({'score': .5, 'guards': {'harm': 0}}))
""", 2)
        self.assertEqual(got["score"], .5, got)

    def test_a_timeout_takes_the_simulator_along(self):
        pid = self.tmp / "pid"
        got = self.play(f"""import subprocess
p = subprocess.Popen(['sleep', '60'])
open({str(pid)!r}, 'w').write(str(p.pid))
p.wait()
""", 1)
        self.assertEqual(got["error"], "timeout")
        time.sleep(.3)
        self.assertFalse(alive(int(pid.read_text())))


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


class Kitchen(unittest.TestCase):
    """kit/kitchen/play.py with a stand-in for the simulator."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        (self.tmp / "sim/venv/bin").mkdir(parents=True)
        fake = self.tmp / "sim/venv/bin/python"
        fake.write_text(f"#!/bin/sh\necho $$ > {self.tmp}/pid\nexec sleep 60\n")
        fake.chmod(0o755)
        (self.tmp / "body").mkdir()
        self.env = dict(os.environ, SIM=str(self.tmp / "sim"), TMPDIR=str(self.tmp))

    def start(self):
        return subprocess.Popen([sys.executable, str(ROOT / "kit/kitchen/play.py"), str(self.tmp / "body"), "Easy", "1"], env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def wait_for(self, what, seconds=10):
        end = time.time() + seconds
        while not what() and time.time() < end:
            time.sleep(.05)
        self.assertTrue(what())

    def test_a_killed_judge_leaves_no_simulator_behind(self):
        judge = subprocess.Popen([sys.executable, "-c", f"import subprocess, sys; subprocess.run([sys.executable, {str(ROOT / 'kit/kitchen/play.py')!r}, "
                                  f"{str(self.tmp / 'body')!r}, 'Easy', '1'])"], env=self.env)
        pid = self.tmp / "pid"
        self.wait_for(lambda: pid.exists() and pid.read_text().strip())
        sim = int(pid.read_text())
        judge.send_signal(signal.SIGKILL)
        judge.wait()
        time.sleep(1)
        left = alive(sim)
        if left:
            os.kill(sim, signal.SIGKILL)
        self.assertFalse(left)

    def test_it_says_when_it_waits_for_a_place(self):
        import fcntl
        locks = [open(self.tmp / f"kitchen-slot-{i}", "w") for i in range(3)]
        for f in locks:
            fcntl.flock(f, fcntl.LOCK_EX)
        flag = self.tmp / "waiting"
        self.env["LOOP_WAITING"] = str(flag)
        p = self.start()
        try:
            self.wait_for(flag.exists, 5)
            for f in locks:
                f.close()
            self.wait_for(lambda: not flag.exists(), 5)
        finally:
            p.kill()
            p.communicate()
            if (self.tmp / "pid").exists():
                subprocess.run(["kill", "-9", (self.tmp / "pid").read_text().strip()], capture_output=True)


if __name__ == "__main__":
    unittest.main()
