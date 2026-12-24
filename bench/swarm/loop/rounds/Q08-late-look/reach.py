"""Reach out and touch: the kitchen champion's legs, arm servo and IK against a real object, with an eye that is late and a body that
misjudges itself. Which frames to use, and when they were taken, is all that differs between the arms.

    python reach.py --set main --trials 60 --out runs/main.jsonl        # every arm on every trial, on all cores
    python reach.py --set main --seed 12 --arms early --trials 1        # one trial, printed

Each trial is simulated once up to the start of the reach. Then every arm carries on from that same instant in its own process, so
the pairs share the object, the errors, the sway, and all frames up to there.
"""
import argparse
import json
import math
import os
import sys
import tempfile
import time
from multiprocessing import Pool
from pathlib import Path

import mujoco
import numpy as np

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
BENCH = next(p for p in HERE.parents if (p / "kitchen60").is_dir())
BODY = BENCH / "kitchen60/runs/2-unknown-k54/body"
sys.path[:0] = [str(BENCH / "swarm/sensors"), str(BODY)]

import manip                                                # noqa: E402
import plain_kitchen as pk                                  # noqa: E402
import robot_core as rc                                     # noqa: E402
from vision import CAM_POS, CAM_ROT, CX, CY, FOCAL          # noqa: E402

DT, FRONT, TOP = rc.DT, -pk.DEPTH, pk.TOP
manip.TOOLS["fingertip"] = (0.216, 0.002, 0.0285)           # the end of the pointing index finger, measured on the model
TALL = {"can": 0.0, "carton": 0.02, "bottle": -0.02, "cup": 0.0}     # what can fall over, and how far from its middle to touch it
CAM_BACK = np.array(CAM_ROT)
TORSO_LOW = 0.010               # m: Menagerie's torso frame lies this far below the one the champion's camera pose is written in

FRAME = 50                      # ticks between frames: 10 Hz, as on the kitchen's wire
REACH_T, BACK = 1.5, 0.24       # s and m of the nominal reach
EARLY, PRE, LATE = 8, 2, 6      # frames of the one early look; of the late look before the reach, and late in it
LATE_AT, SLOW = 0.60, 0.4       # share of the reach clock at which the late look starts, and the pace while it lasts
CORRECT = 0.10                  # m/s the aim may shift
MEAN_DELAY = 0.165              # the fixed clock's belief: the middle of 30 to 300 ms
HIT, TILT, SHOVED = 0.015, math.radians(30), 0.05
NOTICE = 0.10                   # s from first contact until the hand stops pushing
NOISE = {"joint": 0.012, "rot": 0.012, "shift": 0.003, "drift": 0.002, "sway": 0.008, "px": 1.5, "depth": 0.008}
ASSUMED = 1.25                  # the filter believes the errors to be this many times NOISE, whatever they are
SETS = {                        # delay (s), jitter sd (s), error factor, first seed
    "main": ((0.03, 0.30), (0.0, 0.035), (0.5, 2.0), 510_000),
    "slow_camera": ((0.30, 0.30), (0.0, 0.035), (0.5, 2.0), 610_000),
    "small_errors": ((0.03, 0.30), (0.0, 0.035), (0.2, 0.2), 710_000),
}
ARMS = {                        # frames, clock
    "early": ("early", "fixed"), "early_no_hand": ("early_no_hand", "stamped"),
    "late_fixed": ("late", "fixed"), "late_estimated": ("late", "estimated"), "late_stamped": ("late", "stamped"),
    "late_blank": ("blank", "stamped"), "late_no_hand": ("no_hand", "stamped"),
    "late_measured": ("late", "measured"), "rival_measured": ("all", "measured"),       # one delay, measured beforehand; the jitter stays unknown
    "rival_fixed": ("all", "fixed"), "rival_estimated": ("all", "estimated"), "rival_stamped": ("all", "stamped"),
}


# ------------------------------------------------------------------ the scene
def scene(seed, target=None):
    """Drop-in for plain_kitchen.build: a counter, a riser with the target on it, a neighbour beside it, two posts to steer by."""
    r = np.random.default_rng([seed, 41])
    s = mujoco.MjSpec.from_file(pk.g1_xml())
    for k in list(s.keys) + list(s.actuators):
        s.delete(k) if hasattr(s, "delete") else k.delete()
    w = s.worldbody
    s.option.timestep, s.option.solver, s.option.iterations = DT, mujoco.mjtSolver.mjSOL_NEWTON, 30

    def box(name, lo, hi):
        lo, hi = np.array(lo, float), np.array(hi, float)
        w.add_geom(name=name, type=pk.BOX, size=((hi - lo) / 2).tolist(), pos=((hi + lo) / 2).tolist())

    w.add_geom(name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[0, 0, 0.05])
    box("wall", (-2, 0, 0), (2, 0.1, 2.5))
    box("counter", (-1.4, FRONT, TOP - 0.04), (1.4, 0, TOP))
    box("carcass", (-1.4, FRONT + 0.03, 0), (1.4, 0, TOP - 0.04))
    side = "l" if seed % 2 else "r"
    out = 1 if side == "r" else -1
    kind, riser = list(TALL)[r.integers(4)], (0.0, 0.07, 0.14)[seed // 2 % 3]
    x, y = out * r.uniform(0.02, 0.20), FRONT + r.uniform(0.10, 0.17)
    if riser:
        box("riser", (x - 0.25, y - 0.055, TOP), (x + 0.25, y + 0.055, TOP + riser))
    marks = [(x - 0.27 + r.uniform(-0.03, 0.03), FRONT + 0.28, TOP + 0.17), (x + 0.27 + r.uniform(-0.03, 0.03), FRONT + 0.30, TOP + 0.12)]
    for i, p in enumerate(marks):
        w.add_geom(name=f"mark_{i}", type=pk.CYL, size=[0.012, (p[2] - TOP) / 2, 0], pos=[p[0], p[1], (p[2] + TOP) / 2])
    beside = r.choice((-1, 1)) * r.uniform(0.11, 0.16)
    for i, (k, px, py) in enumerate(((kind, x, y), (list(TALL)[r.integers(4)], x + beside, y + r.uniform(-0.01, 0.01)))):
        geoms, mass, half = pk.THINGS[k]
        a = r.uniform(-0.15, 0.15)
        b = w.add_body(name=f"thing_{i}", pos=[px, py, TOP + riser + half + 0.001], quat=[math.cos(a / 2), 0, 0, math.sin(a / 2)])
        b.add_freejoint()
        for j, (t, size, p, q) in enumerate(geoms):
            b.add_geom(name=f"thing_{i}_{j}", type=t, size=list(size), pos=list(p), quat=list(q or (1, 0, 0, 0)), mass=mass / len(geoms),
                       friction=[0.8, 0.005, 0.0002], condim=4)
    for j in s.joints:
        if j.name in pk._INDEX:
            i = pk._INDEX[j.name]
            j.armature, j.frictionloss, j.damping = (pk.KP[i] / 3947.84, 0.1, 0.05) if i < 29 else (0.0008, 0.01, 0.02)
    for i, n in enumerate(pk.joint_names()):
        s.add_actuator(name=n, target=n, trntype=mujoco.mjtTrn.mjTRN_JOINT, forcelimited=1, forcerange=[-pk.EFFORT[i], pk.EFFORT[i]])
    depth = pk.THINGS[kind][0][0][1][1 if kind == "carton" else 0]
    entry = r.uniform(-0.09, 0.09), r.uniform(-0.02, 0.05)              # where the hand waits, beside and above the straight line
    return s.compile(), {"sink": (9.0, 9.0), "front": FRONT, "target": kind, "side": side, "spawn": (x - out * r.uniform(0.02, 0.14), y - r.uniform(0.46, 0.50)),
                         "touch": (0.0, -depth, TALL[kind]), "marks": marks, "entry": entry, "riser": riser}


# ------------------------------------------------------------------ what the robot is told: the truth, bent
class World(pk.PlainKitchen):
    def __init__(self, seed, delay, jitter, factor, **knobs):
        pk.build = scene
        super().__init__(seed, supine=False)
        r = self.rng = np.random.default_rng([seed, 43])
        k = {**{n: v * (1 if n in ("px", "depth") else factor) for n, v in NOISE.items()}, **knobs}
        self.k, self.side = k, self.scene["side"]
        self.arm_ids, self.link = manip.ARM[self.side], self.hands[self.side == "r"]
        self.bias = np.zeros(43)
        self.bias[15:29] = r.normal(0, k["joint"], 14)                  # reported = true + bias
        turn = r.normal(0, k["rot"], 3)
        self.cam_R, self.cam_t = CAM_BACK @ rodrigues(turn), r.normal(0, k["shift"], 3) + (0, 0, TORSO_LOW - k.get("camera_low", 0.0))
        self.wander, self.speed, self.last_tip = np.zeros(3), 0.0, None
        self.delay, self.jitter = delay, jitter
        self.push = [(a * r.uniform(0, k.get("push", 8.0)), 2 * math.pi * r.uniform(0.3, 0.9), r.uniform(0, 6.28)) for a in (1.0, 1.0)]
        self.torso, self.tool = pk.body_id(self.m, "torso_link"), np.array(manip.tool_offset("fingertip", self.side))
        self.target, self.frames = self.d.xpos[self.things[0]] + self.d.xmat[self.things[0]].reshape(3, 3) @ self.scene["touch"], []
        self.rest = [(self.d.xpos[b].copy(), self.d.xmat[b].reshape(3, 3).copy()) for b in self.things]
        self.first, self.poses = None, {}
        self.hand_bodies = {b for b in range(self.m.nbody) if self.m.body(b).name.startswith(("left_hand", "left_wrist") if self.side == "l" else ("right_hand", "right_wrist"))}

    def tip(self):
        return self.d.xpos[self.link] + self.d.xmat[self.link].reshape(3, 3) @ self.tool

    def tell(self, act=None):
        """One tick: commands in the robot's own joint readings, state with its errors, and a frame every FRAME ticks."""
        if act:
            act = dict(act, q=(np.asarray(act["q"], float) - self.bias).tolist())
        t = self.tick * DT
        self.d.xfrc_applied[self.torso, :2] = [a * math.sin(w * t + p) for a, w, p in self.push]
        state = self.step(act)
        tip = self.tip()
        self.speed = 0.0 if self.last_tip is None else 0.98 * self.speed + 0.02 * float(np.linalg.norm(tip - self.last_tip)) / DT
        self.last_tip = tip
        self.wander += self.rng.normal(0, math.sqrt((self.k["drift"] ** 2 + (self.k["sway"] * self.speed) ** 2) * DT), 3)
        state["body"]["pelvis_pos"] = [a + b for a, b in zip(state["body"]["pelvis_pos"], self.wander)]
        state["motors"]["q"] = [a + b for a, b in zip(state["motors"]["q"], self.bias)]
        if self.tick % 5 == 0:
            self.poses[self.tick // 5] = (state["motors"]["q"], state["body"]["pelvis_quat"], state["body"]["pelvis_pos"])
        if self.tick % FRAME == 0:
            self.shoot()
        if self.first is None:
            self.feel()
        return state

    def shoot(self):
        """Target, two marks and the fingertip as (u, v, depth), or None where the camera can't see them."""
        m, d, r = self.m, self.d, self.rng
        T = d.xmat[self.torso].reshape(3, 3)
        R, C = T @ self.cam_R, d.xpos[self.torso] + T @ CAM_POS + T @ self.cam_t
        noise, late, dets, g = r.normal(size=(4, 3)), r.normal(), [], np.zeros(1, np.int32)
        for p, n, slack in zip((self.target, *self.scene["marks"], self.tip()), noise, (0.01, 0.03, 0.03, 0.03)):
            q = R.T @ (np.asarray(p) - C)
            far = np.linalg.norm(q)
            z = None
            if q[2] < -0.1:
                z = project(q) + n * (self.k["px"], self.k["px"], self.k["depth"])
                hit = mujoco.mj_ray(m, d, C, R @ q / far, pk.VISIBLE, 1, self.torso, g)      # its own housing does not block a lens
                if not (4 < z[0] < 316 and 4 < z[1] < 236) or 0 <= hit < far - slack:
                    z = None
            dets.append(z)
        lag = max(0.02, self.delay + self.jitter * late)
        self.frames.append({"tick": self.tick, "due": self.tick + round(lag / DT), "dets": dets, "speed": self.speed})

    def feel(self):
        """The first time any part of the working hand meets the target."""
        d, thing = self.d, self.things[0]
        for i in range(d.ncon):
            c = d.contact[i]
            a, b = self.m.geom_bodyid[c.geom1], self.m.geom_bodyid[c.geom2]
            if c.dist < 0 and thing in (a, b) and (a if b == thing else b) in self.hand_bodies:
                self.first = {"tick": self.tick, "off": (c.pos - self.target).round(4).tolist(), "by": self.m.body(a if b == thing else b).name}
                return

    def upset(self):
        """How many of the two objects were knocked over, pushed away or dropped."""
        n = 0
        for b, (p, R) in zip(self.things, self.rest):
            up = self.d.xmat[b].reshape(3, 3)[2, 2]
            n += bool(math.acos(np.clip(up, -1, 1)) > TILT or np.linalg.norm(self.d.xpos[b] - p) > SHOVED)
        return n


def rodrigues(v):
    a = np.linalg.norm(v)
    K = cross_mat(v / a) if a > 1e-12 else np.zeros((3, 3))
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def cross_mat(v):
    return np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])


def project(q):
    return np.array([CX - FOCAL * q[0] / q[2], CY + FOCAL * q[1] / q[2], -q[2]])


# ------------------------------------------------------------------ what the robot believes
class Look:
    """Reported posture at one moment: where the camera and the fingertip should be, and how the fingertip moves with each arm joint."""

    def __init__(self, pose, side):
        kin = rc.Kin(*pose)
        T = np.array(kin.rot("torso"))
        self.R, self.C = T @ CAM_BACK, np.array(kin.point("torso", CAM_POS))
        self.T, tool = T, manip.tool_offset("fingertip", side)
        self.tip = np.array(kin.point(manip.LINK[side], tool))
        self.J = np.array(kin.jac(manip.LINK[side], manip.ARM[side], tool)[0])


class Belief:
    """Kalman filter over target 0-2, marks 3-8, camera turn 9-11 and shift 12-14, joint offsets 15-21 (true minus reported)."""

    def __init__(self, hand=True):
        k = {n: v * ASSUMED for n, v in NOISE.items()}
        self.k, self.hand, self.tick = k, hand, None
        self.x = np.zeros(22)
        self.P = np.diag([1.0] * 9 + [k["rot"] ** 2] * 3 + [k["shift"] ** 2] * 3 + [k["joint"] ** 2] * 7)
        self.common = np.zeros((22, 22))
        for i in range(3):
            idx = [i, 3 + i, 6 + i]
            self.common[np.ix_(idx, idx)] = 1.0                          # odometry drift moves all three points alike

    def ready(self):
        return self.tick is not None and np.trace(self.P[:3, :3]) < 0.1

    def drift(self, tick, speed):
        if self.tick is not None and tick > self.tick:
            self.P = self.P + self.common * (self.k["drift"] ** 2 + (self.k["sway"] * speed) ** 2) * (tick - self.tick) * DT
        self.tick = tick if self.tick is None else max(tick, self.tick)

    def innovation(self, dets, look, swing=None):
        """-> (error, H, R diagonal). swing: metres each point may have moved in the picture because the clock is unsure."""
        e, H, N = [], [], []
        for i, z in enumerate(dets):
            if z is None or i == 3 and not self.hand:
                continue
            point = look.tip + look.J @ self.x[15:] if i == 3 else self.x[3 * i:3 * i + 3]
            if i < 3 and self.P[3 * i, 3 * i] > 0.5:                    # first sight of it: start where the picture says
                q = np.array([-(z[0] - CX) * -z[2] / FOCAL, (z[1] - CY) * -z[2] / FOCAL, -z[2]])
                point = self.x[3 * i:3 * i + 3] = look.C + look.R @ q
            turn, shift = self.x[9:12], look.T.T @ (point - look.C) - self.x[12:15]
            p = CAM_BACK.T @ shift
            q = p + np.cross(p, turn)
            a, b, c = q
            D = np.array([[-FOCAL / c, 0, FOCAL * a / c ** 2], [0, FOCAL / c, -FOCAL * b / c ** 2], [0, 0, -1.0]])
            G = D @ (np.eye(3) - cross_mat(turn)) @ CAM_BACK.T
            h = np.zeros((3, 22))
            if i == 3:
                h[:, 15:] = G @ look.T.T @ look.J
            else:
                h[:, 3 * i:3 * i + 3] = G @ look.T.T
            h[:, 9:12], h[:, 12:15] = D @ cross_mat(p), -G
            s = 0.0 if swing is None else swing[i]
            e.append(z - project(q))
            H.append(h)
            N += [self.k["px"] ** 2 + (FOCAL * s / c) ** 2] * 2 + [self.k["depth"] ** 2 + s ** 2]
        return (np.concatenate(e), np.concatenate(H), np.array(N)) if e else None

    def see(self, dets, look, tick, speed, swing=None):
        self.drift(tick, speed)
        got = self.innovation(dets, look, swing)
        if got is None:
            return
        e, H, N = got
        PH = self.P @ H.T
        K = np.linalg.solve(H @ PH + np.diag(N), PH.T).T
        self.x = self.x + K @ e
        A = np.eye(22) - K @ H
        self.P = A @ self.P @ A.T + (K * N) @ K.T

    def fits(self, dets, look):
        """Log-likelihood of these detections had the frame been taken in this posture."""
        e, H, N = self.innovation(dets, look)
        S = H @ self.P @ H.T + np.diag(N)
        return -0.5 * float(e @ np.linalg.solve(S, e)) - 0.5 * np.linalg.slogdet(S)[1]

    def aim(self, look):
        """Where to send the fingertip, by the robot's own reckoning, so that the real one arrives at the target."""
        return self.x[:3] - look.J @ self.x[15:]


class Eye:
    """Turns arriving frames into (dets, capture tick, clock doubt in s) for the chosen clock."""
    LAGS = np.arange(0.02, 0.401, 0.01)
    SPREAD = 0.025                                                      # s one frame may stray from the usual delay

    def __init__(self, side):
        self.side, self.belief, self.log_d = side, Belief(), np.zeros(len(self.LAGS))
        self.stray = np.exp(-0.5 * ((self.LAGS[:, None] - self.LAGS[None]) / self.SPREAD) ** 2)
        self.looks, self.answers = {}, {}

    def look(self, poses, tick):
        k = max(min(poses), min(tick // 5, max(poses)))
        if k not in self.looks:
            self.looks[k] = Look(poses[k], self.side)
        return self.looks[k]

    def estimate(self, f, poses):
        """Compare the picture with the posture at every possible capture time. The usual delay is learned over all frames, and each
        frame may stray a little from it. Frames taken while nothing moves say nothing, and change nothing."""
        if f["tick"] in self.answers:
            return self.answers[f["tick"]]
        ticks = [f["due"] - round(l / DT) for l in self.LAGS]
        usual = np.exp(self.log_d - self.log_d.max())
        if self.belief.ready() and any(z is not None for z in f["dets"]):
            L = np.array([self.belief.fits(f["dets"], self.look(poses, t)) for t in ticks])
            L = np.exp(0.5 * (L - L.max()))                             # halved: the filter's own model is only nearly right
            self.log_d += np.log(self.stray @ L / self.stray.sum(1) + 1e-9)
            usual = np.exp(self.log_d - self.log_d.max())
        else:
            L = np.ones(len(self.LAGS))
        p = L * (self.stray @ usual)
        p /= p.sum()
        lag = float(p @ self.LAGS)
        sd = math.sqrt(float(p @ (self.LAGS - lag) ** 2) + 0.005 ** 2)
        tick = f["due"] - round(lag / DT)
        look = self.look(poses, tick)
        self.belief.see(f["dets"], look, tick, 0.1, self.swing(poses, tick, sd))
        self.answers[f["tick"]] = tick, sd
        return tick, sd

    def swing(self, poses, tick, sd):
        """How far each point slides past the camera in sd seconds (m, at arm's length)."""
        a, b = self.look(poses, tick - 10), self.look(poses, tick + 10)
        rel = [look.R.T @ (look.tip - look.C) for look in (a, b)]
        turn = float(np.linalg.norm(a.R - b.R)) / math.sqrt(2) * 0.6 + float(np.linalg.norm(a.C - b.C))
        v = 1 / (20 * DT)
        return [turn * v * sd] * 3 + [float(np.linalg.norm(rel[1] - rel[0])) * v * sd]


# ------------------------------------------------------------------ one trial
class Robot:
    """The champion's servo and planted legs, without its task machine."""

    def __init__(self, world):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            spec = f.name
        world.spec(spec)
        rc.SPEC_PATHS = (spec,)
        from bus import Ctx
        from stance import Plant
        self.ctx, self.world = Ctx(None), world
        os.unlink(spec)
        self.legs, self.servo = Plant(self.ctx), manip.ManipServo(self.ctx.robot)
        self.state = world.tell()
        self.ctx.senses.derive(self.state)

    def tick(self):
        s, state, ctx = self.servo, self.state, self.ctx
        cmd = s.step(state, ctx.senses.kin)
        q, kp, kd = self.legs.stand(state, cmd["q"][12:29], s.h - 0.76, s.lean[1], s.bow, s.tall, -s.lean[0])
        for j in range(12):
            cmd["q"][j], cmd["kp"][j], cmd["kd"][j] = q[j], kp[j], kd[j]
        act = ctx.robot.act(cmd["q"], cmd["kp"], cmd["kd"], state["motors"]["q"], state["motors"]["dq"])
        act["tau"] = cmd["tau"]
        self.state = self.world.tell(act)
        ctx.senses.derive(self.state)


def conditions(name, seed, over=None):
    d, j, f, _ = SETS[name]
    r = np.random.default_rng([seed, 47])
    return {"delay": float(r.uniform(*d)), "jitter": float(r.uniform(*j)), "factor": float(r.uniform(*f)), **(over or {})}


def prepare(name, seed, over=None):
    """Up to the instant the reach may start: hand raised, standing still, frames coming in."""
    w = World(seed, **conditions(name, seed, over))
    bot, sc, eye = Robot(w), w.scene, Eye(w.side)
    rough = w.target + w.rng.normal(0, 0.03 / math.sqrt(3), 3)          # an earlier glance: good enough to raise the hand to
    out = 1 if w.side == "r" else -1
    step = {"o": [out * 0.1, 0.35, 0.0], "tool": "fingertip", "w": [1, 1, 1, .1, .1, .1]}
    bot.servo.start({"id": "touch", "side": w.side, "h": 0.75, "steps": [
        {"park": "lift", "t": 0.9, "hand": "point"}, {**step, "to": [sc["entry"][0], -BACK, sc["entry"][1]], "t": 1.4, "need": 0.02}, {"hold": 9.0}]},
        rc.Frame(*rough, 0.0), bot.state)
    done = 0
    held = None
    while True:
        bot.tick()
        while done < len(w.frames) and w.frames[done]["due"] <= w.tick:
            eye.estimate(w.frames[done], w.poses)
            done += 1
        if bot.servo.i == 2 and held is None:
            held = w.tick
        if held and w.tick >= held + round(1.3 / DT):
            return w, bot, eye
        if w.fallen or w.tick > 4000:
            return None


def reach(arm, w, bot, eye):
    """One arm's reach from the shared start -> what came of it."""
    frames, clock = ARMS[arm]
    start, belief, servo = w.tick, Belief(hand=not frames.endswith("no_hand")), bot.servo
    late, used, errs = 0, 0, []

    def take(f):
        nonlocal used
        used += 1
        if clock == "stamped":
            at, sd = f["tick"], 0.0
        elif clock in ("fixed", "measured"):
            at = f["due"] - round((MEAN_DELAY if clock == "fixed" else w.delay) / DT)
            sd = (0.08 if clock == "fixed" else 0.02) if frames == "all" else 0.0
        else:
            at, sd = eye.estimate(f, w.poses)
        errs.append((f["tick"] - at) * DT)
        belief.see(f["dets"], eye.look(w.poses, at), at, servo_speed(w, at), eye.swing(w.poses, at, sd) if sd else None)

    here = sorted((f for f in w.frames if f["due"] <= start), key=lambda f: f["due"])
    for f in here[{"early": -EARLY, "early_no_hand": -EARLY, "all": 0}.get(frames, -PRE):]:
        take(f)
    seen = {f["tick"] for f in here}
    look = Look(w.poses[max(w.poses)], w.side)
    if not belief.ready():                                              # the target was hidden in all of them: go by the earlier glance
        belief.x[:3] = servo.frame.x, servo.frame.y, servo.frame.z
    f0 = np.array([servo.frame.x, servo.frame.y, servo.frame.z])
    goal = belief.aim(look) - f0
    step = {"tool": "fingertip", "w": [1, 1, 1, .1, .1, .1]}
    servo.skill = dict(servo.skill, steps=servo.skill["steps"][:3] + [
        {**step, "to": [0, -0.015, 0], "t": REACH_T, "need": 0.012, "wait": 0.3}, {**step, "probe": [0, 0.06, 0], "v": 0.06, "f": 99.0}, {"hold": 0.1}])
    servo._next(bot.state)                                              # yaw is 0, so the fixture axes are the world's
    servo.p0 = [a - b for a, b in zip(servo.p_ref, goal)]
    servo.p_ref, servo.offset = list(servo.p0), list(goal)
    touched = None
    while w.tick < start + round(6.0 / DT):
        phase = servo.t / REACH_T if servo.i == 3 else 1.0
        slow = frames in ("late", "blank", "no_hand") and phase >= LATE_AT and late < LATE and servo.i == 3
        n = len(w.frames)
        before = servo.t, servo.i
        bot.tick()
        if slow and servo.i == before[1]:
            servo.t -= DT * (1 - SLOW)
        if len(w.frames) > n and slow:
            w.frames[-1]["late"] = True
            late += 1
        for f in w.frames[-8:]:
            if f["due"] <= w.tick and f["tick"] not in seen:
                seen.add(f["tick"])
                if clock == "estimated":
                    eye.estimate(f, w.poses)                            # the clock may watch every frame; the aim only its own
                if frames == "all" or frames in ("late", "no_hand") and f.get("late"):
                    take(f)
        if w.tick % 10 == 0 and frames in ("late", "no_hand", "all") and belief.ready():
            goal = belief.aim(Look(w.poses[max(w.poses)], w.side)) - f0
        gap = goal - servo.offset
        far = float(np.linalg.norm(gap))
        if far > 1e-9:
            servo.offset = [a + g * min(1.0, CORRECT * DT / far) for a, g in zip(servo.offset, gap)]
        if w.first and touched is None and w.tick >= w.first["tick"] + round(NOTICE / DT):
            touched = w.first["tick"]
            servo.skill["steps"] = servo.skill["steps"][:servo.i + 1] + [{"by": [0, -0.08, 0.0], "t": 0.6, "tool": "fingertip"}, {"hold": 9.0}]
            servo.p_ref = [m - o for m, o in zip(servo.meas, servo.offset)]
            servo._next(bot.state)
            goal = np.array(servo.offset)
            frames = "blank"
        if touched and w.tick > touched + round(0.8 / DT) or w.fallen or servo.i == 5 and touched is None and servo.done:
            break
    off = w.first and w.first["off"]
    miss = off and float(np.linalg.norm(off))
    upset = w.upset()
    return {"arm": arm, "touch": bool(off and miss <= HIT), "hit": bool(off and miss <= HIT and not upset and not w.fallen), "upset": upset, "fell": bool(w.fallen),
            "miss_mm": off and round(miss * 1000, 1), "off": off, "by": w.first and w.first["by"], "time": round(((touched or w.tick) - start) * DT, 3), "used": used,
            "clock_ms": round(1000 * float(np.mean(np.abs(errs))), 1) if errs else None}


def servo_speed(w, tick):
    a, b = w.poses.get(tick // 5 - 4), w.poses.get(tick // 5)
    if a is None or b is None:
        return 0.0
    s, tool = w.side, manip.tool_offset("fingertip", w.side)
    return math.dist(rc.Kin(*a).point(manip.LINK[s], tool), rc.Kin(*b).point(manip.LINK[s], tool)) / (20 * DT)


def trial(job):
    name, seed, arms, over = job
    got = prepare(name, seed, over)
    head = {"set": name, "seed": seed, **{k: round(v, 4) for k, v in conditions(name, seed, over).items()}}
    if got is None:
        return [{**head, "arm": a, "void": True} for a in arms]
    w, bot, eye = got
    head.update(side=w.side, target=w.scene["target"], riser=w.scene["riser"], eye_ms=round(1000 * float(eye.LAGS[eye.log_d.argmax()])))
    rows = []
    for arm in arms:
        r, wr = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(r)
            try:
                line = json.dumps({**head, **reach(arm, w, bot, eye)})
            except BaseException as err:                                # a crash is a result too: it must not vanish
                import traceback
                line = json.dumps({**head, "arm": arm, "error": traceback.format_exc()[-800:] or repr(err)})
            os.write(wr, line.encode())
            os._exit(0)
        os.close(wr)
        with os.fdopen(r) as f:
            rows.append(json.loads(f.read()))
        os.waitpid(pid, 0)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=SETS, default="main")
    ap.add_argument("--seed", type=int, help="first seed (default: the set's official ones)")
    ap.add_argument("--trials", type=int, default=60)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--over", type=json.loads, default={}, help='fixed conditions or noise sizes, such as {"factor": 0, "push": 0}; "camera_low": 0.01 brings back the first runs')
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--out")
    a = ap.parse_args()
    first, t0 = SETS[a.set][3] if a.seed is None else a.seed, time.time()
    jobs = [(a.set, first + i, a.arms.split(","), a.over) for i in range(a.trials)]
    out = open(a.out, "w") if a.out else sys.stdout
    with Pool(a.jobs) as pool:
        for rows in pool.imap(trial, jobs):
            for r in rows:
                print(json.dumps(r), file=out, flush=True)
    print(f"{a.trials} trials in {time.time() - t0:.0f} s", file=sys.stderr)


if __name__ == "__main__":
    main()
