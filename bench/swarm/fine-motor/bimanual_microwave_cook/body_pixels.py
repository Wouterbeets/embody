"""The same two-handed cook, playing from the benchmark's camera images.

The eyes place the microwave, table and door to a few millimetres, but the arm hides the hot dog for much of the job, and a hidden
hot dog is reported up to 40 cm out. So this body keeps its own belief about the food:
  lying still     the median of the looks taken since it was last touched
  in the pinch    wherever the hand is, which the joints give
  just let go     straight below where the hand opened, until three looks say otherwise
"""
import sys
from collections import deque
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parent))
from body import FLAT, Body as Told, X  # noqa: E402

HANG = np.array([.063, 0, .088])             # where the food sits in a closed pinch, hand axes


class Body(Told):
    def reset(self, obs, world):
        super().reset(obs, world)
        self.sights, self.shown, self.deaf, self.food, self.along = deque(maxlen=9), None, 0, None, np.array([0, 1., 0])
        self.angle, self.odd, self.last_angle = 0., False, None
        self.empty = 99                              # nothing in the hand at the start

    def in_box(self, p):
        i = p - self.box
        return -.2 < i[0] < .22 and -.17 < i[1] < .28 and i[2] > -.13

    def eye(self, obs):
        self.table = obs['table_z']
        told = obs['things']['hot_dog']
        super().eye(dict(obs, things=dict(obs['things'], hot_dog=(told[0], told[1]))) if self.food is None else
                    dict(obs, things=dict(obs['things'], hot_dog=(self.food, told[1])), hinges={'microjoint': -self.angle}))
        fresh = self.shown is None or not np.array_equal(told[0], self.shown)
        self.shown = told[0].copy()
        self.deaf = max(0, self.deaf - 1)

        # Door: nothing but a hand on it can move it, so one strange look on its own is a mistake.
        look = -obs['hinges']['microjoint']
        if look != self.last_angle:
            handled = (self.running or 'pull').startswith(('pull', 'shut'))
            strange = abs(look - self.angle) > .15 and not handled
            if not strange or self.odd:
                self.angle = look
            self.odd, self.last_angle = strange, look

        hand = obs['R']
        if self.food is not None and self.empty < 5:
            self.food = hand['pos'] + Rotation.from_quat(hand['quat'], scalar_first=True).apply(HANG)
            self.sights.clear()
            self.deaf, self.dropped = 22, False
        elif self.food is not None and not self.dropped:
            self.dropped = True
            floor = self.box[2] - .095 if self.in_box(self.food) else self.table + .031
            self.food = np.r_[self.food[:2], floor]
        if (self.running or '').startswith('pinch') and len(self.path) < 2:
            self.sights.clear()                      # the fingers are moving it
            self.deaf = 22
        shut_away = self.food is not None and self.in_box(self.food) and self.angle < .6
        if fresh and obs['seen']['hot_dog'] and not self.deaf and not shut_away:
            p = told[0]
            if self.in_box(p) or abs(p[2] - self.table - .031) < .03:
                a = Rotation.from_quat(told[1], scalar_first=True).apply(X)
                self.sights.append((p.copy(), a if a[1] > 0 else -a))
        if len(self.sights) >= (3 if self.food is not None and self.in_box(self.food) else 1):
            self.food = np.median([s[0] for s in self.sights], 0)
            a = np.mean([s[1] for s in self.sights], 0) * [1, 1, 0]
            self.along = a / np.linalg.norm(a)
        elif self.food is None:
            self.food = told[0].copy()
        self.inside = self.food - self.box

    dropped = True

    def sense(self, obs):
        return dict(super().sense(obs), sure=len(self.sights) >= 3)

    def propose(self, s):
        if s['door'] == 'wide' and s['food'] == 'loose' and not s['sure']:
            go = {'act': 'go', 'expect': {'sure': True}, 'within': 200, 'until': {'spent': True}}
            return {'look': dict(go, want=.9), 'look_again': dict(go, want=.6)}
        return super().propose(s)

    def start(self, name):
        if name.startswith('look'):                  # get the arm out of the picture
            p = self.home['R'][0] + (0 if name == 'look' else np.array([-.08, -.05, .05]))
            self.path, self.running = [('R', p, self.home['R'][1], FLAT, .6, 75)], name
            return
        super().start(name)
