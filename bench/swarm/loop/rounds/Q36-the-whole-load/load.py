"""The full rack: six things of three kinds on rails, and a counter at 0.9 m. Built on Q28's scene; everything is loose and only friction holds it.

Each side of the rack has three things: at 20 cm from the middle a plate or a bowl, 4 to 5 cm further in a plate, and near the middle a cup, upside down.
Plates and bowls stand on their rims between tines. A bowl stands with its base outward. No welds, no equality constraints, no adhesion.

The body gets `observe()`: itself, what its hands feel, and where things are, each place wrong by a fixed amount it isn't told (`doubt`, in metres).
"""
import math
import random
import sys
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "Q28-empty-the-dishwasher"))
import washer                                                       # noqa: E402
from washer import BAD, BAR_Z, COUNTER_EDGE, COUNTER_TOP, DT, EVERY, KD, KP, N_BODY, TRAVEL, model_path      # noqa: E402

G = mujoco.mjtGeom
ROW, CRADLE, WIRE = .20, .06, .004                # the row of things behind the bar; two cross wires carry plates and bowls
HALF_WIDTH, DEPTH = .33, .40
OUTER, INNER, CUP = .20, .155, .06
PLATE_T, CUP_H = .006, .12


def draw(seed):
    r = random.Random(f"load:{seed}")
    bowls = r.choice(((0,), (1,), (0, 1)))
    things = []
    for side in (0, 1):
        sign = (1, -1)[side]
        if side in bowls:
            things.append({"kind": "bowl", "side": side, "y": sign * OUTER, "r": r.uniform(.070, .085), "mass": r.uniform(.25, .60)})
        else:
            things.append(plate(r, side, sign * (INNER + .04)))
        things.append(plate(r, side, sign * (INNER - .005 * (side in bowls))))
        things.append({"kind": "cup", "side": side, "y": sign * CUP, "r": r.uniform(.026, .031), "mass": r.uniform(.15, .35)})
    return {"things": things, "bar": r.uniform(.49, .55), "floor": r.uniform(.22, .28), "friction": r.uniform(.6, 1.0), "rail": r.uniform(8., 16.)}


def order(trial, side):
    """Which thing first. The thumb reaches over two plates that stand together, so the inner one goes first: its fingers fit between them. A bowl has room."""
    a = 3 * side
    return (a, a + 1, a + 2) if trial["things"][a]["kind"] == "bowl" else (a + 1, a, a + 2)


def plate(r, side, y):
    size = r.uniform(.10, .14)
    return {"kind": "plate", "side": side, "y": y, "r": size, "mass": min(1.2, max(.3, .3 + .9 * (size - .10) / .04 + r.uniform(-.2, .2)))}


def rest(t):
    """Height of a thing's middle above the rack's floor."""
    return CUP_H / 2 + .006 if t["kind"] == "cup" else .03 + math.sqrt((t["r"] + WIRE) ** 2 - CRADLE ** 2)


BOWL_H, BOWL_BASE, WALL, PANELS = .032, .035, .0035, 14


def add_thing(s, i, t):
    b = s.worldbody.add_body(name=f"thing{i}")
    b.add_freejoint(name=f"thing{i}")
    white, blue, glass = [.95, .95, .97, 1], [.62, .74, .92, 1], [.95, .72, .45, 1]
    if t["kind"] == "plate":
        b.add_geom(type=G.mjGEOM_CYLINDER, size=[t["r"], PLATE_T, 0], quat=[.70710678, .70710678, 0, 0], mass=t["mass"], rgba=white, condim=4)
    elif t["kind"] == "cup":
        b.add_geom(type=G.mjGEOM_CYLINDER, size=[t["r"], CUP_H / 2, 0], mass=t["mass"], rgba=glass, condim=4)
    else:                                                           # a wide cone of flat panels; its axis is y, its base on the outer side
        out, slope, long = (1, -1)[t["side"]], math.atan2(BOWL_H, t["r"] - BOWL_BASE), math.hypot(BOWL_H, t["r"] - BOWL_BASE)
        mid = (t["r"] + BOWL_BASE) / 2
        b.add_geom(type=G.mjGEOM_CYLINDER, size=[BOWL_BASE + .003, WALL, 0], pos=[0, out * BOWL_H / 2, 0], quat=[.70710678, .70710678, 0, 0], mass=t["mass"] * .25, rgba=blue, condim=4)
        for k in range(PANELS):
            a = 2 * math.pi * k / PANELS
            radial, axis = np.array([math.cos(a), 0, math.sin(a)]), np.array([0, -out, 0.])
            along = radial * math.cos(slope) + axis * math.sin(slope)
            normal = -radial * math.sin(slope) + axis * math.cos(slope)
            R, q = np.stack([along, np.cross(normal, along), normal], 1), np.empty(4)
            mujoco.mju_mat2Quat(q, R.ravel())
            b.add_geom(type=G.mjGEOM_BOX, size=[long / 2, mid * math.tan(math.pi / PANELS) * 1.12, WALL], pos=radial * mid, quat=q, mass=t["mass"] * .75 / PANELS, rgba=blue, condim=4)


def build(trial):
    s = mujoco.MjSpec.from_file(str(model_path()))
    s.option.timestep = DT
    c = s.worldbody.add_body(name="counter")
    c.add_geom(type=G.mjGEOM_BOX, size=[.30, .80, .02], pos=[COUNTER_EDGE + .30, 0, COUNTER_TOP - .02], rgba=[.75, .7, .62, 1])
    r = s.worldbody.add_body(name="rack")
    r.add_joint(name="rail", type=mujoco.mjtJoint.mjJNT_SLIDE, axis=[1, 0, 0], range=[-TRAVEL, .005], limited=True, damping=8, frictionloss=trial["rail"])
    grey, w = [.55, .6, .66, 1], HALF_WIDTH

    def wire(a, b, rad=WIRE):
        r.add_geom(type=G.mjGEOM_CAPSULE, fromto=[*a, *b], size=[rad, 0, 0], rgba=grey, mass=.05)
    r.add_geom(type=G.mjGEOM_BOX, size=[DEPTH / 2, w, .005], pos=[DEPTH / 2, 0, 0], rgba=grey, mass=1.5)
    wire((0, -w, BAR_Z), (0, w, BAR_Z), .007)
    for y in (-w, w):
        wire((0, y, 0), (0, y, BAR_Z))
        wire((0, y, BAR_Z), (DEPTH, y, BAR_Z))
        wire((DEPTH, y, 0), (DEPTH, y, BAR_Z))
    for sign in (-1, 1):
        for dx in (-CRADLE, CRADLE):
            wire((ROW + dx, sign * .11, .03), (ROW + dx, sign * w, .03))
    for t in trial["things"]:
        if t["kind"] == "cup":                                      # four pegs keep a cup from sliding
            for k in range(4):
                a = math.pi / 4 + k * math.pi / 2
                x, y = ROW + (t["r"] + .012) * math.cos(a), t["y"] + (t["r"] + .012) * math.sin(a)
                wire((x, y, 0), (x, y, .025))
            continue
        half = PLATE_T if t["kind"] == "plate" else BOWL_H / 2 + WALL
        for dx in (-CRADLE, CRADLE):
            lean = .035 * (1, -1)[t["side"]] if t["kind"] == "bowl" else 0          # room behind a bowl, so that it leans back
            for dy in (-half - .0065 + min(0, lean), half + .0065 + max(0, lean)):
                wire((ROW + dx, t["y"] + dy, 0), (ROW + dx, t["y"] + dy, .10))
    for i, t in enumerate(trial["things"]):
        add_thing(s, i, t)
    m = s.compile()
    act = {m.actuator(i).name: i for i in range(m.nu)}
    order = washer._model()[1]
    kp, kd = np.array(KP), np.array(KD)
    kp[:15], kd[:15] = 250., 20.
    kp[15:N_BODY], kd[15:N_BODY] = 60., 6.
    aa = np.array([act[n] for n in order])
    m.actuator_gainprm[:] = 0
    m.actuator_gainprm[aa, 0] = kp
    m.actuator_biastype[:] = mujoco.mjtBias.mjBIAS_AFFINE
    m.actuator_biasprm[:] = 0
    m.actuator_biasprm[aa, 1], m.actuator_biasprm[aa, 2] = -kp, -kd
    m.actuator_ctrllimited[:], m.actuator_forcelimited[:] = 0, 1
    m.geom_friction[:, 0] = trial["friction"]
    assert m.neq == 0
    return m, order, aa


def wrong(seed, cm):
    """One fixed error per place, each within `cm` either way."""
    r = random.Random(f"wrong:{seed}")
    e = lambda: np.array([r.uniform(-cm, cm) for _ in range(3)]) / 100        # noqa: E731
    out = {"rack": e(), "counter": e()}
    out["rack"][1] = out["counter"][1] = 0.
    out["things"] = [e() * [1, 1, 0] for _ in range(6)]
    return out


class Load:
    def __init__(self, seed, doubt=0., limit=240.):
        self.seed, self.trial, self.doubt = seed, draw(seed), wrong(seed, doubt)
        self.m, self.names, self.aa = build(self.trial)
        m, t = self.m, self.trial
        self.d = d = mujoco.MjData(m)
        self.qa = np.array([m.joint(n).qposadr[0] for n in self.names])
        self.va = np.array([m.joint(n).dofadr[0] for n in self.names])
        self.lo, self.hi = m.jnt_range[[m.joint(n).id for n in self.names]].T
        self.hand = [m.body(f"{s}_wrist_yaw_link").id for s in ("left", "right")]
        self.arm = [[m.joint(n).id for n in self.names[15 + 7 * k:22 + 7 * k]] for k in (0, 1)]
        self.links = [[self.hand[k], *(m.body(f"{s}_hand_{n}_link").id for n in ("thumb_1", "thumb_2", "middle_0", "middle_1", "index_0", "index_1"))] for k, s in enumerate(("left", "right"))]
        self.pelvis = m.body("pelvis").id
        self.feet = [m.body(f"{x}_ankle_roll_link").id for x in ("left", "right")]
        self.foot_bodies = set(self.feet) | {m.body(f"{x}_ankle_pitch_link").id for x in ("left", "right")}
        self.robot = set(range(1, m.body("counter").id))
        self.rack, self.counter = m.body("rack").id, m.body("counter").id
        self.things = [m.body(f"thing{i}").id for i in range(6)]
        d.qpos[:] = 0
        root = m.jnt_qposadr[0]
        d.qpos[root + 2], d.qpos[root + 3] = .79, 1.
        mujoco.mj_kinematics(m, d)
        self.x0 = float(d.xpos[self.feet].mean(0)[0])
        m.body_pos[self.rack] = [self.x0 + t["bar"], 0, t["floor"]]
        m.body_pos[self.counter] = [self.x0, 0, 0]
        for i, q in enumerate(t["things"]):
            a = m.joint(f"thing{i}").qposadr[0]
            d.qpos[a:a + 7] = [self.x0 + t["bar"] + ROW, q["y"], t["floor"] + rest(q) + .001, 1, 0, 0, 0]
        mujoco.mj_forward(m, d)
        self.rail = m.joint("rail")
        self.t, self.ticks = 0, int(round(limit / DT))
        self.fell, self.broke, self.why = False, False, ""

    def touch(self, side):
        """Newtons on the palm, the two thumb links and the four finger links."""
        d, f, out = self.d, np.zeros(6), np.zeros(7)
        where = {b: i for i, b in enumerate(self.links[side])}
        for i in range(d.ncon):
            for b in self.m.geom_bodyid[d.contact.geom[i]]:
                if int(b) in where:
                    mujoco.mj_contactForce(self.m, d, i, f)
                    out[where[int(b)]] += f[0]
        return out

    def observe(self, side, feel=True):
        d, off = self.d, [self.x0, 0, 0]
        rack = d.xpos[self.rack] - off + self.doubt["rack"]
        return {"t": self.t * DT, "side": side, "x0": self.x0, "wrist": d.xpos[self.hand[side]].copy(), "R": d.xmat[self.hand[side]].reshape(3, 3).copy(),
                "axes": d.xaxis[self.arm[side]].copy(), "anchors": d.xanchor[self.arm[side]].copy(), "q": d.qpos[self.qa].copy(),
                "torque": d.actuator_force[self.aa].copy(), "touch": self.touch(side) if feel else np.zeros(7), "weight": float(d.subtree_com[1][0] - d.xpos[self.feet].mean(0)[0]),
                "bar": rack + [0, 0, BAR_Z], "counter": np.array([COUNTER_EDGE, 0, COUNTER_TOP]) + self.doubt["counter"],
                "things": [d.xpos[b] - off + self.doubt["rack"] + e for b, e in zip(self.things, self.doubt["things"])]}

    def step(self, q):
        d, m = self.d, self.m
        d.ctrl[self.aa] = np.clip(q, self.lo, self.hi)
        mujoco.mj_step(m, d, EVERY)
        self.t += EVERY
        if any(d.warning[k].number for k in BAD):
            self.broke, self.why = True, "the physics broke"
            return False
        if d.xpos[self.pelvis][2] < .30 or d.xmat[self.pelvis][8] < .2:
            self.fell, self.why = True, "toppled"
        g = m.geom_bodyid[d.contact.geom[:d.ncon]]
        for a, b in g[(g == 0).any(1)]:
            if max(a, b) in self.robot and max(a, b) not in self.foot_bodies:
                self.fell, self.why = True, "touched the floor"
        return self.t < self.ticks and not self.fell

    # facts for scoring
    def out(self):
        return float(-self.d.qpos[self.rail.qposadr[0]])

    def touching(self, a, who):
        g = self.m.geom_bodyid[self.d.contact.geom[:self.d.ncon]]
        return bool((((g[:, 0] == a) & np.isin(g[:, 1], list(who))) | ((g[:, 1] == a) & np.isin(g[:, 0], list(who)))).any())

    def upright(self, i):
        """Degrees between a thing's axis and straight up: a bowl on its base and a cup upside down count as 0, a plate either way up."""
        R, t = self.d.xmat[self.things[i]].reshape(3, 3), self.trial["things"][i]
        c = {"cup": R[2, 2], "plate": abs(R[2, 1]), "bowl": -(1, -1)[t["side"]] * R[2, 1]}[t["kind"]]
        return math.degrees(math.acos(min(1., max(-1., float(c)))))

    def where(self, i):
        """'rack', 'counter' (standing there, still, nobody holding it), 'held', or 'lost'."""
        b, d = self.things[i], self.d
        if self.touching(b, self.links[0] + self.links[1]):
            return "held"
        if d.xpos[b][2] > COUNTER_TOP - .005 and self.upright(i) < 6 and np.abs(d.cvel[b]).max() < .1:
            return "counter"
        z = d.xpos[b][2] - self.trial["floor"] - rest(self.trial["things"][i])
        rack = self.x0 + self.trial["bar"] - self.out()
        return "rack" if abs(z) < .03 and 0 < d.xpos[b][0] - rack < DEPTH else "lost"

    def standing(self):
        return bool(self.d.xpos[self.pelvis][2] > .72 and self.d.xmat[self.pelvis][8] > .95)
