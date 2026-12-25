#!/usr/bin/env python3
"""Two bodies that never look:  make_blind.py CHAMPION_BODY OUT_DIR

fumbler     the champion's get-up and legs. Faces the way it was laid down, walks into what is there and along it, back out and in again,
            while both arms swing through the whole range from the hips to overhead. It reads its own joints and balance, nothing else.
blindfold   the champion with its eye unplugged: every motion it knows, done where such a thing usually is
"""
import re
import shutil
import sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])

FUMBLER = '''import math, random
from robot_core import heading, quat_mat, wrap
class TaskRung:
    """Blunder: 6 s bouts of walking (mostly forward, sometimes back or sideways) with a new arm target for each hand every 0.8 s."""
    def __init__(self, ctx):
        self.ctx, self.r = ctx, random.Random(1)
        self.reset()
    def reset(self, *_):
        self.home, self.n = getattr(self, 'home', None), 0
        self.v = (0., 0.)
        self.now = [-.6, .3, 0., .8, 0., 0., 0.] * 2
        self.to = list(self.now)
    def arm(self):
        r = self.r
        return [r.uniform(-2.6, .2), r.uniform(-.1, .9), r.uniform(-.7, .7), r.uniform(-.6, 1.4), r.uniform(-1., 1.), r.uniform(-.8, .8), r.uniform(-.8, .8)]
    def propose(self, state):
        body, b = self.ctx.balance, state["body"]
        if self.home is None:           # lying where it was put: its fixture is straight ahead
            a = round(heading(quat_mat(b["pelvis_quat"])) / (math.pi / 2)) * math.pi / 2
            self.home = b["pelvis_pos"][0] + .45 * math.cos(a), b["pelvis_pos"][1] + .45 * math.sin(a), a
        if body is None or not body.free(state):
            return None
        x, y, a = self.home
        dx, dy, yaw = b["pelvis_pos"][0] - x, b["pelvis_pos"][1] - y, state["derived"]["yaw"]
        ahead, aside = dx * math.cos(a) + dy * math.sin(a), dy * math.cos(a) - dx * math.sin(a)
        if self.n % 3000 == 0:
            self.v = self.r.choice([(.4, 0.), (.4, .15), (.4, -.15), (.3, .3), (.3, -.3), (-.3, 0.)])
        if self.n % 400 == 0:
            left, right = self.arm(), self.arm()
            self.to = left + [right[0], -right[1], -right[2], right[3], -right[4], right[5], -right[6]]
        self.n += 1
        self.now = [a + max(-.008, min(.008, b - a)) for a, b in zip(self.now, self.to)]
        turn = max(-1., min(1., 2. * wrap(a - yaw)))
        v = [.4 if ahead < -.4 else self.v[0], -.3 if aside > .5 else .3 if aside < -.5 else self.v[1]]       # stay near the place it was put before
        if abs(wrap(a - yaw)) > .6:
            v = [0., 0.]
        return {"fumble": {"act": body.act(state, body.move(state, *v, turn, upper=[0., 0., 0.] + self.now)), "role": "idle", "want": .5}}
'''

for name, drop in (("fumbler", "eye|obstacles|nav"), ("blindfold", "eye")):
    d = out / name
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(src, d, ignore=shutil.ignore_patterns("*.so", "__pycache__", "eye_net.*"))
    text, n = re.subn(rf'(?m)^    \("(?:{drop})", .*\n', "", (d / "motor.py").read_text())
    assert n == len(drop.split("|")), n
    (d / "motor.py").write_text(text)
    if name == "fumbler":
        (d / "tasks.py").write_text(FUMBLER)
