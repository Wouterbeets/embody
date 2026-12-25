"""Fast bench on a saved kitchen: same model, solver, motor law and success rule as the judge, without robosuite around it."""
import math, pickle, sys
import mujoco, numpy as np
D = "/home/user/f2/scenes/"
FREE = {1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 13, 14, 16, 19, 20, 22, 25, 26, 28, 31, 32, 34, 37, 38, 40, 43, 44, 46, 49, 50, 52}     # all others are exam kitchens (24 December, 21:04 UTC)
STAND = np.array((-0.30, 0, 0, 0.62, -0.32, 0) * 2 + (0, 0, 0) + (0.45, 0.16, 0, 1.15, 0, 0, 0) + (0.45, -0.16, 0, 1.15, 0, 0, 0) + (0,) * 14)      # arms tucked, as walking leaves them

class Scene:
    def __init__(self, task, layout):
        assert layout in FREE, "closed kitchen"
        a = f"{D}{task}_{layout}"
        self.i = i = pickle.load(open(a + ".pkl", "rb"))
        self.m = m = mujoco.MjModel.from_binary_path(a + ".mjb")
        self.d = mujoco.MjData(m)
        self.task, self.layout = task, layout
        k = i["mmap"]; self.act, self.qa, self.va, self.lim = k["actuator_ids"], k["qpos_adr"], k["qvel_adr"], k["effort_limit"]
        self.qlo, self.qhi, self.bq, self.bv, self.k = k["q_min"], k["q_max"], k["base_qpos_adr"], k["base_qvel_adr"], k
        self.feet = {**{g: 0 for g in k["l_foot_geoms"]}, **{g: 1 for g in k["r_foot_geoms"]}}
        f = i["fwd"].copy(); f[2] = 0; f = np.round(f / np.linalg.norm(f), 4)
        self.yaw = math.atan2(f[1], f[0]); self.into, self.right = f, np.array((f[1], -f[0], 0.0))
        self.grip = {m.geom(n).id for n in i["grip"]}
        up = {}
        for b in range(m.nbody):
            up[b] = b == k["pelvis_body_id"] or (b > 0 and up[m.body_parentid[b]])
        self.robot = np.array([up[b] for b in m.geom_bodyid])
        self.doors = [m.joint(j).id for j in i["joints"]]
        self.on = False
        if task == "TurnOnMicrowave":
            self.b = m.geom(i["prefix"] + "start_button").id; self.stop = m.geom(i["prefix"] + "stop_button").id
        self.floor()

    def clear(self):
        self.tick, self.good, self.best, self.falls, self.on, self.bad, self.cooldown, self.was = 0, 0, 0, 0, False, 0, 0, True
        self.cmd = [np.zeros(43) for _ in range(5)]
        self.peak = {}

    def floor(self):
        self.d.qpos[:] = self.i["qpos"]; self.d.qvel[:] = 0; self.d.qacc_warmstart[:] = 0
        self.clear(); mujoco.mj_forward(self.m, self.d); return self.state()

    def stand(self, x, y, yaw, q=STAND):
        """Standing at world x, y with the pelvis, motors about to be told what to do."""
        self.floor(); d, b = self.d, self.bq
        d.qpos[b:b + 3] = x, y, 0.8; d.qpos[b + 3:b + 7] = math.cos(yaw / 2), 0, 0, math.sin(yaw / 2); d.qpos[self.qa] = q
        mujoco.mj_kinematics(self.m, d)
        low = min(d.xpos[self.k[b]][2] for b in ('l_foot_body', 'r_foot_body')) - 0.036
        d.qpos[b + 2] -= low - 0.001; self.was = False
        mujoco.mj_forward(self.m, d); return self.state()

    def command(self, c):
        q, dq, kp, kd, tau = (np.asarray(c[k], float) if k in c else self.cmd[n] for n, k in enumerate(("q", "dq", "kp", "kd", "tau")))
        self.cmd = [np.clip(q, self.qlo, self.qhi), np.clip(dq, -20, 20), np.clip(kp, 0, np.r_[np.full(29, 250.0), np.full(14, 25.0)]), np.clip(kd, 0, np.r_[np.full(29, 40.0), np.full(14, 5.0)]), np.clip(tau, -self.lim, self.lim)]

    def step(self):
        m, d = self.m, self.d
        q, dq, kp, kd, tau = self.cmd
        prev = d.qpos.copy()
        d.ctrl[self.act] = np.clip(kp * (q - d.qpos[self.qa]) + kd * (dq - d.qvel[self.va]) + tau, -self.lim, self.lim)
        ok = True
        try: mujoco.mj_step(m, d)
        except mujoco.FatalError: ok = False
        if not ok or not np.isfinite(d.qpos).all() or not np.isfinite(d.qacc).all() or np.abs(d.qpos[self.bq:self.bq + 3] - prev[self.bq:self.bq + 3]).max() > 0.3 or np.abs(d.qpos[self.qa]).max() > 6.3:
            ok, self.cooldown = False, 5
            d.qpos[:] = prev; d.qvel[:] = 0; self.cmd = [d.qpos[self.qa].copy()] + [np.zeros(43)] * 4; mujoco.mj_forward(m, d)
        elif np.abs(d.qvel[self.bv:self.bv + 3]).max() > 12 or np.abs(d.qvel[self.bv + 3:self.bv + 6]).max() > 35:
            ok, self.cooldown = False, 3
            d.qvel[self.bv:self.bv + 3] = np.clip(d.qvel[self.bv:self.bv + 3], -3, 3); d.qvel[self.bv + 3:self.bv + 6] = np.clip(d.qvel[self.bv + 3:self.bv + 6], -10, 10)
        elif self.cooldown: self.cooldown -= 1; ok = False
        self.tick += 1; self.bad += not ok; self.valid = ok
        if self.task == "TurnOnMicrowave": self._button()
        self.good = self.good + 1 if ok and self.success() else 0; self.best = max(self.best, self.good)
        s = self.state()
        if s["body"]["fallen"] and not self.was: self.falls += 1
        self.was = s["body"]["fallen"]
        return s

    def _button(self):
        n = self.d.ncon; c = self.d.contact.geom[:n]
        for a, b in c:
            for g, h in ((a, b), (b, a)):
                if h in self.grip: 
                    if g == self.b: self.on = True
                    elif g == self.stop: self.on = False

    def doors_open(self):
        """Share of each door's travel."""
        return [abs(self.d.qpos[self.m.jnt_qposadr[j]]) / 1.5708 for j in self.doors]

    def success(self):
        if self.task == "TurnOnMicrowave":
            return self.on and np.linalg.norm(self.d.site_xpos[self.i["eef"]] - self.d.geom_xpos[self.b]) > 0.15
        for j in self.doors:
            lo, hi = self.m.jnt_range[j]; q = self.d.qpos[self.m.jnt_qposadr[j]]; n = (q - lo) / (hi - lo)
            if (1 - n if lo < 0 else n) < 0.90: return False
        return True

    def state(self):
        d, k = self.d, self.k
        p, qt = d.qpos[self.bq:self.bq + 3], d.qpos[self.bq + 3:self.bq + 7]
        fn, w = [0.0, 0.0], np.zeros(6)
        for c in range(d.ncon):
            for g in d.contact.geom[c]:
                if g in self.feet: mujoco.mj_contactForce(self.m, d, c, w); fn[self.feet[g]] += max(0, w[0]); break
        up = 1 - 2 * (qt[1] ** 2 + qt[2] ** 2)
        x = lambda b: d.xpos[k[b]].round(4).tolist()
        return {"tick": self.tick, "ep": 1, "task": {"name": self.task, "success": self.good > 0},
                "body": {"pelvis_pos": p.round(4).tolist(), "pelvis_quat": qt.round(4).tolist(), "pelvis_vel": d.qvel[self.bv:self.bv + 3].round(3).tolist(), "pelvis_angvel": d.qvel[self.bv + 3:self.bv + 6].round(3).tolist(),
                         "upright": up, "fallen": bool(p[2] < 0.45 or up < 0.45), "l_hand": x("l_hand_body"), "r_hand": x("r_hand_body"), "l_foot": x("l_foot_body"), "r_foot": x("r_foot_body"), "foot_fn": fn, "valid": getattr(self, "valid", True)},
                "motors": {"q": d.qpos[self.qa].round(4).tolist(), "dq": d.qvel[self.va].round(3).tolist(), "tau": d.actuator_force[self.act].round(2).tolist()},
                "applied": {"q": self.cmd[0].tolist(), "kp": self.cmd[2].tolist()}, "spatial": {}}

    def touching(self):
        """(robot link, other geom) -> N, of everything but feet on floor."""
        out, w, m, d = {}, np.zeros(6), self.m, self.d
        for c in range(d.ncon):
            a, b = d.contact.geom[c]
            if not self.robot[a] and not self.robot[b]: continue
            if not self.robot[a]: a, b = b, a
            if a in self.feet and "floor" in m.geom(b).name + m.body(m.geom_bodyid[b]).name: continue
            mujoco.mj_contactForce(m, d, c, w)
            k = (m.body(m.geom_bodyid[a]).name.replace("robot0_", "").replace("gripper0_", ""), (m.geom(b).name if not self.robot[b] else m.body(m.geom_bodyid[b]).name) or m.body(m.geom_bodyid[b]).name)
            out[k] = out.get(k, 0) + float(w[0])
        return out

    # fixture frame: x right, y into the fixture, z up, origin on the floor where the pelvis would stand by the task's own placement
    @property
    def origin(self):
        o = self.i["spawn"][:3] + 0.45 * self.into; return np.array((o[0], o[1], 0.0))
    def local(self, p): v = np.asarray(p, float) - self.origin; return np.array((v @ self.right, v @ self.into, v[2]))
    def world(self, p): return self.origin + p[0] * self.right + p[1] * self.into + np.array((0, 0, p[2]))

    def picture(self, path, eye=(-0.9, -0.9, 1.9), at=(0, 0.3, 1.3), size=(640, 480), vis=True):
        r = getattr(self, "_r", None) or mujoco.Renderer(self.m, height=size[1], width=size[0]); self._r = r
        c = mujoco.MjvCamera(); c.type = mujoco.mjtCamera.mjCAMERA_FREE
        e, a = self.world(eye), self.world(at); v = a - e; c.lookat[:] = a; c.distance = np.linalg.norm(v); c.azimuth = math.degrees(math.atan2(v[1], v[0])); c.elevation = math.degrees(math.asin(v[2] / c.distance))
        o = mujoco.MjvOption(); o.geomgroup[0] = 0 if vis else 1
        r.update_scene(self.d, camera=c, scene_option=o); im = r.render()
        from PIL import Image
        Image.fromarray(im).save(path)
