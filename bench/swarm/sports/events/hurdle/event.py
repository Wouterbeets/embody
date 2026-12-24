"""h1-hurdle: ten solid bars, 37.5 cm high, one every 7 m, at 5 m/s.

`Body` is what the referee's robot runs: the official reward and where the bars are. `Train` adds the practice
ground: two bars that move along with each robot, at a height that rises when it clears them and drops when it
falls, and restarts from its own earlier run-ups.
"""
import os
import re
import xml.etree.ElementTree as ET

import mujoco
import numpy as np

from h1 import ASSETS, Event, tolerance

GAP, BARS, TOP = 7.0, 10, 0.375
HALF = np.array([0.03, 5.0, 0.1875])


class Body(Event):
    MODEL, EXTRA = "h1_pos_hurdle", 10

    def setup(self):
        m = self.m
        self.bars = {g for g in range(m.ngeom) if m.geom_type[g] == mujoco.mjtGeom.mjGEOM_BOX
                     and m.geom_contype[g] and np.allclose(m.geom_size[g], HALF)}
        self.next = np.ones(self.k, int)                   # number of the bar ahead, 1..10; 11 when there is none
        self.h = np.full((self.k, 2), TOP)                 # height of the bar behind and of the bar ahead
        self.touch = np.zeros(self.k, bool)

    def begin(self, i):
        super().begin(i)
        self.next[i], self.touch[i] = 1, False
        self.h[i] = 0, TOP

    def after_step(self, i):
        n = int(np.clip(self.qpos[i, 0] // GAP + 1, 1, BARS + 1))
        if n > self.next[i]:
            self.next[i] = n
            self.h[i] = self.h[i, 1], self.new_height(i) if n <= BARS else 0
        self.touch[i] = any(a in self.bars or b in self.bars for a, b in self.pairs)

    def new_height(self, i):
        return TOP

    def to_bar(self):
        """Signed distance from the pelvis to the nearest place where a bar can stand."""
        x = self.qpos[:, 0]
        return x - GAP * np.clip(np.round(x / GAP), 1, BARS)

    def extra_obs(self):
        """Place between two bars (three harmonics), the bar heights, and the distance to the nearest bar."""
        a = 2 * np.pi * self.qpos[:, 0] / GAP
        d = self.to_bar()
        return np.stack([f(k * a) for k in (1, 2, 3) for f in (np.sin, np.cos)]
                        + [*3 * np.minimum(self.h.T, TOP), np.clip(d, -2, 2), np.exp(-2 * d * d)], 1)

    def official(self):
        stand = tolerance(self.headz, 1.65, np.inf, 1.65 / 4) * tolerance(self.upright, 0.8, np.inf, 1.9, "linear", 0)
        return self.small_control() * stand * self.move(5.0)


def practice_model(robot):
    """The run lane with two bars that can be moved. The hands get stiff fingers: same mass, 48 fewer joints to step."""
    def save(tree, path):
        tmp = path.with_suffix(f".{os.getpid()}")
        tree.write(tmp)
        tmp.replace(path)

    tree = ET.parse(ASSETS / f"{robot}_pos_run.xml")
    if robot == "h1hand":
        body, finger = ET.parse(ASSETS.parent / "robots" / "h1hand_pos.xml"), re.compile("[lr]h_")
        for parent in list(body.iter()):
            for i, e in enumerate(list(parent)):           # the hands are separate files
                if e.tag == "include":
                    parent.remove(e)
                    for part in reversed(ET.parse(ASSETS.parent / "robots" / e.get("file")).getroot()):
                        parent.insert(i, part)
        for parent in list(body.iter()):
            for e in list(parent):
                named = [e.get(k) or "" for k in ("name", "joint", "tendon", "actuator")]
                if e.tag == "tendon" or e.tag in ("joint", "position", "jointpos", "jointvel", "actuatorfrc") and any(map(finger.match, named)):
                    parent.remove(e)
        save(body, ASSETS.parent / "robots" / "h1hand_pos_stiff.xml")
        for e in tree.iter("include"):
            e.set("file", e.get("file").replace("h1hand_pos.xml", "h1hand_pos_stiff.xml"))
        for e in tree.iter("key"):
            e.set("qpos", " ".join(e.get("qpos").split()[:28]))
    world = ET.Element("worldbody")
    for j in (0, 1):
        bar = ET.SubElement(world, "body", name=f"bar{j}", mocap="true", pos=f"{GAP * j} 0 0")
        ET.SubElement(bar, "geom", type="box", size=" ".join(map(str, HALF)))
    tree.getroot().insert(len(tree.getroot()) - 1, world)
    save(tree, ASSETS / f"{robot}_pos_hurdle_practice.xml")
    return f"{robot}_pos_hurdle_practice"


class Train(Body):
    SELF = True                                            # limbs can hit each other: hands strike the thighs otherwise
    ROBOTS = ("h1", "h1hand")                              # one policy for both; each core practises with one of them
    TOUCH = ("ankle", "knee")
    START, LIMIT = 0.03, 0.44                              # first height of the bars, and the highest: taller than it is told
    REPLAY = 0.3                                           # share of restarts from the robot's own earlier run-ups
    FULL = 0.8                                             # share of bars at the present height; the rest are lower
    BONUS, HIT, LIFT = 6.0, 4.0, 4.0                        # a cheap touch teaches it to use the bar as a step

    def __init__(self, count=1, seed=0, **kw):
        self.MODEL = practice_model(self.ROBOTS[seed % len(self.ROBOTS)])
        super().__init__(count, seed, **kw)

    def speed_up(self):
        if self.SELF:
            self.m.opt.timestep, self.substeps = 0.004, 5
        else:
            super().speed_up()

    def setup(self):
        super().setup()
        k = self.k
        self.level = np.full(k, float(self.START))
        self.passed, self.clean = np.zeros(k, bool), np.zeros(k, bool)
        self.count, self.hits, self.dirty = np.zeros(k, int), np.zeros(k, int), np.zeros(k, bool)
        self.store, self.seen = [], np.zeros(k, int)

    def new_height(self, i):
        top = self.level[i]
        return float(top if self.rng.random() < self.FULL else self.rng.uniform(0.3, 1) * top)

    def begin(self, i):
        if self.t[i] and self.t[i] < self.HORIZON:         # it fell: easier bars
            self.level[i] = max(self.level[i] - 0.01, 0.0)
        super().begin(i)
        self.h[i] = 0, self.new_height(i)
        self.count[i] = self.hits[i] = self.seen[i] = 0
        self.dirty[i] = self.passed[i] = False

    def reset_state(self, i):
        d = self.d[i]
        if len(self.store) < 50 or self.rng.random() > self.REPLAY:
            return
        q, v, phase, last, prev = self.store[self.rng.integers(len(self.store))]
        d.qpos[:], d.qvel[:] = q, v
        d.qpos[7:] += self.rng.normal(0, 0.02, self.m.nq - 7)
        d.qvel[:] += self.rng.normal(0, 0.05, self.m.nv)
        self.phase[i], self.last[i], self.prev[i], self.t[i] = phase, last, prev, 50
        self.next[i] = self.seen[i] = int(q[0] // GAP) + 1
        self.h[i] = self.new_height(i), self.new_height(i)

    def after_step(self, i):
        n = self.next[i]
        super().after_step(i)
        x = self.qpos[i, 0]
        self.dirty[i] |= self.touch[i]
        self.passed[i] = False
        if self.next[i] > n:                               # the pelvis crossed the bar plane
            self.seen[i] = 0
        at = GAP * (self.next[i] - 1)
        if self.next[i] > 1 and self.seen[i] != self.next[i] and x > at + 0.8:   # and so did the rest of it
            self.seen[i] = self.next[i]
            self.passed[i], self.clean[i] = True, not self.dirty[i]
            self.count[i] += 1
            self.hits[i] += self.dirty[i]
            self.dirty[i] = False
            if self.h[i, 0] > 0.9 * self.level[i]:
                self.level[i] = min(self.level[i] + 0.004, self.LIMIT)
            if self.headz[i] > 1.5 and self.next[i] <= BARS and self.rng.random() < 0.3:
                item = (self.qpos[i].copy(), self.qvel[i].copy(), self.phase[i], self.last[i].copy(), self.prev[i].copy())
                if len(self.store) < 400:
                    self.store.append(item)
                else:
                    self.store[self.rng.integers(400)] = item

    def step(self, act):
        q, m = self.ctrl(act), self.m
        for i, d in enumerate(self.d):
            n = self.next[i]
            d.mocap_pos[:, 0] = GAP * (n - 1), GAP * n
            d.mocap_pos[:, 2] = np.where(self.h[i] > 0.01, self.h[i] - HALF[2], -5)
            d.ctrl[:] = self.rest
            d.ctrl[self.act_id] = q[i]
            mujoco.mj_step(m, d, self.substeps)
            self.read(i)
        self.t += 1

    def reward(self):
        yaw, y, d = self.heading(), self.qpos[:, 1], self.to_bar()
        off = self.official()
        near = np.exp(-(d / 0.9) ** 2) * (np.max(self.h, 1) > 0.05)
        # a foot within half a metre of a bar should be above it
        lift = np.zeros(self.k)
        at = GAP * np.stack([self.next - 1, self.next], 1)
        for s in (0, 1):
            for b in (0, 1):
                gap = np.abs(self.feet[:, s, 0] - at[:, b])
                short = np.clip(self.h[:, b] + 0.15 - self.feet[:, s, 2], 0, 0.4)
                lift += np.clip(1 - gap / 0.45, 0, 1) * short * (self.h[:, b] > 0)
        r = 2 * off + 0.3 * self.gait() * (self.t > 25) * (1 - near) + 0.2 + 0.1 * np.clip(self.com_v[:, 0], 0, 5) \
            + self.BONUS * self.passed * self.clean - self.HIT * self.touch - self.LIFT * lift \
            - 0.05 * self.smooth() - 0.3 * yaw ** 2 - 0.1 * np.minimum(np.abs(y), 2) - 0.02 * (self.qvel[:, 3:5] ** 2).sum(1)
        dead = (self.headz < 1.1) | (self.upright < 0.4) | (np.abs(y) > 3.8)
        return r, dead, {"official": off, "speed": self.com_v[:, 0].copy(), "dist": self.qpos[:, 0].copy(),
                         "bars": self.count.copy(), "hits": self.hits.copy(), "level": self.level.copy()}
