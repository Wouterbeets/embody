#!/usr/bin/env python3
"""Sweep a body's knobs in one process per core. sweep.py KIT/g1floor BODY FAMILIES FIRST_SEED N [name:knob=value,...]...

BODY is knobs/ with the champion's other files and ../candidate/loco_policy.py beside its controller. Prints score, falls and
paired gain against the first setting; --out FILE keeps every trial with its falls and its loss per command.
Shorter runs: --getup stops when commands start, --until S stops at S seconds, --short-floor starts commands after 3 s, not 7.
"""
import importlib.util
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

kit, body = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path[:0] = [str(kit), str(body)]
import world    # noqa: E402

spec = importlib.util.spec_from_file_location("controller", body / "controller.py")
ctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ctl)


class Fast(world.G1Floor):
    """The same world, tick for tick, without the Python overhead. --real runs the real one, to compare."""
    CAPS = np.r_[np.full(world.N_BODY, 250.), np.full(14, 25.)], np.r_[np.full(world.N_BODY, 40.), np.full(14, 5.)]

    def observe(self):
        d, m = self.d, self.m
        r = lambda v, n: [round(x, n) for x in v.tolist()]    # noqa: E731
        qw, qx, qy, qz = q = d.qpos[3:7].tolist()
        up, z = 1 - 2 * (qx * qx + qy * qy), float(d.qpos[2])
        return {"t": round(self.t * world.DT, 3), "tick": self.t, "goal": list(self.goal()),
                "body": {"pelvis_pos": r(d.qpos[:3], 4), "pelvis_quat": [round(x, 4) for x in q], "pelvis_vel": r(d.qvel[:3], 3),
                         "pelvis_angvel": r(d.qvel[3:6], 3), "upright": round(up, 4), "fallen": z < .45 or up < .45,
                         "foot_fn": [round(x, 1) for x in self._foot_forces()], "valid": True,
                         "l_hand": r(d.xpos[self.hands[0]], 4), "r_hand": r(d.xpos[self.hands[1]], 4),
                         "l_foot": r(d.xpos[self.feet[0]], 4), "r_foot": r(d.xpos[self.feet[1]], 4)},
                "motors": {"q": r(d.qpos[self.qa], 4), "dq": r(d.qvel[self.va], 3)}}

    def _foot_forces(self):
        d, fn, w = self.d, [0., 0.], np.zeros(6)
        if not hasattr(self, "lut"):
            self.lut = [self.feet.index(b) if b in self.feet else -1 for b in self.m.geom_bodyid.tolist()]
        for i, (a, b) in enumerate(d.contact.geom.tolist()):
            for k in {self.lut[a], self.lut[b]} - {-1}:
                world.mujoco.mj_contactForce(self.m, d, i, w)
                fn[k] += max(0., float(w[0]))
        return fn

    def step(self, cmd):
        d, c, wm = self.d, self.cmd, world
        c["q"] = np.minimum(np.maximum(np.array(cmd["q"], float), self.lo), self.hi)
        c["kp"], c["kd"] = (np.minimum(np.maximum(np.array(cmd[k], float), 0), cap) for k, cap in zip(("kp", "kd"), self.CAPS))
        c["tau"] = np.array(cmd["tau"], float)
        tau = c["kp"] * (c["q"] - d.qpos[self.qa]) - c["kd"] * d.qvel[self.va] + c["tau"]
        tau = np.minimum(np.maximum(tau, -self.tmax), self.tmax) * self.strength
        d.ctrl[self.aa] = tau
        d.xfrc_applied[self.torso, :2] = self.push if 0 <= self.t - self.push_at < 50 and self.push_at >= 0 else 0.
        goal = self.goal()
        wm.mujoco.mj_step(self.m, d)
        self.t += 1
        self._judge(goal, tau)
        return self.t < self.ticks


def kind(g):
    vx, vy, wz = g
    return "arc" if vx and wz else "turn" if wz else "side" if vy else "back" if vx < 0 else "forward" if vx else "stand"


def one(job):
    name, knobs, fam, seed = job
    w = WORLD(seed, fam, 15. + world.FLOOR_S)          # full length: the number of commands drawn moves the start pose
    w.ticks = min(w.ticks, int(round(LENGTH / world.DT)))
    c = ctl.Controller(w.spec(), **knobs)     # a body without knobs takes none
    segs, going, last, falls = [], True, 0., []
    down_ticks = 0
    while going:
        t, g, nf = w.t, w.goal(), w.falls
        going = w.step(c.act(w.observe()))
        down_ticks += c.down
        if w.falls > nf:
            falls.append((round(t * world.DT, 2), kind(g)))
        k = int((t * world.DT - world.FLOOR_S) // world.SEGMENT_S)
        if t * world.DT >= world.FLOOR_S:
            if k == len(segs):
                segs.append(dict(kind=kind(g), goal=g, early=0., late=0., v=np.zeros(3), n=0, down=0))
            s, x = segs[-1], (t * world.DT - world.FLOOR_S) % world.SEGMENT_S
            s["early" if x < 1 else "late"] += w.score_sum - last
            s["down"] += c.down
            if x >= 1 and not c.down:
                q, v = w.d.qpos[3:7], w.d.qvel
                yaw = math.atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
                s["v"] += (math.cos(yaw) * v[0] + math.sin(yaw) * v[1], math.cos(yaw) * v[1] - math.sin(yaw) * v[0], v[5])
                s["n"] += 1
        last = w.score_sum
    for s in segs:
        s["early"], s["late"], s["v"] = round(s["early"] / 500, 3), round(s["late"] / 1000, 3), [round(float(x), 3) for x in s["v"] / max(1, s["n"])]
    return dict(w.result(), name=name, family=fam, seed=seed, segs=segs, fell=falls, reflex=getattr(c, 'gsum', 0) / w.t, down_s=round(down_ticks * world.DT, 3))


WORLD, LENGTH = Fast, world.EPISODE_S
if "--real" in sys.argv:
    sys.argv.remove("--real")
    WORLD = world.G1Floor
if "--getup" in sys.argv:        # only the first 7 s: how long until it walks, and falls on the way
    sys.argv.remove("--getup")
    LENGTH = world.FLOOR_S + .002
if "--until" in sys.argv:
    i = sys.argv.index("--until")
    LENGTH = float(sys.argv[i + 1])
    del sys.argv[i:i + 2]

if "--short-floor" in sys.argv:  # commands start after 3 s instead of 7, for walking sweeps; not comparable with real scores
    sys.argv.remove("--short-floor")
    world.FLOOR_S, LENGTH = 3., 18.


def main():
    """FIRST_SEED may also be a list such as 11,15,40, with N = 1, to look at hard cases again."""
    fams, first, n = sys.argv[3].split(","), [int(x) for x in sys.argv[4].split(",")], int(sys.argv[5])
    sets = {}
    for a in sys.argv[6:] or ["base:"]:
        name, _, kv = a.partition(":")
        sets[name] = {k: float(v) for k, v in (x.split("=") for x in kv.split(",") if x)}
    jobs = [(name, kn, f, a + s) for a in first for s in range(n) for f in fams for name, kn in sets.items()]
    with Pool(4) as p:
        got = p.map(one, jobs, chunksize=1)
    ref = {(r["family"], r["seed"]): r for r in got if r["name"] == next(iter(sets))}
    for name in sets:
        mine = [r for r in got if r["name"] == name]
        d = np.array([r["score"] - ref[r["family"], r["seed"]]["score"] for r in mine])
        fam = " ".join(f"{f}={np.mean([r['score'] for r in mine if r['family'] == f]):.3f}({np.mean([r['score'] - ref[f, r['seed']]['score'] for r in mine if r['family'] == f]):+.3f})" for f in fams)
        print(f"{name:14s} {np.mean([r['score'] for r in mine]):.4f} {d.mean():+.4f}±{d.std() / max(1, len(d) - 1) ** .5:.4f} falls {sum(r['guards']['falls'] for r in mine)} down {np.mean([r['down_s'] for r in mine]):.2f}s effort {np.mean([r['guards']['effort'] for r in mine]):.4f} {fam}", flush=True)
    return got


if __name__ == "__main__":
    out = None
    if "--out" in sys.argv:
        i = sys.argv.index("--out")
        out = sys.argv[i + 1]
        del sys.argv[i:i + 2]
    got = main()
    if out:
        Path(out).write_text(json.dumps(got))
