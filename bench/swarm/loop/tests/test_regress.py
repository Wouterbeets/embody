import contextlib
import io
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import loop  # noqa: E402

RUN = ["{python}", "{body}/play.py", "{family}", "{seed}", "{log}"]
SPEC = {"about": "toy", "families": ["a", "b"], "trials_per_family": 12, "min_gain": 0.02, "family_loss": 0.03,
        "guards": {"harm": 0.1}, "ceilings": {"harm": 0.5}, "worst": {"harm": 1}, "timeout_s": 5, "run": RUN}
PLAY = """import json, random, sys
f, s, log = sys.argv[1:]
r = random.Random(f + s)
open(log, 'w').write('{}')
if CRASH == f: raise SystemExit('boom')
score = r.uniform(.6, .9) - LOSS.get(f, 0) - (r.random() < RARE.get(f, 0)) * .6
print(json.dumps({'score': max(0, score), 'guards': {'harm': HARM}}))
"""


class Regress(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir, self.home, loop.HOME = Path(self.tmp.name), loop.HOME, Path(self.tmp.name) / "state"
        self.old = self.body("old")
        (self.dir / "spec.json").write_text(json.dumps(SPEC))
        self.cli("init", "toy", self.dir / "spec.json", self.old)

    def tearDown(self):
        loop.HOME = self.home
        self.tmp.cleanup()

    def body(self, name, loss={}, rare={}, harm=0.0, crash="", cases=None):
        d = self.dir / name
        d.mkdir()
        (d / "play.py").write_text(f"# {name}\nLOSS, RARE, HARM, CRASH = {loss!r}, {rare!r}, {harm}, {crash!r}\n{PLAY}")
        if cases:
            (d / loop.CASES).write_text(json.dumps(cases))
        return d

    def cli(self, *args):
        out, code = io.StringIO(), 0
        with contextlib.redirect_stdout(out):
            try:
                loop.main([str(a) for a in args])
            except SystemExit as err:
                code = err.code
        return out.getvalue(), code

    def trials(self, who):
        return sorted((loop.HOME / "toy/regress").glob(f"{loop.digest_of(who)[:16]}*/*/[0-9]*.json"))

    def test_a_clean_patch_passes_with_few_trials(self):
        new = self.body("new")
        out, code = self.cli("regress", "toy", new)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("held     "), 2)
        self.assertIn("all identical", out)
        self.assertEqual(len(self.trials(new)), 2 * 6)

    def test_a_broken_case_is_named(self):
        out, code = self.cli("regress", "toy", self.body("new", loss={"b": .2}))
        self.assertEqual(code, 1)
        self.assertRegex(out, r"broken   b: .* 3 trials")
        self.assertRegex(out, r"held     a:")

    def test_a_rare_disaster_brings_more_trials(self):
        new = self.body("new", rare={"b": .35})
        out, code = self.cli("regress", "toy", new)
        self.assertEqual(code, 1, out)
        self.assertIn("worst on seed", out)

    def test_a_crash_is_the_patchs_fault(self):
        out, code = self.cli("regress", "toy", self.body("new", crash="a"))
        self.assertEqual(code, 1)
        self.assertRegex(out, r"broken   a: .*ERROR .*boom")

    def test_a_parent_that_fails_is_not_a_verdict_and_not_remembered(self):
        bad = self.body("bad", crash="a")
        _, code = self.cli("regress", "toy", self.body("new"), "--parent", bad)
        self.assertIn("the parent itself fails a", code)
        self.assertFalse([p for p in self.trials(bad) if p.parent.name == "a"])

    def test_an_earlier_fault_stays_a_case_even_if_the_patch_drops_it(self):
        case = {"hot": {"family": "warm", "run": RUN}}
        parent = self.body("parent", cases=case)
        out, code = self.cli("regress", "toy", self.body("new", loss={"warm": .3}), "--parent", parent)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"broken   hot:")

    def test_a_patch_adds_its_own_case_and_cant_change_an_old_one(self):
        out, _ = self.cli("regress", "toy", self.body("new", cases={"cold": {}}))
        self.assertIn("held     cold:", out)
        _, code = self.cli("regress", "toy", self.body("other", cases={"a": {"family": "easy"}}))
        self.assertIn("is not the one", code)

    def test_the_parent_plays_once_and_a_second_try_meets_new_trials(self):
        self.cli("regress", "toy", self.body("first", loss={"b": .2}))
        before = {p: p.stat().st_mtime_ns for p in self.trials(self.old)}
        second = self.body("second")
        out, code = self.cli("regress", "toy", second)
        self.assertEqual(code, 0)
        self.assertEqual({p: p.stat().st_mtime_ns for p in before}, before)
        self.assertRegex(out, r"held     b: .* 6 trials")

    def test_only_and_unknown_case(self):
        new = self.body("new")
        out, _ = self.cli("regress", "toy", new, "--only", "a")
        self.assertNotIn(" b:", out)
        self.assertIn("no such case", self.cli("regress", "toy", new, "--only", "x")[1])

    def test_a_ceiling_and_a_guard_are_reported(self):
        out, code = self.cli("regress", "toy", self.body("new", harm=0.6))
        self.assertEqual(code, 1)
        self.assertIn("harm rose by 0.600", out)
        self.assertIn("never above 0.5", out)

    def test_same_body_is_refused(self):
        self.assertIn("same as its parent", self.cli("regress", "toy", self.old)[1])

    def test_error_rates(self):
        """A steady loss of 0.1 hardly ever passes; zero-mean noise hardly ever counts as harm."""
        def play(one):
            got = []
            for n in loop.STAGES:
                got += [one() for _ in range(n - len(got))]
                if loop.check(got) != "not sure":
                    break
            return loop.check(got)
        r = random.Random(1)
        self.assertLess(sum(play(lambda: r.gauss(.1, .06)) == "held" for _ in range(500)) / 500, .02)
        self.assertLess(sum(play(lambda: r.gauss(0, .05)) == "broken" for _ in range(500)) / 500, .10)


if __name__ == "__main__":
    unittest.main()
