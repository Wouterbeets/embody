"""The world both events are judged in: G1, a racket or bat fixed in its right hand, a ball, and the rules of flight.

Physics step 0.5 ms. The servo runs at 500 Hz: joint targets plus feedforward torque, turned into torque inside MuJoCo
at every physics step. Torque stops at Unitree's limits and fades out near each joint's published top speed.
The ball feels air drag and the Magnus force. What a body may see comes out of `see()`: joints, pelvis state and a ball
position with 3 mm noise, 125 times a second and 8 ms late. Ball speed and spin have to be worked out.
"""
import json
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
LEGS = HERE.parents[3] / "kitchen42/runs/10-merged-body/body"
DT, SERVO = 0.0005, 4                       # physics step, physics steps per servo tick
RATED = (("hip_pitch", 32.), ("hip_roll", 20.), ("hip_yaw", 32.), ("knee", 20.), ("ankle", 30.), ("waist_yaw", 32.), ("waist", 30.),
         ("wrist_roll", 37.), ("wrist", 22.), ("shoulder", 37.), ("elbow", 37.))      # published joint speed limits, rad/s
CURVE = (0.85, 1.0)                         # share of rated speed where driving torque starts to fade, and where it is gone
AIR = 1.2
G = mujoco.mjtGeom
TABLE = dict(x=(0.0, 2.74), y=0.7625, z=0.76, net_x=1.37, net_z=0.1525)

# mass kg, radius m, inertia factor, drag coefficient, Magnus coefficient
BALLS = {"pong": (0.0027, 0.020, 2 / 3, 0.45, 0.5), "base": (0.145, 0.0365, 0.4, 0.35, 0.5)}
# what the ball bounces off: (damping ratio, sliding friction); test_rig.py measures the bounce these give
BOUNCE = {"pong": {"table": (0.035, 0.25), "racket": (0.080, 0.9), "net": (0.6, 0.3), "floor": (0.12, 0.4)},
          "base": {"bat": (0.21, 0.5), "floor": (0.21, 0.6)}}
SPAN = 0.004                                # a ball contact lasts about 4 ms


def cross(a, b):
    return np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])


def build(tool="racket", ball="pong", meshes=None, bare=False):
    """bare: robot, tool and floor only, for training the legs."""
    if meshes:
        from build_body import make
        s = make(meshes, True)
    else:
        s = mujoco.MjSpec.from_file(str(HERE / "g1_body.xml"))
    w = s.worldbody
    s.visual.quality.shadowsize = 1024
    s.visual.headlight.ambient, s.visual.headlight.diffuse = [.35, .35, .35], [.45, .45, .45]
    s.visual.global_.offwidth, s.visual.global_.offheight = 1920, 1080
    s.add_texture(name="tiles", type=mujoco.mjtTexture.mjTEXTURE_2D, builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER,
                  rgb1=[.62, .60, .56], rgb2=[.57, .55, .51], width=256, height=256)
    mat = s.add_material(name="tiles", texrepeat=[1, 1], texuniform=True)
    mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "tiles"
    w.add_light(pos=[1, -2, 5], dir=[0, .3, -1], directional=True, castshadow=True)
    w.add_geom(name="floor", type=G.mjGEOM_PLANE, size=[60, 60, 1], contype=1, conaffinity=0, material="tiles")
    if ball == "pong" and not bare:
        cx = TABLE["net_x"]
        w.add_geom(name="table", type=G.mjGEOM_BOX, size=[1.37, TABLE["y"], .02], pos=[cx, 0, TABLE["z"] - .02], contype=1, conaffinity=0, rgba=[.05, .25, .50, 1])
        w.add_geom(name="net", type=G.mjGEOM_BOX, size=[.004, .915, TABLE["net_z"] / 2], pos=[cx, 0, TABLE["z"] + TABLE["net_z"] / 2],
                   contype=1, conaffinity=0, rgba=[.9, .9, .9, .5])
        for x in (.35, 2.39):
            for y in (-.6, .6):
                w.add_geom(type=G.mjGEOM_BOX, size=[.025, .025, .36], pos=[x, y, .36], contype=0, conaffinity=0, rgba=[.2, .2, .22, 1])
        for y in (-.755, 0, .755):
            w.add_geom(type=G.mjGEOM_BOX, size=[1.37, .008 if y else .002, .0005], pos=[cx, y, TABLE["z"] + .0004], contype=0, conaffinity=0, rgba=[1, 1, 1, 1])
        w.add_body(name="target", mocap=True, pos=[2, 0, TABLE["z"]]).add_geom(
            type=G.mjGEOM_CYLINDER, size=[.05, .0012, 0], contype=0, conaffinity=0, rgba=[1, .75, .1, 1])
    hand = s.body("robot0_right_wrist_yaw_link")
    grip, h = np.array([.140, .030, .0]), np.sqrt(.5)
    along = np.array([h, 0, h]) if tool == "racket" else np.array([np.sin(.6), 0, np.cos(.6)])
    t = hand.add_body(name="tool", pos=grip, quat=[np.cos(np.arcsin(along[0]) / 2), 0, np.sin(np.arcsin(along[0]) / 2), 0])   # tool z runs along the handle, tool y is the palm normal
    q_face = [h, h, 0, 0]
    bits = dict(contype=4, conaffinity=3)
    if tool == "racket":                    # 170 g, blade 15 cm across, 1.4 cm thick with rubber
        t.add_geom(name="racket", type=G.mjGEOM_CYLINDER, size=[.075, .007, 0], pos=[0, 0, .135], quat=q_face, mass=.130, rgba=[.75, .1, .1, 1], **bits)
        t.add_geom(name="handle", type=G.mjGEOM_CAPSULE, size=[.013, .045, 0], pos=[0, 0, .01], mass=.040, rgba=[.5, .3, .15, 1], **bits)
        t.add_site(name="sweet", pos=[0, 0, .135], quat=[1, 0, 0, 0])
    else:                                   # a junior bat: 500 g, 65 cm, 5.7 cm barrel
        t.add_geom(name="bat", type=G.mjGEOM_CAPSULE, size=[.0285, .15, 0], pos=[0, 0, .42], mass=.36, rgba=[.8, .6, .35, 1], **bits)
        t.add_geom(name="handle", type=G.mjGEOM_CAPSULE, size=[.014, .15, 0], pos=[0, 0, .10], mass=.14, rgba=[.6, .45, .25, 1], **bits)
        t.add_site(name="sweet", pos=[0, 0, .45], quat=[1, 0, 0, 0])
    if bare:
        return s.compile()
    mass, r, k, _, _ = BALLS[ball]
    b = w.add_body(name="ball", pos=[0, 0, 5])
    b.add_freejoint(name="ball")
    b.add_geom(name="ball", type=G.mjGEOM_SPHERE, size=[r, 0, 0], contype=8, conaffinity=0, mass=mass, rgba=[1, .55, .1, 1] if ball == "pong" else [1, 1, 1, 1],
               typeinertia=mujoco.mjtGeomInertia.mjINERTIA_SHELL if ball == "pong" else mujoco.mjtGeomInertia.mjINERTIA_VOLUME)
    m = s.compile()
    assert np.allclose(m.body("ball").inertia, k * mass * r * r)       # hollow for table tennis, solid for baseball
    m.opt.timestep, m.opt.integrator = DT, mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    m.opt.solver, m.opt.cone, m.opt.impratio = mujoco.mjtSolver.mjSOL_NEWTON, mujoco.mjtCone.mjCONE_ELLIPTIC, 1
    m.opt.iterations, m.opt.density, m.opt.viscosity = 20, 0, 0
    f = m.geom("floor").id
    m.geom_friction[f], m.geom_solref[f] = [1, .005, .0001], [.02, 1]
    for g in range(m.ngeom):
        if m.geom_contype[g] & 6 and m.geom(g).name not in ("racket", "bat"):
            m.geom_conaffinity[g] |= 8
    return m


def gains():
    p = json.loads((LEGS / "run_policy.json").read_text())
    return p, np.array(p["kp"]), np.array(p["kd"])


class Rig:
    """One world. `aim(q, dq, tau)` sets the servo targets, `tick()` runs 2 ms and returns the ball's contacts."""

    def __init__(self, tool="racket", ball="pong", seed=0):
        self.m = m = build(tool, ball)
        self.d, self.kind, self.tool_kind = mujoco.MjData(m), ball, tool
        names = [m.joint(m.actuator_trnid[a, 0]).name for a in range(m.nu)]
        jid = m.actuator_trnid[:, 0]
        self.names, self.qa, self.va = names, m.jnt_qposadr[jid], m.jnt_dofadr[jid]
        self.lo, self.hi = m.jnt_range[jid].T
        self.cap = m.jnt_actfrcrange[jid, 1].copy()
        self.rated = np.array([next(v for k, v in RATED if k in n) for n in names])
        _, self.kp, self.kd = gains()
        m.actuator_ctrllimited[:] = 0
        m.actuator_forcelimited[:] = 1
        m.actuator_biastype[:] = mujoco.mjtBias.mjBIAS_AFFINE
        self.bid, self.bq, self.bv = m.body("ball").id, m.joint("ball").qposadr[0], m.joint("ball").dofadr[0]
        self.ball_g, self.sweet, self.tool = m.geom("ball").id, m.site("sweet").id, m.body("tool").id
        self.solids = [(n, m.geom(n).id, z, mu) for n, (z, mu) in BOUNCE[ball].items()]
        mass, r, _, cd, cm = BALLS[ball]
        self.drag, self.magnus = .5 * AIR * cd * np.pi * r * r, cm * AIR * 4 / 3 * np.pi * r ** 3
        self.air = True
        self.set_gains(self.kp, self.kd)
        self.reset(seed)

    def set_gains(self, kp, kd):
        self.kp, self.kd = np.asarray(kp, float), np.asarray(kd, float)
        self.m.actuator_gainprm[:, 0], self.m.actuator_biasprm[:, 1], self.m.actuator_biasprm[:, 2] = self.kp, -self.kp, -self.kd

    def reset(self, seed=0, q=None, x=-.45, y=0.0, z=None):
        d = self.d
        mujoco.mj_resetData(self.m, d)
        self.rng = np.random.default_rng(seed)
        self.q0 = np.array(gains()[0]["q0"]) if q is None else np.array(q, float)
        d.qpos[:3], d.qpos[3:7], d.qpos[self.qa] = [x, y, .793], [1, 0, 0, 0], self.q0
        mujoco.mj_forward(self.m, d)
        if z is None:                       # soles on the floor
            f = [self.m.geom(f"robot0_g{i}_col").id for i in (6, 12)]
            low = min(d.geom_xpos[g][2] - np.abs(d.geom_xmat[g].reshape(3, 3)[2]) @ self.m.geom_size[g] for g in f)
            d.qpos[2] -= low - .001
        self.park()
        self.q, self.dq, self.tau = self.q0.copy(), np.zeros(29), np.zeros(29)
        self.t, self.over, self.peak, self.seen, self.next_look, self.queue = 0.0, np.zeros(29, int), np.zeros(29), None, 0.0, []
        mujoco.mj_forward(self.m, d)

    def park(self):
        self.d.qpos[self.bq:self.bq + 7], self.d.qvel[self.bv:self.bv + 6] = [0, 0, 50, 1, 0, 0, 0], 0
        self.live = False

    def throw(self, pos, vel, spin=(0, 0, 0)):
        self.d.qpos[self.bq:self.bq + 7], self.d.qvel[self.bv:self.bv + 6] = [*pos, 1, 0, 0, 0], [*vel, *spin]
        self.live, self.side, self.queue, self.seen, self.next_look = True, 1.0, [], None, self.t

    ball = property(lambda s: s.d.qpos[s.bq:s.bq + 3])
    ball_v = property(lambda s: s.d.qvel[s.bv:s.bv + 3])
    ball_w = property(lambda s: s.d.xmat[s.bid].reshape(3, 3) @ s.d.qvel[s.bv + 3:s.bv + 6])

    def aim(self, q, dq=None, tau=None):
        self.q = np.clip(q, self.lo, self.hi)
        self.dq = np.zeros(29) if dq is None else dq
        self.tau = np.zeros(29) if tau is None else tau

    def nearest(self, g, p):
        """Closest surface point of solid g to the ball's centre p, the outward normal there and the signed distance,
        for box, disc, capsule and floor. A ball that sinks deep into the thin disc still leaves by the side it came from."""
        d, m = self.d, self.m
        R, o, size, t = d.geom_xmat[g].reshape(3, 3), d.geom_xpos[g], m.geom_size[g], m.geom_type[g]
        q = R.T @ (p - o)
        if t == G.mjGEOM_PLANE:
            c, n, dist = np.array([q[0], q[1], 0]), np.array([0, 0, 1.]), q[2]
        elif t == G.mjGEOM_CAPSULE:
            ax = np.array([0, 0, np.clip(q[2], -size[1], size[1])])
            r = max(1e-9, np.linalg.norm(q - ax))
            n = (q - ax) / r
            c, dist = ax + n * size[0], r - size[0]
        else:
            disc = t == G.mjGEOM_CYLINDER
            c, rad = np.clip(q, -size, size), np.hypot(q[0], q[1])
            if disc:
                c = q * [min(1, size[0] / max(rad, 1e-9)), min(1, size[0] / max(rad, 1e-9)), 1]
                if abs(q[2]) > size[1] and rad < size[0]:
                    self.side = np.sign(q[2])
                c[2] = np.clip(q[2], -size[1], size[1])
            dist = np.linalg.norm(q - c)
            if dist > 1e-9 and not (disc and rad < size[0]):
                n = (q - c) / dist
            else:                           # over the blade's face, or inside
                i = 2 if disc else np.argmin(size - np.abs(q))
                n, half = np.zeros(3), size[1] if disc else size[i]
                n[i] = self.side if disc else np.copysign(1, q[i])
                c = q.copy(); c[i] = n[i] * half
                dist = n[i] * q[i] - half
        return o + R @ c, R @ n, dist

    def touch(self, hits):
        """The ball's own contact law, a damped spring with Coulomb friction, equal and opposite on the racket or bat.
        MuJoCo's soft contacts trade normal bounce for friction at this mass and speed, so they are not used here."""
        d, m = self.d, self.m
        p, v, r = self.ball, self.ball_v.copy(), self.m.geom_size[self.ball_g, 0]
        mass = m.body_mass[self.bid]
        k = mass * (np.pi / SPAN) ** 2
        F, M = np.zeros(3), np.zeros(3)
        d.xfrc_applied[self.tool] = 0
        for name, g, zeta, mu in self.solids:
            if name in ("racket", "bat"):
                if np.linalg.norm(p - d.geom_xpos[g]) > .25:
                    continue
            elif abs(p[2] - d.geom_xpos[g][2]) > .2:
                continue
            c, n, dist = self.nearest(g, p)
            if dist >= r:
                continue
            u = v + cross(self.ball_w, -n * r)
            if name in ("racket", "bat"):
                vel = np.zeros(6)
                mujoco.mj_objectVelocity(m, d, mujoco.mjtObj.mjOBJ_BODY, self.tool, vel, 0)
                u = u - vel[3:] - cross(vel[:3], c - d.xpos[self.tool])
            un = u @ n
            fn = max(0.0, k * (r - dist) - 2 * zeta * np.sqrt(k * mass) * un)
            ut = u - un * n
            s = np.linalg.norm(ut)
            f = fn * n - min(mu * fn, 600 * mass * s) * ut / max(s, 1e-9)
            F += f; M += cross(-n * r, f)
            if name in ("racket", "bat"):
                d.xfrc_applied[self.tool, :3], d.xfrc_applied[self.tool, 3:] = -f, cross(c - d.xipos[self.tool], -f)
            hits.append((name, self.t, p.copy(), v))
        return F, M

    def tick(self):
        """One servo period. Returns [(what the ball touched, time, ball position, ball velocity)] per physics step."""
        m, d = self.m, self.d
        v = d.qvel[self.va]
        r = np.abs(v) / self.rated
        self.over += r > 1.0
        np.maximum(self.peak, r, out=self.peak)
        fade = self.cap * np.clip((CURVE[1] - r) / (CURVE[1] - CURVE[0]), 0, 1)
        m.actuator_forcerange[:, 1] = np.where(v > 0, fade, self.cap)
        m.actuator_forcerange[:, 0] = np.where(v < 0, -fade, -self.cap)
        d.ctrl[:] = self.q + (self.kd * self.dq + self.tau) / self.kp
        hits, x = [], d.xfrc_applied[self.bid]
        for _ in range(SERVO):
            if self.live:
                bv, w = self.ball_v, self.ball_w
                F, M = self.touch(hits)
                if self.air:
                    F += -self.drag * np.linalg.norm(bv) * bv + self.magnus * cross(w, bv)
                x[:3], x[3:] = F, M
            else:
                x[:] = 0
                x[2] = -m.opt.gravity[2] * m.body_mass[self.bid]
            mujoco.mj_step(m, d)
            self.t += DT
            if self.live:
                for c in range(d.ncon):     # anything else the ball meets is the robot itself
                    k = d.contact[c]
                    if self.ball_g in (k.geom1, k.geom2):
                        hits.append(("robot", self.t, self.ball.copy(), self.ball_v.copy()))
        if self.live and self.t >= self.next_look:
            self.next_look += .008
            self.queue.append((self.t, self.ball + self.rng.normal(0, .003, 3)))
            if len(self.queue) > 1:
                self.seen = self.queue.pop(0)
        return hits

    def see(self):
        d = self.d
        return {"t": self.t, "q": d.qpos[self.qa].copy(), "dq": d.qvel[self.va].copy(), "pos": d.qpos[:3].copy(), "quat": d.qpos[3:7].copy(),
                "vel": d.qvel[:3].copy(), "gyro": d.qvel[3:6].copy(), "ball": self.seen}

    @property
    def fallen(self):
        x, y = self.d.qpos[4:6]
        return bool(self.d.qpos[2] < .5 or 1 - 2 * (x * x + y * y) < .6)
