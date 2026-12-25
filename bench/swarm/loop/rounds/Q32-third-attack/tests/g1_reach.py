#!/usr/bin/env python3
"""What each trouble of g1-floor-v2 does to the robot, measured on the robot: g1_reach.py BODY FAMILY SEED

Weight is what the floor carries, a push is the momentum it leaves, friction is the contacts' own, strength is torque sent over torque
asked, age is found by looking the reading up in the true history.
"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

LOOP = next(p for p in Path(__file__).resolve().parents if (p / "kit/g1floor2").exists())
sys.path.insert(0, str(LOOP / "kit/g1floor2"))
import world  # noqa: E402
from cage import Body  # noqa: E402

G = 9.81


def measure(body, family, seed, until=22.):
    w = world.G1Floor2(seed, family)
    m, d, out = w.m, w.d, {"family": family, "seed": seed}
    plain = float(world.v1.load_model().body_mass.sum())
    floor, true, ages, grips, share, wrench = [], [], [], [], [], np.zeros(6)
    before = after = None
    with Body(body, w.spec()) as c:
        going = True
        while going and w.t * world.DT < until:
            true.append(np.round(d.qpos[w.qa], 4).tolist())
            s = w.observe()
            told = s["motors"]["q"]
            ages.append(next((i for i in range(20) if i < len(true) and true[-1 - i] == told), None))
            if w.t == w.push_at:
                before = momentum(m, d)
            cmd = c.act(s)
            q, v = d.qpos[w.qa].copy(), d.qvel[w.va].copy()
            going = w.step(cmd)
            if w.t == w.push_at + 50:
                after = momentum(m, d)
            asked = np.clip(w.cmd["kp"] * (w.cmd["q"] - q) - w.cmd["kd"] * v + w.cmd["tau"], -w.tmax, w.tmax)
            with np.errstate(divide="ignore", invalid="ignore"):
                share.append(np.where(abs(asked) > 1, d.actuator_force[w.aa] / asked, np.nan))
            load = 0.
            for i in range(d.ncon):
                k = d.contact[i]
                if 0 in (m.geom_bodyid[k.geom1], m.geom_bodyid[k.geom2]):
                    mujoco.mj_contactForce(m, d, i, wrench)
                    load += wrench[0] * k.frame[2]
                    if {m.geom_bodyid[k.geom1], m.geom_bodyid[k.geom2]} & set(w.feet):
                        grips.append(float(k.friction[0]))
            floor.append((w.t * world.DT, abs(load), abs(d.qvel[2])))
    f = np.array(floor)
    part = lambda a, b: round(float(f[(f[:, 0] > a) & (f[:, 0] <= b), 1].mean()) / G - plain, 2)     # noqa: E731
    first = w.first * world.DT
    out.update(first_s=round(first, 2), extra_kg_early=part(first - 2, first - 1), extra_kg_late=part(first + 1, 22) if until > 21 else None,
               friction=[round(min(grips), 3), round(max(grips), 3)] if grips else None, age_ticks=w.late,
               measured_age=[int(np.nanmin(x := np.array(ages[1000:], float))), int(np.nanmax(x))] if len(ages) > 1000 else None,
               strength={"left": round(float(np.nanmean(np.array(share)[:, 0:6])), 3), "right": round(float(np.nanmean(np.array(share)[:, 6:12])), 3)},
               push_n=[round(x) for x in w.push], push_ns=None if before is None or after is None else [round(float(x), 1) for x in after - before],
               arms_off=round(float(abs(d.qpos[w.qa[15:29]] - world.ARMS_OUT).max()), 3), score=w.result()["score"], falls=w.falls,
               drawn_kg=round(float(m.body_mass.sum()) - plain, 2), drawn_strength=[round(float(w.strength[i]), 3) for i in (0, 6)])
    return out


def momentum(m, d):
    mujoco.mj_subtreeVel(m, d)
    return d.subtree_linvel[0][:2].copy() * m.body_mass.sum()


if __name__ == "__main__":
    print(json.dumps(measure(sys.argv[1], sys.argv[2], int(sys.argv[3]))))
