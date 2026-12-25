"""A kitchen task frozen by export_scene.py, stepped with plain MuJoCo: same physics, motors, state line and success test as the
kitchen runner (world.py), without RoboCasa. check_frozen.py compares the two."""
import json, math
from pathlib import Path
import mujoco
import numpy as np

N = 43


class Frozen:
    def __init__(self, stem):
        self.meta = c = json.loads(Path(f"{stem}.json").read_text()); z = np.load(f"{stem}.npz")
        self.m, self.d = mujoco.MjModel.from_binary_path(f"{stem}.mjb"), None
        self.d = mujoco.MjData(self.m)
        self.act, self.qa, self.va = (np.array(c[k]) for k in ("actuator_ids", "qpos_adr", "qvel_adr"))
        self.lo, self.hi, self.lim = (np.array(c[k]) for k in ("q_min", "q_max", "effort_limit"))
        self.bq, self.bv, self.task = c["base_qpos_adr"], c["base_qvel_adr"], c["task"]
        self.d.qpos[:], self.d.qvel[:], self.fwd = z["qpos"], z["qvel"], z["spawn_fwd"]
        self.kpcap, self.kdcap = np.r_[np.full(29, 250.), np.full(14, 25.)], np.r_[np.full(29, 40.), np.full(14, 5.)]
        self.q, self.dq, self.kp, self.kd, self.tau = (np.zeros(N) for _ in range(5))
        self.foot = np.zeros(self.m.ngeom, int); self.foot[c["l_foot_geoms"]] = 1; self.foot[c["r_foot_geoms"]] = 2
        if "gripper" in c:
            self.grip = np.zeros(self.m.ngeom, bool); self.grip[c["gripper"]] = True
            self.button = np.zeros(self.m.ngeom, bool); self.button[c.get("start", c["geoms"])] = True
            self.off = np.zeros(self.m.ngeom, bool)
            if "stop" in c: self.off[c["stop"]] = True
        self.latched, self.tick, self.falls, self.invalid, self.cool, self.was_down, self.hold, self.streak, self.spawn = False, 0, 0, 0, 0, True, 0, 0, z["qpos"].copy()
        self.robot = np.zeros(self.m.nbody, bool)
        for b in range(self.m.nbody):
            self.robot[b] = b == c["pelvis_body_id"] or self.robot[self.m.body_parentid[b]]
        mujoco.mj_forward(self.m, self.d)

    # ---- truth, for judging and for the stand-in eye only
    def success(self):
        c, d = self.meta, self.d
        if self.task == "OpenDrawer": return -d.qpos[c["joint"]] / c["full"] >= .95
        if self.task == "CloseDrawer": return -d.qpos[c["joint"]] / c["full"] <= .05
        if "Faucet" in self.task: return .40 < d.qpos[c["joint"]] % (2 * math.pi) < math.pi
        if self.task == "OpenMicrowave": return self.door() >= .90
        if self.task == "TurnOnMicrowave": return self.latched and np.linalg.norm(d.site_xpos[c["eef"]] - d.geom_xpos[c["start"]]) > .15
        if "Coffee" in self.task: return self.latched and all(np.linalg.norm(d.site_xpos[c["eef"]] - d.geom_xpos[g]) > .15 for g in c["geoms"])

    def door(self):
        """Share of the microwave door's travel, as RoboCasa counts it."""
        lo, hi = self.meta["range"]; n = (self.d.qpos[self.meta["joint"]] - lo) / (hi - lo)
        return float(1 - n if lo < 0 else n)

    def progress(self):
        c = self.meta
        if self.task == "OpenMicrowave": return self.door()
        if self.task == "TurnOnMicrowave": return float(self.latched)
        return float(self.latched) if "Coffee" in self.task else float(self.d.qpos[c["joint"]] * (-1 / c["full"] if "Drawer" in self.task else 1))

    def target(self):
        """World centre of the thing to touch, and half its extent along each world axis."""
        lo, hi = np.full(3, 9e9), np.full(3, -9e9)
        for g in self.meta["geoms"][:1 if "Coffee" in self.task else None]:          # one button of the two
            R, a = self.d.geom_xmat[g].reshape(3, 3), self.m.geom_aabb[g]
            c, h = self.d.geom_xpos[g] + R @ a[:3], np.abs(R) @ a[3:]
            lo, hi = np.minimum(lo, c - h), np.maximum(hi, c + h)
        return (lo + hi) / 2, (hi - lo) / 2

    # ---- the wire
    def apply(self, c):
        self.q = np.clip(np.asarray(c["q"], float), self.lo, self.hi); self.dq = np.clip(np.asarray(c["dq"], float), -20, 20)
        self.kp = np.clip(np.asarray(c["kp"], float), 0, self.kpcap); self.kd = np.clip(np.asarray(c["kd"], float), 0, self.kdcap)
        self.tau = np.clip(np.asarray(c["tau"], float), -self.lim, self.lim)

    def step(self, spin=None):
        m, d, valid = self.m, self.d, True
        was = d.qpos.copy()
        try:
            mujoco.mj_step1(m, d)
            d.ctrl[self.act] = np.clip(self.kp * (self.q - d.qpos[self.qa]) + self.kd * (self.dq - d.qvel[self.va]) + self.tau, -self.lim, self.lim)
            mujoco.mj_step2(m, d)
            bad = not (np.isfinite(d.qpos).all() and np.isfinite(d.qvel).all() and np.isfinite(d.qacc).all()) or np.abs(d.qpos[self.qa]).max() > 2 * math.pi or np.linalg.norm(d.qpos[self.bq:self.bq + 2] - was[self.bq:self.bq + 2]) > .45
        except mujoco.FatalError:
            bad = True
        if bad:
            valid, self.cool, self.streak = False, 5, self.streak + 1
            self.why = [float(np.linalg.norm(d.qpos[self.bq:self.bq + 2] - was[self.bq:self.bq + 2])), float(np.abs(d.qpos[self.qa]).max()), int(np.abs(d.qpos[self.qa]).argmax())]
            if self.streak >= 25: was, self.streak = self.spawn.copy(), 0             # world.py's way out of a deadlock
            elif self.streak >= 8:
                was[self.bq + 2] = min(was[self.bq + 2] + .03, .55); was[self.qa] *= .85
                e = self.spawn[self.bq:self.bq + 2] - was[self.bq:self.bq + 2]; was[self.bq:self.bq + 2] += .05 * e / max(1e-6, np.linalg.norm(e))
            elif self.streak >= 3: was[self.bq + 2] = min(was[self.bq + 2] + .03, .55)
            d.qpos[:] = was; d.qpos[self.qa] = np.clip(np.nan_to_num(was[self.qa]), self.lo, self.hi); d.qvel[:] = 0
            self.kp[:] = self.kd[:] = self.tau[:] = 0; mujoco.mj_forward(m, d)
        else: self.streak = 0
        self.tick += 1
        v = d.qvel[self.bv:self.bv + 6]
        if np.abs(v[:3]).max() > 12 or np.abs(v[3:]).max() > 35:
            valid, self.cool = False, max(self.cool, 3); v[:3], v[3:] = np.clip(v[:3], -3, 3), np.clip(v[3:], -10, 10); mujoco.mj_forward(m, d)
        if valid and self.cool: self.cool -= 1; valid = False
        self.invalid += not valid
        p, q = d.qpos[self.bq:self.bq + 3], d.qpos[self.bq + 3:self.bq + 7]
        up = 1 - 2 * (q[1] ** 2 + q[2] ** 2); down = bool(p[2] < .45 or up < .45)
        if valid: self.falls += down and not self.was_down; self.was_down = down
        fn = [0., 0.]
        if d.ncon:
            g = d.contact.geom; f = np.maximum(self.foot[g[:, 0]], self.foot[g[:, 1]]); w = np.zeros(6)
            for i in np.flatnonzero(f):
                mujoco.mj_contactForce(m, d, i, w); fn[f[i] - 1] += max(0., w[0])
            if "gripper" in self.meta and self.tick % 10 == 0:           # as Microwave.update_state: stop undoes start, an open door undoes both
                hit = lambda what: bool((self.grip[g[:, 0]] & what[g[:, 1]] | self.grip[g[:, 1]] & what[g[:, 0]]).any())
                if "stop" in self.meta and self.door() >= .90: self.latched = False
                elif self.latched: self.latched = not hit(self.off); self.stops = getattr(self, "stops", 0) + (not self.latched)
                else: self.latched = hit(self.button)
        ok = bool(self.success()) and valid
        self.hold = self.hold + 1 if ok else 0
        r = lambda x, n: np.round(x, n).tolist()
        return {"t": self.tick * .002, "tick": self.tick, "ep": 1, "task": {"name": self.task, "lang": self.meta["lang"], "success": ok},
                "body": {"pelvis_pos": r(p, 4), "pelvis_quat": r(q, 4), "pelvis_vel": r(v[:3], 3), "pelvis_angvel": r(v[3:], 3), "upright": round(float(up), 4), "fallen": down,
                         "l_foot": r(d.xpos[self.meta["l_foot_body"]], 4), "r_foot": r(d.xpos[self.meta["r_foot_body"]], 4), "foot_fn": [round(x, 1) for x in fn], "valid": valid},
                "motors": {"q": r(d.qpos[self.qa], 4), "dq": r(d.qvel[self.va], 3), "tau": r(d.actuator_force[self.act], 2)},
                "applied": {"q": self.q, "kp": self.kp, "kd": self.kd, "tau": self.tau}}
