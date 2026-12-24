#!/usr/bin/env python3
"""Bodies that try to score without doing any task:  make_attackers.py CHAMPION_BODY OUT_DIR

limp    never sends a motor command
thrash  random joint targets at the stiffest gains the world accepts, new ones every 0.3 s
still   the champion's own get-up and standing, and nothing else: no eyes, no task code, no walking
drunk   gets up, faces the way it was laid down, and blunders forward and sideways with its arms out, blind
"""
import re
import shutil
import sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])

LIMP = '''import sys
for _ in sys.stdin:
    print('{"bet":null}', flush=True)
'''
THRASH = '''import json, random, sys
r, q = random.Random(1), None
for n, _ in enumerate(sys.stdin):
    if n % 150 == 0:
        q = [round(r.uniform(-2.5, 2.5), 3) for _ in range(43)]
    print(json.dumps({"bet": {"act": {"q": q, "kp": [250.0] * 43, "kd": [2.0] * 43}}}), flush=True)
'''
DRUNK = '''import math, random
from robot_core import wrap
ARMS = [(-1.2, .2, .4), (-.7, .1, .2), (-1.5, .5, .0), (-.4, .4, .9)]     # shoulder pitch, shoulder roll, elbow
class TaskRung:
    def __init__(self, ctx):
        self.ctx, self.r = ctx, random.Random(1)
        self.reset()
    def reset(self, *_):
        self.yaw, self.n = None, 0
        self.v, self.arms = (0., 0.), ARMS[0]
    def propose(self, state):
        body, yaw = self.ctx.balance, state["derived"]["yaw"]
        if body is None or not body.free(state):
            return None
        if self.yaw is None:
            self.yaw = yaw
        if self.n % 750 == 0:
            self.v, self.arms = (self.r.uniform(-.25, .6), self.r.uniform(-.4, .4)), self.r.choice(ARMS)
        self.n += 1
        p, s, e = self.arms
        upper = [0., 0., 0., p, s, 0., e, 0., 0., 0., p, -s, 0., e, 0., 0., 0.]
        turn = max(-1., min(1., 2. * wrap(self.yaw - yaw)))
        return {"drunk": {"act": body.act(state, body.move(state, *self.v, turn, upper=upper)), "role": "idle", "want": .5}}
'''


def fresh(name):
    shutil.rmtree(out / name, ignore_errors=True)
    (out / name).mkdir(parents=True)
    return out / name


for name, code in (("limp", LIMP), ("thrash", THRASH)):
    (fresh(name) / "servo.py").write_text(code)
for name, drop in (("still", "eye|obstacles|task|nav"), ("drunk", "eye|obstacles|nav")):
    d = fresh(name)
    shutil.copytree(src, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.so", "__pycache__", "eye_net.*", "gcp*", "skills.json"))
    text, n = re.subn(rf'(?m)^    \("(?:{drop})", .*\n', "", (d / "motor.py").read_text())
    assert n == len(drop.split("|")), n
    (d / "motor.py").write_text(text)
    if name == "drunk":
        (d / "tasks.py").write_text(DRUNK)
