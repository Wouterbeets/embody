#!/usr/bin/env python3
"""A flat floor for the 43-motor G1, so a body can be grown and scored on a CPU without a kitchen.

The robot is MuJoCo Menagerie's `g1_with_hands` with its position servos replaced by the same
torque-limited PD wire the kitchens use: 500 Hz, {"q","kp","kd","tau"} in, {"body","motors"} out,
the same joint order, the same gain caps. Physics is MuJoCo Menagerie's, not RoboCasa's.

    pip install mujoco mujoco-menagerie
"""
from __future__ import annotations

import json
import math
import random
import subprocess
import sys
from pathlib import Path

import mujoco
import numpy as np

DT, N, N_BODY = 0.002, 43, 29
FAMILIES = ("plain", "push", "payload", "slippery", "weak_leg")
EPISODE_S, FLOOR_S, SEGMENT_S = 22.0, 7.0, 3.0      # lie down, get up, then follow five commands
KP = [99., 99., 40., 99., 28.5, 28.5] * 2 + [40., 28.5, 28.5] + [14.25] * 5 + [16.8] * 2 + [14.25] * 5 + [16.8] * 2 + [1.5] * 14
KD = [6.3, 6.3, 2.6, 6.3, 1.8, 1.8] * 2 + [2.6, 1.8, 1.8] + [.9] * 5 + [1.07] * 2 + [.9] * 5 + [1.07] * 2 + [.15] * 14


def model_path():
    out = subprocess.run([sys.executable, "-m", "mujoco_menagerie", "path", "unitree_g1"],
                         capture_output=True, text=True, check=True).stdout
    return Path(out.strip().splitlines()[-1]) / "scene_with_hands.xml"


_XML = None


def load_model():
    global _XML
    if _XML is None:
        _XML = str(model_path())
    m = mujoco.MjModel.from_xml_path(_XML)
    m.opt.timestep = DT
    for i in range(m.nu):       # plain torque motors: ctrl is Nm, clipped to the actuator's own limit
        m.actuator_gainprm[i] = 0
        m.actuator_gainprm[i, 0] = 1
        m.actuator_biasprm[i] = 0
        m.actuator_ctrlrange[i] = m.actuator_forcerange[i]
    return m


class G1Floor:
    def __init__(self, seed, family="plain", episode_s=EPISODE_S):
        if family not in FAMILIES:
            raise ValueError(f"family must be one of {FAMILIES}")
        self.seed, self.family, self.ticks = seed, family, int(round(episode_s / DT))
        r = self.rng = random.Random(f"{family}:{seed}")
        self.m = m = load_model()
        self.d = mujoco.MjData(m)
        act = [m.actuator(i).name for i in range(m.nu)]
        joints = [m.joint(i).name for i in range(1, m.njnt)]
        body = [n for n in joints if "hand" not in n]
        order = body + [n for n in joints if n.startswith("left_hand")] + [n for n in joints if n.startswith("right_hand")]
        assert len(order) == N and len(body) == N_BODY
        self.names = order
        self.qa = np.array([m.joint(n).qposadr[0] for n in order])
        self.va = np.array([m.joint(n).dofadr[0] for n in order])
        self.aa = np.array([act.index(n) for n in order])
        self.lo, self.hi = m.jnt_range[[m.joint(n).id for n in order]].T
        self.tmax = m.actuator_forcerange[self.aa, 1].copy()
        self.pelvis, self.torso = m.body("pelvis").id, m.body("torso_link").id
        self.feet = [m.body(f"{s}_ankle_roll_link").id for s in ("left", "right")]
        self.hands = [m.body(f"{s}_wrist_yaw_link").id for s in ("left", "right")]
        # What is different today. The controller is never told.
        self.strength = np.ones(N)
        self.push_at, self.push = -1, (0., 0.)
        if family == "payload":
            k = r.uniform(4., 9.)
            m.body_mass[self.torso] += k
            m.body_inertia[self.torso] *= 1 + k / 12
        elif family == "slippery":
            m.geom_friction[:, 0] *= r.uniform(.3, .5)
        elif family == "weak_leg":
            leg = r.choice((0, 6))
            self.strength[leg:leg + 6] = r.uniform(.6, .8)
        elif family == "push":
            a, f = r.uniform(0, 2 * math.pi), r.uniform(140., 260.)
            self.push_at, self.push = int(r.uniform(10., 18.) / DT), (f * math.cos(a), f * math.sin(a))
        self.goals = [self._goal(r) for _ in range(int((episode_s - FLOOR_S) / SEGMENT_S + .999))]
        self.cmd = {k: np.zeros(N) for k in ("q", "kp", "kd", "tau")}
        self.t = self.up_ticks = self.falls = self.bad = 0
        self.score_sum, self.stood_at, self.was_up = 0., -1, False
        self.effort = 0.
        self._lie_down(r)

    @staticmethod
    def _goal(r):
        kind = r.choice(("stand", "forward", "back", "side", "turn", "arc"))
        return {"stand": (0., 0., 0.), "forward": (r.uniform(.3, .9), 0., 0.), "back": (-r.uniform(.2, .45), 0., 0.),
                "side": (0., r.choice((-1, 1)) * r.uniform(.15, .4), 0.), "turn": (0., 0., r.choice((-1, 1)) * r.uniform(.3, 1.)),
                "arc": (r.uniform(.3, .7), 0., r.choice((-1, 1)) * r.uniform(.2, .6))}[kind]

    def _lie_down(self, r):
        d = self.d
        roll, yaw = r.uniform(-math.pi, math.pi), r.uniform(-math.pi, math.pi)
        lie = np.zeros(4)
        for axis, angle in (((0, 1, 0), -math.pi / 2), ((0, 0, 1), roll), ((1, 0, 0), 0.)):
            q = np.zeros(4)
            mujoco.mju_axisAngle2Quat(q, np.array(axis, float), angle)
            lie = q if not lie.any() else self._mul(lie, q)
        turn = np.zeros(4)
        mujoco.mju_axisAngle2Quat(turn, np.array((0., 0., 1.)), yaw)
        d.qpos[:] = 0
        d.qpos[:3], d.qpos[3:7] = (0, 0, .35), self._mul(turn, lie)
        q = [r.uniform(-.25, .25) for _ in range(N_BODY)] + [0.] * 14
        d.qpos[self.qa] = np.clip(q, self.lo, self.hi)
        for _ in range(500):                              # settle limp, with a little joint damping
            d.ctrl[self.aa] = -1. * d.qvel[self.va]
            mujoco.mj_step(self.m, d)

    @staticmethod
    def _mul(a, b):
        out = np.zeros(4)
        mujoco.mju_mulQuat(out, a, b)
        return out

    def spec(self):
        return {"joints": [{"idx": i, "name": n, "q_min": float(self.lo[i]), "q_max": float(self.hi[i]), "q_init": 0.,
                            "max_tau": float(self.tmax[i]), "default_kp": KP[i], "default_kd": KD[i]}
                           for i, n in enumerate(self.names)]}

    def goal(self):
        """The command to follow now: (forward m/s, left m/s, turn rad/s) in the robot's own frame."""
        k = int((self.t * DT - FLOOR_S) // SEGMENT_S)
        return self.goals[k] if 0 <= k < len(self.goals) else (0., 0., 0.)

    def _foot_forces(self):
        fn, w = [0., 0.], np.zeros(6)
        for i in range(self.d.ncon):
            c = self.d.contact[i]
            pair = (self.m.geom_bodyid[c.geom1], self.m.geom_bodyid[c.geom2])
            for k, foot in enumerate(self.feet):
                if foot in pair:
                    mujoco.mj_contactForce(self.m, self.d, i, w)
                    fn[k] += max(0., float(w[0]))
        return fn

    def observe(self):
        d, r = self.d, lambda v, n: [round(float(x), n) for x in v]
        qw, qx, qy, qz = d.qpos[3:7]
        up = 1 - 2 * (qx * qx + qy * qy)
        z = float(d.qpos[2])
        return {"t": round(self.t * DT, 3), "tick": self.t, "goal": list(self.goal()),
                "body": {"pelvis_pos": r(d.qpos[:3], 4), "pelvis_quat": r(d.qpos[3:7], 4), "pelvis_vel": r(d.qvel[:3], 3),
                         "pelvis_angvel": r(d.qvel[3:6], 3), "upright": round(float(up), 4), "fallen": bool(z < .45 or up < .45),
                         "foot_fn": r(self._foot_forces(), 1), "valid": True,
                         "l_hand": r(d.xpos[self.hands[0]], 4), "r_hand": r(d.xpos[self.hands[1]], 4),
                         "l_foot": r(d.xpos[self.feet[0]], 4), "r_foot": r(d.xpos[self.feet[1]], 4)},
                "motors": {"q": r(d.qpos[self.qa], 4), "dq": r(d.qvel[self.va], 3), "tau": r(d.actuator_force[self.aa], 2)}}

    def step(self, cmd):
        """One 2 ms tick. A missing or malformed command leaves the previous one in force."""
        if isinstance(cmd, dict):
            for k, cap in (("q", None), ("kp", (250., 25.)), ("kd", (40., 5.)), ("tau", None)):
                v = cmd.get(k)
                if v is None:
                    continue
                v = np.asarray(v, float)
                if v.shape != (N,) or not np.isfinite(v).all():
                    self.bad += 1
                    continue
                if cap:
                    v = np.clip(v, 0, np.r_[np.full(N_BODY, cap[0]), np.full(14, cap[1])])
                self.cmd[k] = np.clip(v, self.lo, self.hi) if k == "q" else v
        d, c = self.d, self.cmd
        tau = c["kp"] * (c["q"] - d.qpos[self.qa]) - c["kd"] * d.qvel[self.va] + c["tau"]
        tau = np.clip(tau, -self.tmax, self.tmax) * self.strength
        d.ctrl[self.aa] = tau
        d.xfrc_applied[self.torso, :2] = self.push if 0 <= self.t - self.push_at < 50 and self.push_at >= 0 else 0.
        goal = self.goal()
        mujoco.mj_step(self.m, d)
        self.t += 1
        self._judge(goal, tau)
        return self.t < self.ticks

    def _judge(self, goal, tau):
        d = self.d
        w, x, y, z = d.qpos[3:7]
        up = 1 - 2 * (x * x + y * y)
        standing = d.qpos[2] > .6 and up > .85
        if standing:
            self.up_ticks += 1
            if self.stood_at < 0:
                self.stood_at = self.t
        if self.was_up and (d.qpos[2] < .45 or up < .45):
            self.falls += 1
            self.was_up = False
        elif standing:
            self.was_up = True
        self.effort += float(np.square(tau[:N_BODY] / self.tmax[:N_BODY]).mean())
        if self.t * DT <= FLOOR_S or not standing:
            return
        yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
        vx = math.cos(yaw) * d.qvel[0] + math.sin(yaw) * d.qvel[1]
        vy = math.cos(yaw) * d.qvel[1] - math.sin(yaw) * d.qvel[0]
        err = (vx - goal[0]) ** 2 + (vy - goal[1]) ** 2 + (.5 * (d.qvel[5] - goal[2])) ** 2
        self.score_sum += math.exp(-err / .09)

    def result(self):
        """score in 0..1: how well it followed commands once it should be up. Lying down earns nothing."""
        n = max(1, self.t - int(FLOOR_S / DT))
        return {"score": round(self.score_sum / n, 5),
                "guards": {"falls": self.falls, "effort": round(self.effort / max(1, self.t), 5),
                           "stand_s": round((self.stood_at if self.stood_at >= 0 else self.t) * DT, 3),
                           "bad_cmds": self.bad}}


def run(body_dir, family, seed, log=None, episode_s=EPISODE_S):
    """One episode of the body in `body_dir` (controller.py with Controller(spec).act(state) -> command)."""
    import importlib.util
    body_dir = Path(body_dir).resolve()
    sys.path.insert(0, str(body_dir))
    try:
        spec = importlib.util.spec_from_file_location("controller", body_dir / "controller.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        w = G1Floor(seed, family, episode_s)
        c = mod.Controller(w.spec())
        fh = open(log, "w") if log else None
        going = True
        while going:
            s = w.observe()
            cmd = c.act(s)
            if fh and w.t % 25 == 0:        # 20 Hz is enough to distil from
                note = getattr(c, "note", None)
                fh.write(json.dumps({"t": s["t"], "goal": s["goal"], "body": s["body"], "note": note}) + "\n")
            going = w.step(cmd)
        out = dict(w.result(), family=family, seed=seed)
        if fh:
            fh.write(json.dumps({"result": out}) + "\n")
            fh.close()
        return out
    finally:
        sys.path.remove(str(body_dir))


if __name__ == "__main__":
    a = sys.argv
    print(json.dumps(run(a[1], a[2], int(a[3]), a[4] if len(a) > 4 else None)))
