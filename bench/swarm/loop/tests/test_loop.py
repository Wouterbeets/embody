import json
import os
import random
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import loop  # noqa: E402

SPEC = {"about": "toy", "families": ["a", "b"], "trials_per_family": 12, "min_gain": 0.02, "family_loss": 0.03,
        "guards": {"harm": 0.1}, "worst": {"harm": 1}, "timeout_s": 5,
        "run": ["{python}", "{body}/play.py", "{family}", "{seed}", "{log}"]}
PLAY = """import json, random, sys
f, s, log = sys.argv[1:]
r = random.Random(f + s)
score = min(1, max(0, .5 + r.gauss(0, .1) + GAIN[f]))
open(log, 'w').write(json.dumps({'result': score}) + '\\n')
print(json.dumps({'score': score, 'guards': {'harm': HARM}}))
"""


def rows(scores, harm=0.0):
    return [{"family": f, "seed": i, "score": s, "guards": {"harm": harm}} for f in "ab" for i, s in enumerate(scores[f])]


class Rule(unittest.TestCase):
    def setUp(self):
        r = random.Random(1)
        self.base = {f: [r.uniform(.3, .6) for _ in range(12)] for f in "ab"}

    def judge(self, up_a, up_b, harm=0.0, k=1):
        cand = {"a": [x + up_a for x in self.base["a"]], "b": [x + up_b for x in self.base["b"]]}
        return loop.decide(SPEC, rows(self.base), rows(cand, harm), k)

    def test_real_gain_passes(self):
        self.assertTrue(self.judge(.1, .1)["promote"])

    def test_same_body_fails(self):
        self.assertFalse(self.judge(0, 0)["promote"])

    def test_small_gain_fails(self):
        self.assertFalse(self.judge(.01, .01)["promote"])

    def test_one_family_may_not_pay_for_another(self):
        v = self.judge(.3, -.05)
        self.assertGreater(v["gain"], .1)
        self.assertFalse(v["promote"])

    def test_guard(self):
        self.assertFalse(self.judge(.1, .1, harm=.2)["promote"])

    def test_a_ceiling_does_not_move_with_the_champion(self):
        spec = dict(SPEC, ceilings={"harm": .15})
        better = {f: [x + .1 for x in self.base[f]] for f in "ab"}
        for start, end, ok in ((0, .09, True), (.09, .14, True), (.1, .18, False)):     # every step is within the guard's 0.1
            self.assertEqual(loop.decide(spec, rows(self.base, start), rows(better, end), 1)["promote"], ok)

    def test_replay_sees_a_rare_disaster(self):
        spec, n = dict(SPEC, min_gain=.01, guards={}), 75
        base = {f: [.9] * n for f in "ab"}
        cand = {f: [.92] * (n - 2) + [0, 0] for f in "ab"}      # better in 146 of 150 trials, and lost in 4
        short = [rows({f: x[f][:12] for f in "ab"}) for x in (base, cand)]
        self.assertTrue(loop.decide(spec, *short, 1)["promote"])
        self.assertFalse(loop.decide(spec, rows(base), rows(cand), None)["promote"])

    def test_small_losses_may_not_pile_up(self):
        step = {"by_family": {"a": .1, "b": -.02}, "guards": {"harm": {"harm": .06}}}
        self.assertEqual(loop.drift(SPEC, [], step), [])
        self.assertEqual(len(loop.drift(SPEC, [step], step)), 2)        # b by .04 of .03, harm by .12 of .1
        repaid = {"by_family": {"a": 0, "b": .05}, "guards": {"harm": {"harm": -.1}}}
        self.assertEqual(loop.drift(SPEC, [step, repaid], step), [])

    def test_missing_or_foreign_trials_are_refused(self):
        good = rows(self.base)
        for bad in (good[:-1], good + good[:1], [dict(t, seed=t["seed"] + 1) for t in good]):
            with self.assertRaises(ValueError):
                loop.decide(SPEC, good, bad, 1)

    def test_budget_never_exceeds_the_reign(self):
        self.assertLessEqual(sum(loop.exam_alpha(k) for k in range(1, 100000)), loop.REIGN_ALPHA)


class WholeLoop(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.env = dict(os.environ, LOOP_HOME=str(self.tmp / "home"))
        (self.tmp / "spec.json").write_text(json.dumps(SPEC))

    def body(self, name, gain, harm=0):
        d = self.tmp / name
        d.mkdir()
        (d / "play.py").write_text(f"GAIN = {gain}\nHARM = {harm}\n" + PLAY)
        return str(d)

    def cli(self, *args, ok=True):
        r = subprocess.run([sys.executable, str(ROOT / "loop.py"), *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def test_round(self):
        champ = self.body("champ", {"a": 0, "b": 0})
        self.cli("init", "toy", str(self.tmp / "spec.json"), champ, "--note", "start")
        self.cli("run", "toy", champ)
        self.assertIn("champion itself", self.cli("freeze", "toy", champ, "--note", "x", ok=False))

        worse = self.body("worse", {"a": .2, "b": -.2})
        self.cli("freeze", "toy", worse, "--note", "uneven")
        self.assertIn("judge 001 first", self.cli("freeze", "toy", self.body("w2", {"a": 1, "b": 1}), "--note", "x", ok=False))
        self.cli("judge", "toy/001")
        self.assertIn("already judged", self.cli("judge", "toy/001", ok=False))
        self.assertIn("already had its exam", self.cli("freeze", "toy", worse, "--note", "again", ok=False))

        better = self.body("better", {"a": .2, "b": .2})
        out = self.cli("freeze", "toy", better, "--note", "better")
        self.assertIn("exam 2 of reign 0", out)
        (Path(better) / "play.py").write_text("raise SystemExit(1)")        # later edits don't reach the sealed copy
        v = json.loads(self.cli("judge", "toy/002"))
        self.assertEqual((v["promote"], v["trials"], v["replay"]["trials"]), (True, 24, loop.REPLAY))
        first, again = (json.loads((self.tmp / "home/toy/exams/002" / p).read_text())["trials"] for p in ("exam.json", "replay/trials.json"))
        self.assertFalse({tuple(x) for x in first} & {tuple(x) for x in again})

        crash = self.tmp / "crash"
        crash.mkdir()
        (crash / "play.py").write_text("raise SystemExit(1)")
        self.assertIn("exam 1 of reign 1", self.cli("freeze", "toy", str(crash), "--note", "crash"))
        v = json.loads(self.cli("judge", "toy/003"))
        self.assertEqual((v["promote"], v["candidate"], v["trials"]), (False, 0, 24))     # crashes count as zeros

        exam = json.loads((self.tmp / "home/toy/exams/002/exam.json").read_text())
        self.assertTrue(all(s >= loop.DEV_LIMIT for _, s in exam["trials"]))
        self.assertEqual(len(list((self.tmp / "home/toy/exams/002/logs/candidate").iterdir())), 24)
        board = self.cli("board")
        for text in ("reign 1", "**promoted**", "uneven", "b got worse"):
            self.assertIn(text, board)

    def test_a_winner_that_fails_its_replay_is_rejected(self):
        self.cli("init", "toy", str(self.tmp / "spec.json"), self.body("c", {"a": 0, "b": 0}))
        d = Path(self.body("lucky", {"a": .3, "b": .3}))
        count = self.tmp / "count"                              # this toy can see how many trials it has had; a caged body can't
        count.mkdir()
        play = d / "play.py"
        play.write_text(play.read_text().replace("open(log", f"import os; open({str(count)!r} + '/' + f + s, 'w')\n"
                                                             f"if len(os.listdir({str(count)!r})) > 24: score = 0\nopen(log"))
        self.cli("freeze", "toy", str(d), "--note", "lucky")
        v = json.loads(self.cli("judge", "toy/001"))
        self.assertFalse(v["promote"])
        self.assertGreater(v["gain"], .2)
        self.assertTrue(all(x.startswith("replay: ") for x in v["against"]))
        self.assertEqual(len(list((self.tmp / "home/toy/champions").iterdir())), 1)
        self.assertIn("exam 2 of reign 0", self.cli("freeze", "toy", self.body("n", {"a": .1, "b": .1}), "--note", "next"))

    def test_the_judge_adds_up_earlier_promotions(self):
        (self.tmp / "spec.json").write_text(json.dumps(dict(SPEC, replay=200)))
        self.cli("init", "toy", str(self.tmp / "spec.json"), self.body("c", {"a": 0, "b": 0}))
        for i, (a, b, ok) in enumerate(((.15, -.02, True), (.3, -.04, False), (.3, 0, True)), 1):
            self.cli("freeze", "toy", self.body(f"n{i}", {"a": a, "b": b}), "--note", "step")
            v = json.loads(self.cli("judge", f"toy/{i:03d}"))
            self.assertEqual((v["promote"], v["replay"]["trials"]), (ok, 200), v["against"])
        v = json.loads((self.tmp / "home/toy/exams/002/verdict.json").read_text())
        self.assertEqual(len(v["against"]), 1)
        self.assertIn("b would be", v["against"][0])

    def test_tampering_after_freeze_is_caught(self):
        self.cli("init", "toy", str(self.tmp / "spec.json"), self.body("c", {"a": 0, "b": 0}))
        self.cli("freeze", "toy", self.body("n", {"a": 0, "b": .1}), "--note", "n")
        sha = json.loads((self.tmp / "home/toy/exams/001/exam.json").read_text())["candidate"]
        with (self.tmp / "home/toy/bodies" / sha[:16] / "play.py").open("a") as fh:
            fh.write("#")
        self.assertIn("changed after the freeze", self.cli("judge", "toy/001", ok=False))

    def test_lessons(self):
        card = self.tmp / "wide-stance.md"
        card.write_text("---\ntrack: toy\nclaim: Wide stance helps\nstatus: refuted\nevidence: exam 001\nbreaks: always\n---\nIt fell.\n")
        self.cli("lesson", str(card))
        self.assertIn("[refuted] Wide stance helps", self.cli("digest", "toy"))
        self.cli("lesson", str(card), ok=False)                             # never overwritten
        card.write_text("---\ntrack: toy\nclaim: x\nstatus: confirmed\n---\n")
        self.assertIn("evidence", self.cli("lesson", str(card), ok=False))


class Mindbox(unittest.TestCase):
    def test_letter_and_reply(self):
        run = Path(tempfile.mkdtemp())
        (run / "try").mkdir()
        box = str(ROOT / "kit/mindbox.py")
        mind = subprocess.Popen([sys.executable, box, "serve"], stdin=subprocess.PIPE, env=dict(os.environ, HH_WORK=str(run / "try")), text=True)
        mind.stdin.write("the bet failed")
        mind.stdin.close()
        got = subprocess.run([sys.executable, box, "wait", str(run), "10"], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0)
        self.assertIn("the bet failed", got.stdout)
        subprocess.run([sys.executable, box, "done", str(run)], check=True)
        self.assertEqual(mind.wait(10), 0)
        self.assertEqual(list((run / "try").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
