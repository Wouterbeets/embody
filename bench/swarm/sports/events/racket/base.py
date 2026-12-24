"""Training for the lower body: hold the pelvis where the shot needs it, quiet at contact, while the arm swings.

    ~/g1/bin/python ../../kit/ppo.py base.py --out /tmp/base --hours 1

It drives 12 leg joints and waist roll and pitch. Waist yaw and the right arm replay strokes drawn from bank().
"""
import mujoco
import numpy as np

import rig as R_
from arm import ARM, Arm, quintic
from body import BAND, HERE, STROKES, ready, servo

LOW = np.r_[0:12, 13, 14]
Q0 = np.zeros(29)
Q0[[0, 6]], Q0[[3, 9]], Q0[[4, 10]] = -.312, .669, -.363
Q0[[1, 5]], Q0[[7, 11]] = [.12, -.12], [-.12, .12]
Q0[[15, 16, 18]] = [.2, .25, .7]                 # the left arm hangs loosely bent
SCALE = np.r_[[.45, .3, .3, .5, .45, .25] * 2, .15, .15]
HEIGHT = .755


def bank(n=1500, seed=0):
    """Plausible contacts: (stroke, joints, joint speeds), solved with the real arm planner from a standing pelvis."""
    r = R_.Rig()
    a, rng, out = Arm(r), np.random.default_rng(seed), []
    while len(out) < n:
        k = rng.integers(2)
        (_, face, reach), band = list(STROKES.values())[k], list(BAND.values())[k]
        a.body(np.array([0, 0, HEIGHT + rng.normal(0, .01)]), [1, 0, 0, 0], Q0)
        m = np.array([1, rng.normal(0, .18), rng.normal(.25, .15)]); m /= np.linalg.norm(m)
        rel = rng.uniform(*band)
        rest = ready(list(STROKES)[k], rel)
        q, e, t = a.ik(np.array([reach + rng.uniform(-.06, .06), rel, rng.uniform(.88, 1.25)]), face * m, rest, rest)
        if e < .01 and t < .1:
            out.append(np.r_[k, q, a.rates(q, m * rng.uniform(.8, 3.0))])
    return np.array(out)


def observe(pos, quat, vel, gyro, q, dq, last, goal, ttc, arm_q, arm_dq, plan_q, plan_dq):
    """Rows in, observation out. The judge's body calls this too."""
    w, x, y, z = quat.T
    up = np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], 1)
    yaw = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    c, s = np.cos(yaw), np.sin(yaw)
    e, turn = goal - pos[:, :2], lambda v: np.stack([c * v[:, 0] + s * v[:, 1], c * v[:, 1] - s * v[:, 0]], 1)
    return np.concatenate([3 * up[:, :2], .25 * gyro, turn(vel), vel[:, 2:], 5 * (pos[:, 2:] - HEIGHT), 3 * np.stack([np.sin(yaw), 1 - c], 1),
                           3 * np.clip(turn(e), -.6, .6), np.clip(ttc, -.6, 1.2)[:, None], np.exp(-np.abs(ttc) / .1)[:, None],
                           (q - Q0)[:, LOW], .05 * dq[:, LOW], .5 * last, arm_q, .1 * arm_dq, plan_q - arm_q, .1 * plan_dq], 1).astype(np.float32)


class Train:
    HORIZON, DT, SUB = 400, .004, 5
    WIDE, QUIET, PLACE = .30, 1.2, 2.5
    DOUBT, PUSH = .008, .004                    # chances per 20 ms: the body changes its mind about the ball; a nudge
    BANK = None
    TOOL = "racket"

    def __init__(self, count=1, seed=0):
        self.k, self.rng, self.progress = count, np.random.default_rng(seed), 0.0
        m = self.m = R_.build(self.TOOL, bare=True)
        m.opt.timestep, m.opt.integrator = self.DT, mujoco.mjtIntegrator.mjINT_IMPLICITFAST
        m.opt.cone, m.opt.impratio, m.opt.iterations, m.opt.ls_iterations = mujoco.mjtCone.mjCONE_PYRAMIDAL, 1, 4, 6
        m.opt.density = m.opt.viscosity = 0
        m.dof_frictionloss[:] = 0                  # 29 solver rows for 0.2 N m
        feet = [m.geom(f"robot0_g{i}_col").id for i in (6, 12)]
        for g in range(m.ngeom):
            m.geom_contype[g], m.geom_conaffinity[g] = (1, 2) if g == m.geom("floor").id else (2, 1) if g in feet else (0, 0)
        jid = m.actuator_trnid[:, 0]
        self.qa, self.va = m.jnt_qposadr[jid], m.jnt_dofadr[jid]
        self.lo, self.hi = m.jnt_range[jid].T
        kp, kd = servo(*R_.gains()[1:])
        self.lead, self.kp, self.dyn, self.force = kd / kp, kp, mujoco.MjData(m), np.zeros(m.nv)
        cap = m.jnt_actfrcrange[jid, 1]
        m.actuator_ctrllimited[:], m.actuator_forcelimited[:] = 0, 1
        m.actuator_biastype[:] = mujoco.mjtBias.mjBIAS_AFFINE
        m.actuator_gainprm[:, 0], m.actuator_biasprm[:, 1], m.actuator_biasprm[:, 2] = kp, -kp, -kd
        m.actuator_forcerange[:] = np.c_[-cap, cap]
        self.d = [mujoco.MjData(m) for _ in range(count)]
        self.foot = [m.body(f"robot0_{s}_ankle_roll_link").id for s in ("left", "right")]
        if self.TOOL == "racket" and Train.BANK is None:
            Train.BANK = bank(600, seed)
        k = count
        self.nact, self.last, self.prev = len(LOW), np.zeros((k, len(LOW))), np.zeros((k, len(LOW)))
        self.S = {n: np.zeros((k, w)) for n, w in (("pos", 3), ("quat", 4), ("vel", 3), ("gyro", 3), ("q", 29), ("dq", 29))}
        self.fp, self.fv, self.t = np.zeros((k, 2, 3)), np.zeros((k, 2, 3)), np.zeros(k, int)
        self.goal, self.clock, self.tc, self.end = np.zeros((k, 2)), np.zeros(k), np.zeros(k), np.zeros(k)
        self.c, self.c0, self.cT = np.zeros((k, 4, 6, 8)), np.full((k, 4), 9e9), np.ones((k, 4))      # up to 4 pieces of arm path
        self.pq, self.pdq, self.rest = np.zeros((k, 8)), np.zeros((k, 8)), np.zeros((k, 8))
        self.aq, self.adq = np.zeros((k, 8)), np.zeros((k, 8))
        self.home = np.zeros(k, bool)
        for i in range(k):
            self.reset(i)
        self.nobs = self.obs().shape[1]

    def draw(self, i):
        """A new ball: a stroke, a sideways goal and a time to contact."""
        b = Train.BANK[self.rng.integers(len(Train.BANK))]
        self.rest[i] = list(STROKES.values())[int(b[0])][0]
        self.pq[i], self.pdq[i] = b[1:9], b[9:]
        self.clock[i], self.tc[i] = 0, self.rng.uniform(.5, 1.0)
        self.end[i] = self.tc[i] + self.rng.uniform(.9, 1.5)
        self.goal[i] = 0, self.rng.uniform(-1, 1) * self.WIDE * (self.rng.random() < .75)
        self.stroke(i)

    def stroke(self, i):
        """From where the arm is now, through the contact, back to the ready pose."""
        o, t = 0 * self.aq[i], self.clock[i]
        self.pieces(i, [(t, quintic(self.aq[i], self.adq[i], o, self.pq[i], self.pdq[i], o, self.tc[i] - t), self.tc[i] - t),
                        (self.tc[i], quintic(self.pq[i], self.pdq[i], o, self.pq[i] + .03 * self.pdq[i], self.pdq[i], o, .03), .03),
                        (self.tc[i] + .03, quintic(self.pq[i] + .03 * self.pdq[i], self.pdq[i], o, self.rest[i], o, o, .55), .55)])

    def rethink(self, i):
        """The forecast moved, perhaps so far that the other stroke is called for."""
        b, g = Train.BANK[self.rng.integers(len(Train.BANK))], self.rng
        self.rest[i], self.pq[i], self.pdq[i] = list(STROKES.values())[int(b[0])][0], b[1:9], b[9:]
        self.goal[i, 1] = np.clip(self.goal[i, 1] + g.normal(0, .06), -self.WIDE, self.WIDE)
        self.stroke(i)

    def pieces(self, i, path):
        self.c0[i] = 9e9
        for n, (t0, c, T) in enumerate(path):
            self.c0[i, n], self.c[i, n], self.cT[i, n] = t0, c, T

    def reset(self, i):
        d, g = self.d[i], self.rng
        mujoco.mj_resetData(self.m, d)
        self.t[i] = 0
        self.aq[i], self.adq[i] = list(STROKES.values())[g.integers(2)][0], 0
        self.draw(i)
        if self.TOOL == "bat":
            self.aq[i] = self.rest[i]
        q = Q0 + g.normal(0, .02, 29); q[ARM] = self.aq[i]
        d.qpos[:7] = [g.normal(0, .06), g.normal(0, .08), HEIGHT + .012, 1, 0, 0, g.normal(0, .06)]
        d.qpos[self.qa] = np.clip(q, self.lo, self.hi)
        d.qvel[:2] = g.normal(0, .1, 2)
        self.last[i] = self.prev[i] = 0
        mujoco.mj_forward(self.m, d)
        self.read(i)

    def read(self, i):
        d, S = self.d[i], self.S
        S["pos"][i], S["quat"][i], S["vel"][i], S["gyro"][i] = d.qpos[:3], d.qpos[3:7], d.qvel[:3], d.qvel[3:6]
        S["q"][i], S["dq"][i] = d.qpos[self.qa], d.qvel[self.va]
        p = d.xpos[self.foot]
        self.fv[i] = (p - self.fp[i]) / .02
        self.fp[i] = p

    def ref(self, t, acc=False):
        """Arm reference of every body at its own clock t."""
        n, r = np.maximum(0, (t[:, None] >= self.c0 - 1e-9).sum(1) - 1), np.arange(self.k)
        s, c = np.clip(t - self.c0[r, n], 0, self.cT[r, n])[:, None], self.c[r, n]
        q = np.einsum("kp,kpj->kj", s ** np.arange(6), c)
        v = np.einsum("kp,kpj->kj", s ** np.arange(5) * np.arange(1, 6), c[:, 1:])
        over = (t - self.c0[r, n] > self.cT[r, n] + 1e-9)[:, None]
        if not acc:
            return q, np.where(over, 0, v)
        return q, np.where(over, 0, v), np.where(over, 0, np.einsum("kp,kpj->kj", s ** np.arange(4) * [2, 6, 12, 20], c[:, 2:]))

    def torque(self, i, v, a):
        """The arm's gravity and inertia, fed forward as in the judge's world. Without it the legs learned a gentler swing than they got."""
        m, d, w = self.m, self.dyn, self.va[ARM]
        d.qpos[:], d.qvel[:], d.qacc[:] = self.d[i].qpos, 0, 0
        d.qvel[w], d.qacc[w] = v, a
        mujoco.mj_kinematics(m, d); mujoco.mj_comPos(m, d); mujoco.mj_crb(m, d); mujoco.mj_comVel(m, d); mujoco.mj_rne(m, d, 1, self.force)
        return self.force[w] + m.dof_armature[w] * a + .15 * np.tanh(v / .1)

    def step(self, act):
        a = np.clip(act, -3, 3)
        self.prev[:], self.last[:] = self.last, a
        q, dq = np.tile(Q0, (self.k, 1)), np.zeros((self.k, 29))
        q[:, LOW] = Q0[LOW] + SCALE * a
        subs, pull = [], []
        for s in range(self.SUB):
            q[:, ARM], dq[:, ARM], ddq = self.ref(self.clock + (s + 1) * self.DT, True)
            pull.append((dq[:, ARM].copy(), ddq))
            subs.append(np.clip(q, self.lo, self.hi) + self.lead * dq)
        for i, d in enumerate(self.d):
            for s in range(self.SUB):
                if s in (0, 2, 4):
                    push = self.torque(i, pull[s][0][i], pull[s][1][i]) / self.kp[ARM]
                d.ctrl[:] = subs[s][i]
                d.ctrl[ARM] += push
                mujoco.mj_step(self.m, d)
            self.read(i)
        self.clock += .02
        self.aq[:], self.adq[:] = self.ref(self.clock)
        self.goal[:, 1] = np.where(self.clock > self.tc + .02, 0, self.goal[:, 1])
        self.t += 1
        for i in np.flatnonzero(self.clock > self.end):
            self.draw(i)
        if self.TOOL == "racket":
            for i in np.flatnonzero((self.rng.random(self.k) < self.DOUBT) & (self.clock < self.tc - .3)):
                self.rethink(i)
        for i in np.flatnonzero(self.rng.random(self.k) < self.PUSH):
            self.d[i].qvel[:6] += self.rng.normal(0, [.12, .12, .05, .3, .3, .3])

    def ttc(self):
        return self.tc - self.clock

    def obs(self):
        S = self.S
        doubt = np.maximum(0, .3 - self.clock)[:, None] * [0, .3] * self.rng.normal(0, 1, (self.k, 2)) * (self.goal != 0)    # early guesses wander
        return observe(S["pos"], S["quat"], S["vel"], S["gyro"], S["q"], S["dq"], self.last, self.goal + doubt, self.ttc(), self.aq, self.adq, self.pq, self.pdq)

    def reward(self):
        S = self.S
        w, x, y, z = S["quat"].T
        up = 1 - 2 * (x * x + y * y)
        yaw = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
        e = np.abs(self.goal - S["pos"][:, :2])
        near = np.exp(-(self.ttc() / .10) ** 2)
        v2, w2 = (S["vel"] ** 2).sum(1), (S["gyro"] ** 2).sum(1)
        place = .8 * (1 - e[:, 1] / .3) + .5 * np.exp(-(e[:, 1] / .06) ** 2) + .4 * np.exp(-(e[:, 0] / .10) ** 2)
        quiet = np.exp(-v2 / .15 ** 2) + np.exp(-w2 / .6 ** 2)
        down = self.fp[:, :, 2] < self.floor()
        slip = (np.linalg.norm(self.fv[:, :, :2], axis=2) * down).sum(1)
        wide = self.fp[:, 0, 1] - self.fp[:, 1, 1]
        r = .3 + self.PLACE * place * (1 + 2 * near) + self.QUIET * quiet * (.3 + 2.5 * near) \
            - 2 * (1 - up) * 5 - 1.0 * yaw ** 2 - .02 * w2 - 8 * (S["pos"][:, 2] - HEIGHT) ** 2 - .15 * slip - 12 * (S["q"][:, 13:15] ** 2).sum(1) \
            - 1.5 * np.maximum(0, .19 - wide) - 1.0 * np.maximum(0, wide - .42) \
            - .02 * ((self.last - self.prev) ** 2).sum(1) - .004 * (self.last ** 2).sum(1) - 2e-4 * (S["dq"][:, LOW] ** 2).sum(1)
        dead = (S["pos"][:, 2] < .55) | (up < .75) | (e.max(1) > 1.0)
        r = np.where(dead, -5.0, r)
        at = np.abs(self.ttc()) < .011
        self.hit = np.where(at, e[:, 1], getattr(self, "hit", np.zeros(self.k)))
        return r * .2, dead, {"official": near * (place + quiet) * .1, "miss_y": self.hit, "yaw": np.abs(yaw)}

    @staticmethod
    def floor():
        return .045


class Bat(Train):
    """The same legs under a full bat swing: variations of swing.json, from a coiled stance, always on the spot."""
    HORIZON = 200
    WIDE, PLACE = 0.0, 1.0
    TOOL, SPREAD = "bat", .11

    def draw(self, i):
        from swing import Swing
        import json
        if not hasattr(self, "sw"):
            self.sw = Swing(json.loads((HERE / "swing.json").read_text())["z"])
        g, s = self.rng, self.sw
        lo, hi = self.lo[ARM], self.hi[ARM]
        self.rest[i] = np.clip(s.back, lo + .05, hi - .05)
        self.pq[i] = np.clip(s.at + g.normal(0, self.SPREAD, 8), lo + .03, hi - .03)
        self.pdq[i] = s.rate + g.normal(0, .3, 8)
        self.clock[i], self.tc[i] = 0, g.uniform(.5, 1.2)
        self.end[i], self.goal[i] = self.tc[i] + g.uniform(1.4, 1.8), 0
        self.pieces(i, s.path(self.tc[i], lo, hi, self.pq[i], self.pdq[i]))

    def step(self, act):
        """The ball strikes back: 3 to 7 N s against the barrel, spread over the tick of contact."""
        for i, d in enumerate(self.d):
            hit = 0 <= self.tc[i] - self.clock[i] < .02 and self.rng.random() < .7
            d.xfrc_applied[self.m.body("tool").id, :3] = np.array([-.9, self.rng.normal(0, .2), -.4]) * self.rng.uniform(3, 7) / .02 if hit else 0
        super().step(act)

    def reward(self):
        """Stay up, let the hips turn into the ball, and above all bring the bat through fast."""
        S = self.S
        w, x, y, z = S["quat"].T
        up, yaw = 1 - 2 * (x * x + y * y), np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
        e = np.linalg.norm(S["pos"][:, :2], axis=1)
        calm = np.exp(-(S["vel"] ** 2).sum(1) / .2 ** 2) + np.exp(-(S["gyro"] ** 2).sum(1) / .8 ** 2)
        early = np.clip(self.ttc() / .3, 0, 1) + np.clip(-self.ttc() - .4, 0, 1)            # calm before the swing and after it
        slip = (np.linalg.norm(self.fv[:, :, :2], axis=2) * (self.fp[:, :, 2] < self.floor())).sum(1)
        r = 1.0 + 1.0 * calm * early + 1.0 * np.exp(-(e / .12) ** 2) - 8 * (1 - up) - .15 * yaw ** 2 - 6 * (S["pos"][:, 2] - HEIGHT) ** 2 - .15 * slip \
            - .02 * ((self.last - self.prev) ** 2).sum(1) - .004 * (self.last ** 2).sum(1) - 2e-4 * (S["dq"][:, LOW] ** 2).sum(1)
        fast, v = np.zeros(self.k), np.zeros(6)
        for i in np.flatnonzero(np.abs(self.ttc()) < .031):                                 # three looks at the bat around contact
            d = self.d[i]
            mujoco.mj_objectVelocity(self.m, d, mujoco.mjtObj.mjOBJ_SITE, self.m.site("sweet").id, v, 0)
            fast[i] = v[3] * .82 + v[5] * .57 - 1.0 * abs(v[4])
        dead = (S["pos"][:, 2] < .55) | (up < .75) | (e > .5)
        self.hit = np.where(np.abs(self.ttc()) < .011, fast, getattr(self, "hit", np.zeros(self.k)))
        return np.where(dead, -8.0, r + .8 * fast) * .2, dead, {"official": fast, "miss_y": self.hit, "yaw": np.abs(yaw)}
