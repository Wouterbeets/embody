"""Bench only: what near.py says about things before the hand, against the truth.

    python bench_near.py [--n 200]
sight  a random hand pose 6 to 25 cm from a kitchen thing on a worktop, or from a handle bar on a door, or from a bare door
touch  a hand that closes on a fixed bar of 1 to 6 cm, or on nothing, with the factory finger gains
"""
import argparse
import json
import math
import os
import sys
from multiprocessing import Pool

import mujoco
import numpy as np

sys.path.insert(0, os.environ.get("SENSORS", "/mnt/project-files/swarm/sensors"))
import plain_kitchen as pk
from g1_senses import SenseCfg, SenseRig, body_id
import kin
import near as N

G = mujoco.mjtGeom


def scene(extra):
    s = mujoco.MjSpec.from_file(pk.g1_xml())
    while s.keys:
        s.keys[0].delete()
    while s.actuators:
        s.actuators[0].delete()
    s.body("waist_roll_link").pos, s.body("torso_link").pos = [-0.0039635, 0, 0.035], [0, 0, 0.019]
    s.worldbody.add_camera(name="spare", pos=[0, -3, 1.5])
    s.worldbody.add_light(pos=[0.5, -1.8, 2.4], dir=[0, 0.3, -1])
    s.visual.global_.offwidth, s.visual.global_.offheight = 960, 480
    extra(s)
    return s


def sight(job):
    kind, first, count = job
    r = np.random.default_rng([first, {"thing": 1, "bar": 2, "bare": 3}[kind]])
    names = list(pk.THINGS)
    rows = []

    def add(s):
        s.worldbody.add_body(name="slab", mocap=True).add_geom(name="slab", type=G.mjGEOM_BOX, size=[0.6, 0.6, 0.02], pos=[0, 0, -0.02], rgba=[.7, .7, .65, 1])
        for n, (geoms, _, half) in pk.THINGS.items():
            b = s.worldbody.add_body(name=n, mocap=True, pos=[0, 9, 0])
            for t, size, p, q in geoms:
                b.add_geom(type=t, size=list(size), pos=list(p), quat=list(q or (1, 0, 0, 0)), rgba=[.8, .3, .2, 1])
        b = s.worldbody.add_body(name="bar", mocap=True, pos=[0, 9, 0])
        b.add_geom(name="bar", type=G.mjGEOM_CAPSULE, size=[0.006, 0.06, 0], quat=[0.7071, 0, 0.7071, 0], rgba=[.8, .8, .8, 1])
    m = scene(add).compile()
    d = mujoco.MjData(m)
    d.qpos[2] = 0.76
    qa = np.array([m.joint(n).qposadr[0] for n in pk.joint_names()])
    rig = SenseRig(m, d, ("wrist",), first)
    moc = lambda n: m.body_mocapid[m.body(n).id]
    bar = m.geom("bar").id
    for k in range(count):
        side = "lr"[k % 2]
        sg = 1 if side == "l" else -1
        q = np.zeros(43)
        a = 15 if side == "l" else 22
        q[a:a + 7] = [r.uniform(-0.9, -0.2), sg * r.uniform(0.1, 0.4), sg * r.uniform(-0.3, 0.3), r.uniform(0.2, 1.0), r.uniform(-0.4, 0.4), r.uniform(-0.3, 0.3), r.uniform(-0.3, 0.3)]
        d.qpos[qa] = q
        d.mocap_pos[:] = (0, 9, 0)
        mujoco.mj_kinematics(m, d)
        w = body_id(m, ("left" if side == "l" else "right") + "_wrist_yaw_link")
        R, p = d.xmat[w].reshape(3, 3).copy(), d.xpos[w].copy()
        pinch = N.PINCH[side]
        truth = None
        if kind == "thing":                                # the worktop lies below the hand; the hand comes in level or up to 35 degrees nose down
            n = names[(first + k) % len(names)]
            half = pk.THINGS[n][2]
            up = np.array([math.sin(r.uniform(0, 0.6)), 0, 0])
            up = np.array([-up[0], 0, math.sqrt(1 - up[0] ** 2)])
            yaw = r.uniform(-math.pi, math.pi)
            off = r.uniform(0.02, 0.16)
            c = pinch + np.array([off, r.uniform(-0.04, 0.04), 0]) + up * r.uniform(-0.06, 0.02)
            S = frame(up, yaw)
            top = c - up * half
            put(d, moc(n), R @ c + p, R @ S)
            put(d, moc("slab"), R @ (top + 0.0 * up) + p, R @ S)
            truth = {"mid": c, "normal": up, "gap": float(up @ (pinch - top)), "name": n, "high": 2 * half}
        else:                                              # a door ahead of the fingers, up to 30 degrees askew
            up = np.array([-1.0, r.uniform(-0.5, 0.5), r.uniform(-0.5, 0.5)])
            up /= np.linalg.norm(up)
            S = frame(up, r.uniform(-math.pi, math.pi))
            c = pinch + np.array([r.uniform(0.03, 0.18), r.uniform(-0.03, 0.03), r.uniform(-0.03, 0.03)])
            stand = r.uniform(0.025, 0.05)
            door = c - up * stand
            put(d, moc("slab"), R @ door + p, R @ S)
            truth = {"normal": up, "gap": float(up @ (pinch - door)), "name": kind}
            if kind == "bar":
                m.geom_size[bar][:2] = r.uniform(0.004, 0.009), r.uniform(0.05, 0.09)
                put(d, moc("bar"), R @ c + p, R @ S)
                truth.update(mid=c, long=S[:, 0], wide=2 * m.geom_size[bar][0])
        mujoco.mj_kinematics(m, d)
        mujoco.mj_camlight(m, d)
        z = rig.wrist.shoot(d, side)[1] * 1e-4
        # could the camera see its middle at all?
        v = N.see(z, q, side)
        row = {"kind": kind, "name": truth["name"], "seen": v["seen"], "wall": v["wall"] is not None, "thing": v["thing"] is not None}
        if v["wall"]:
            row["tilt"] = math.degrees(math.acos(min(1, float(v["wall"]["normal"] @ truth["normal"]))))
            row["gap_mm"] = abs(v["wall"]["gap"] - truth["gap"]) * 1000
        if "mid" in truth:
            Rc, pc = N.CAMERA[side]
            e = Rc.T @ (truth["mid"] - pc)
            row["in_view"] = bool(e[2] < -0.07 and abs(e[0] / e[2]) * N.F < 100 and abs(e[1] / e[2]) * N.F < 55)
            if v["thing"]:
                row["off_mm"] = float(np.linalg.norm(v["thing"]["mid"] - truth["mid"]) * 1000)
                row["cut"], row["bar"] = v["thing"]["cut"], v["thing"]["bar"]
                if "long" in truth:
                    e = v["thing"]["mid"] - truth["mid"]           # along the bar its middle means little; across it, everything
                    row["across_mm"] = float(np.linalg.norm(e - (e @ truth["long"]) * truth["long"]) * 1000)
                    row["_e"] = [float(e @ truth["normal"]) * 1000]
                    row["turn"] = math.degrees(math.acos(min(1, abs(float(v["thing"]["long"] @ truth["long"])))))
                else:
                    row["high_mm"] = abs((v["thing"]["size"][2] or 0) - truth["high"]) * 1000
        rows.append(row)
    rig.close()
    return rows


def frame(up, yaw):
    a = np.cross(up, (0, 1.0, 0) if abs(up[1]) < 0.9 else (1.0, 0, 0))
    a /= np.linalg.norm(a)
    b = np.cross(up, a)
    x = math.cos(yaw) * a + math.sin(yaw) * b
    return np.stack([x, np.cross(up, x), up], 1)


def put(d, k, p, R):
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, R.ravel())
    d.mocap_pos[k], d.mocap_quat[k] = p, q


def grip(job):
    seed, full = job
    r = np.random.default_rng([seed, 9])
    wide = r.uniform(0.010, 0.060) if full else 0.0
    side = "lr"[seed % 2]
    sg = 1 if side == "l" else -1

    def add(s):
        next(j for j in s.joints if j.type == mujoco.mjtJoint.mjJNT_FREE).delete()
        if full:
            s.worldbody.add_body(name="held", mocap=True).add_geom(name="held", type=G.mjGEOM_CAPSULE, size=[wide / 2, 0.08, 0], friction=[1, .005, .0001])
        for i, n in enumerate(pk.joint_names()):
            j = s.joint(n)
            j.armature, j.frictionloss, j.damping = (pk.KP[i] / 3947.84, 0.1, 0.05) if i < 29 else (0.0008, 0.01, 0.02)
            s.add_actuator(name=n, target=n, trntype=mujoco.mjtTrn.mjTRN_JOINT, forcelimited=1, forcerange=[-pk.EFFORT[i], pk.EFFORT[i]])
    s = scene(add)
    s.option.timestep = 0.002
    m = s.compile()
    d = mujoco.MjData(m)
    J = [m.joint(n) for n in pk.joint_names()]
    qa, va = np.array([j.qposadr[0] for j in J]), np.array([j.dofadr[0] for j in J])
    kp, kd, cap = np.array(pk.KP) * np.r_[np.full(29, 5.0), np.ones(14)], np.array(pk.KD) * np.r_[np.full(29, 3.0), np.ones(14)], np.array(pk.EFFORT)
    hand = 29 if side == "l" else 36
    shut = np.array([0.0, 0.7, 0.9, -1.2, -1.4, -1.2, -1.4]) * sg       # thumb and fingers towards the palm
    shut[0] = 0.0
    lo, hi = np.array([j.range[0] for j in J]), np.array([j.range[1] for j in J])
    want = np.zeros(43)
    want[15], want[22], want[18], want[25] = -0.5, -0.5, 0.6, 0.6
    d.qpos[qa] = want
    mujoco.mj_forward(m, d)
    w = body_id(m, ("left" if side == "l" else "right") + "_wrist_yaw_link")
    R, p = d.xmat[w].reshape(3, 3), d.xpos[w]
    if full:                                               # along the palm's z: the way a hand holds a bar
        c = np.array([0.135 + r.uniform(-0.01, 0.01), -sg * (0.030 + wide / 2), 0.0])
        put(d, 0, p + R @ c, R.copy())
    rig = SenseRig(m, d, ("tactile",), seed)
    eye, blind = N.Near(), N.Near()
    goal = np.clip(shut, lo[hand:hand + 7] + 0.03, hi[hand:hand + 7] - 0.03)
    first = None
    for t in range(1, 1001):
        want[hand:hand + 7] = goal * min(1.0, t / 300)
        grav = d.qfrc_bias[va]
        d.ctrl[:] = np.clip(kp * (want - d.qpos[qa]) - kd * d.qvel[va] + np.r_[grav[:29], np.zeros(14)], -cap, cap)
        mujoco.mj_step(m, d)
        q = d.qpos[qa].round(4)
        st = {"tick": t, "motors": {"q": q}, "applied": {"q": want.copy()}, "senses": rig.step(t)}
        eye.tick(st)
        blind.tick({**st, "senses": {}})
        if first is None and eye.touch(side)["any"]:
            first = t
    a, b = eye.touch(side), blind.touch(side)
    push = 0.0
    f = np.zeros(6)
    for i in range(d.ncon):
        g = d.contact[i]
        if full and m.geom("held").id in (g.geom1, g.geom2):
            mujoco.mj_contactForce(m, d, i, f)
            push += f[0]
    return {"seed": seed, "full": full, "wide": wide, "push": push, "any": bool(a["any"]), "grip": bool(a["grip"]), "hook": bool(a["hook"] or a["grip"]), "blind": bool(b["grip"]), "force": a["force"], "parts": a["parts"], "short": blind.short[side]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--from", dest="first", type=int, default=100, help="0 is the set it was tuned on")
    ap.add_argument("--out")
    a = ap.parse_args()
    jobs = [(k, a.first + 1000 * i, a.n // 4) for k in ("thing", "bar", "bare") for i in range(4)]
    with Pool(4) as pool:
        rows = [x for part in pool.map(sight, jobs, chunksize=1) for x in part]
        hold = pool.map(grip, [(a.first + i, i % 3 != 2) for i in range(60)], chunksize=2)
    pc = lambda v, p: float(np.percentile(v, p)) if len(v) else math.nan
    for kind in ("thing", "bar", "bare"):
        k = [x for x in rows if x["kind"] == kind]
        print(f"{kind}: {len(k)} pictures, surface found {np.mean([x['wall'] for x in k]):.0%}, tilt median {pc([x['tilt'] for x in k if x['wall']], 50):.1f} p90 {pc([x['tilt'] for x in k if x['wall']], 90):.1f} deg, "
              f"gap median {pc([x['gap_mm'] for x in k if x['wall']], 50):.1f} p90 {pc([x['gap_mm'] for x in k if x['wall']], 90):.1f} mm, something reported {np.mean([x['thing'] for x in k]):.0%}")
        v = [x for x in k if x.get("in_view")]
        if v:
            g = [x for x in v if x["thing"]]
            print(f"   middle in view {len(v)}: found {len(g) / len(v):.0%}, middle off by median {pc([x['off_mm'] for x in g], 50):.1f} p90 {pc([x['off_mm'] for x in g], 90):.1f} mm; called a bar {np.mean([x['bar'] for x in g]):.0%}"
                  + (f", direction off median {pc([x['turn'] for x in g], 50):.1f} p90 {pc([x['turn'] for x in g], 90):.1f} deg, middle off across the bar median {pc([x['across_mm'] for x in g], 50):.1f} p90 {pc([x['across_mm'] for x in g], 90):.1f} mm" if kind == "bar" else ""))
            u = [x["off_mm"] for x in g if not x["cut"]]
            print(f"   wholly inside the picture {len(u)}: median {pc(u, 50):.1f} p90 {pc(u, 90):.1f} mm")
            if kind == "thing":
                for n in pk.THINGS:
                    e = [x["off_mm"] for x in g if x["name"] == n]
                    print(f"      {n:8s} {len(e):3d}  median {pc(e, 50):5.1f}  p90 {pc(e, 90):5.1f}")
    h, e = [x for x in hold if x["full"] and x["push"] > 1], [x for x in hold if not x["full"]]
    print(f"grip: {len(h)} on a bar (push {pc([x['push'] for x in h], 50):.1f} N median), cells say grip {np.mean([x['grip'] for x in h]):.0%}, grip or hook {np.mean([x['hook'] for x in h]):.0%}, any touch {np.mean([x['any'] for x in h]):.0%}, joints alone {np.mean([x['blind'] for x in h]):.0%}; "
          f"{len(e)} empty: cells {np.mean([x['hook'] for x in e]):.0%}, joints {np.mean([x['blind'] for x in e]):.0%}; never touched the bar {sum(x['full'] for x in hold) - len(h)}")
    if a.out:
        json.dump({"sight": rows, "grip": hold}, open(a.out, "w"), default=float)
