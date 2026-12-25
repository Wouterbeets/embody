"""Three judges on one exam, killed at random, on a machine that fails one trial in twelve: storm.py LOOP_DIR [ROUNDS]
Every verdict must be the undisturbed one, to the last digit."""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LOOP, rounds = Path(sys.argv[1]) / "loop.py", int(sys.argv[2]) if len(sys.argv) > 2 else 8
PLAY = """import json, os, random, sys, time
f, s = sys.argv[1:3]
time.sleep(random.uniform(.02, .1))
if os.environ.get('STORM') and random.random() < 1 / 12:
    os.kill(os.getpid(), 9) if random.random() < .5 else sys.exit('the machine stopped the visit')
r = random.Random(f + s)
print(json.dumps({'score': min(1, max(0, .5 + r.gauss(0, .1) + GAIN)), 'guards': {'harm': 0}, 'scene': int(s) % 97}))
"""
SPEC = {"about": "storm", "families": ["a", "b"], "trials_per_family": 20, "min_gain": .02, "family_loss": .03, "guards": {"harm": .1}, "worst": {"harm": 1},
        "timeout_s": 20, "replay": 40, "run": ["{python}", "{body}/play.py", "{family}", "{seed}"]}


def cli(home, *a, storm=""):
    return subprocess.Popen([sys.executable, str(LOOP), *a], env=dict(os.environ, LOOP_HOME=str(home), STORM=storm), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def finish(home):
    p = cli(home, "judge", "t/001", "--workers", "4")
    out, err = p.communicate()
    return p.returncode, err


def facts(home):
    v = json.loads((home / "t/exams/001/verdict.json").read_text())
    return v["promote"], v["champion"], v["candidate"], len(list((home / "t/champions").iterdir()))


def storm(n, start):
    home, rng, kills, tries = start.parent / f"storm{n}", random.Random(n), 0, 0
    shutil.copytree(start, home)
    verdict, end = home / "t/exams/001/verdict.json", time.time() + 100
    judges = []
    while not verdict.exists() and time.time() < end:
        judges = [p for p in judges if p.poll() is None]
        while len(judges) < 3:
            judges.append(cli(home, "judge", "t/001", "--workers", "2", storm="1"))
            tries += 1
        time.sleep(rng.uniform(.3, 2.5))
        if rng.random() < .5:
            rng.choice(judges).kill()
            kills += 1
    for p in judges:
        p.kill()
    return n, kills, tries, facts(home) if verdict.exists() else None


tmp = Path(tempfile.mkdtemp())
for name, gain in (("king", 0), ("cand", .1)):
    (tmp / name).mkdir()
    (tmp / name / "play.py").write_text(PLAY.replace("GAIN", str(gain)))
(tmp / "spec.json").write_text(json.dumps(SPEC))
home = tmp / "home"
for a in (("init", "t", str(tmp / "spec.json"), str(tmp / "king")), ("freeze", "t", str(tmp / "cand"), "--note", "x")):
    assert cli(home, *a).wait() == 0
start = tmp / "start"
shutil.copytree(home, start)
assert finish(home)[0] == 0
nonce = json.loads((home / "t/exams/001/exam.json").read_text())["nonce"]
want, bad = facts(home), 0
with ThreadPoolExecutor(2) as ex:
    for n, kills, tries, got in ex.map(lambda n: storm(n, start), range(rounds)):
        ok = got == want
        bad += not ok
        print(f"storm {n}: {kills} kills, {tries} judges started, {'same verdict' if ok else f'DIFFERENT: {got}, not {want}'}", flush=True)
shutil.rmtree(tmp)
print("differs in", bad, "of", rounds)
