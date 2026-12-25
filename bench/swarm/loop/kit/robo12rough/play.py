#!/usr/bin/env python3
"""robo12, version 5: version 4 on ground that isn't level, with delays that come and go, two troubles at once, and strange ones.

    play.py BODY FAMILY SEED [LOG]

What is new, and none of it is announced to the body:
- ground.py: hills, bumps and on half of the routes an edge. `z` in the telemetry is the height above the place where a foot last
  touched the floor, as a robot works it out from its own leg. On level ground that is what it always was.
- delays: motors with a time constant of 0 to 10 ms, readings 0 to 8 ms old, and a further 2 ms that comes and goes.
- `two_at_once`: two of the six known troubles, the second 4 to 8 s after the first.
- `strange`: troubles no card describes. Practice draws one of the three in `strange_plan`. Exam seeds draw one of six: these and the
  three in unlisted.py, which nobody who builds bodies may read. A trial that met one of those carries a mark for the judge.
- full marks at 3.5 m/s.
With level ground, version 4's delays and version 4's pace a trial is version 4's to the last digit.
"""
import importlib.util
import json
import math
import random
import sys
from collections import deque
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
KIT = next(p / "kit" for p in HERE.parents if (p / "kit/robo12late/play.py").exists())       # also while the folder still sits in a round


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


late = load("late", KIT / "robo12late/play.py")
ground, unlisted = load("ground", HERE / "ground.py"), load("unlisted", HERE / "unlisted.py")
play, HZ = late.play, late.play.HZ
import world as robo  # noqa: E402  bench/robo's, which version 1 has put on the path

FAMILIES = (*play.FAMILIES, "two_at_once", "strange")
PACE = 3.5                  # m/s along the route for full marks
MOTOR_MS = 0., 10.          # time constant with which torque follows a command
SENSE_TICKS = 0, 4          # age of what the body sees, in ticks of 2 ms
JITTER = 25                 # ticks: how long, on average, the extra tick of age stays or stays away
EXAM = 1_000_000            # seeds from here on are never practice; the same line as DEV_LIMIT in loop.py
LOST = .52                  # m above the floor: lower than this counts as a fall, as in every version


def draw(family, seed):
    r = random.Random(f"rough:{family}:{seed}")
    return r.uniform(*MOTOR_MS), r.randint(*SENSE_TICKS)


def strange_plan(r, at, never):
    return r.choice((
        # a bag hangs from one side of the trunk
        dict(t=at, kind="side_load", kg=r.uniform(4, 8), y=r.choice((-1, 1)) * .25, heal_t=never),
        # the radio stutters: about twice a second the readings stand still for a moment
        dict(t=at, kind="stutter", ticks=r.randint(10, 20), heal_t=never),
        # the grease of one joint has dried up: it resists every movement
        dict(t=at, kind="dry_joint", joint=r.choice((2, 3, 8, 9)), nm=r.uniform(40, 80), heal_t=never),
    ))


def plan(family, r, exam=False):
    """The first ten seconds bring no trouble. In an exam, `strange` may also be one of the unlisted three."""
    if family == "two_at_once":
        first, second = r.sample(play.FAMILIES, 2)
        a, b = late.plan(first, r), late.plan(second, r)
        shift = a[0]["t"] + int(r.uniform(4, 8) * HZ) - b[0]["t"]
        return sorted(a + [dict(e, t=e["t"] + shift) for e in b], key=lambda e: e["t"])
    if family == "strange":
        at, never = int(r.uniform(10, 16) * HZ), play.SECONDS * HZ * 2
        return [unlisted.plan(r, at, never) if exam and r.random() < .5 else strange_plan(r, at, never)]
    return late.plan(family, r)


def troubles(family, seed):
    return plan(family, random.Random(f"{family}:{seed}"), seed >= EXAM)


class Rough(late.Late):
    """Version 4's robot on uneven ground. relief: strengths of the ground if they are not to be drawn, or False for the old plane."""
    relief, jitter = None, JITTER

    def __init__(self, seed, *a, **k):
        self.ground, self.origin, self.unlisted, self.stutter, self.held = None, 0., None, 0, 0
        super().__init__(seed, *a, **k)
        self.seen, self.age, self.extra, self.clock = deque(maxlen=64), 0, 0, random.Random(f"jitter:{seed}")
        self.trunk = {n: getattr(self.model, n)[self.torso_id].copy() for n in ("body_ipos", "body_inertia")}
        if self.relief is not False:
            self.ground = ground.Ground(seed, self.route, *(self.relief or ()))
            self.model = mujoco.MjModel.from_xml_string(self.ground.xml(robo.HUMANOID_XML))
            self.ground.fill(self.model)
            self.data = mujoco.MjData(self.model)
            self._stand(0., 0., 0.)
            self._prev_dist = self._goal_dist()

    def floor(self, x, y):
        return self.ground.at(x, y) if self.ground else 0.

    def _stand(self, x, y, yaw):
        super()._stand(x, y, yaw)
        if self.ground:                 # no foot may start inside the floor
            c, s = math.cos(yaw), math.sin(yaw)
            self.origin = max(self.floor(x + c * a - s * b, y + s * a + c * b) for a in (-.1, 0., .1, .2) for b in (-.17, -.1, .1, .17))
            self.data.qpos[2] += self.origin
            mujoco.mj_forward(self.model, self.data)

    # ---- troubles ----

    def _recompute(self):
        super()._recompute()
        m, t, on = self.model, self.torso_id, {a["kind"]: a for a in self.active.values()}
        if a := on.get("side_load"):
            kg, box = a["kg"], self.trunk["body_ipos"]
            m.body_mass[t] = self.base_mass + kg
            m.body_ipos[t] = (self.base_mass * box + kg * np.array([0., a["y"], box[2]])) / m.body_mass[t]
            frame = np.zeros(9)
            mujoco.mju_quat2Mat(frame, m.body_iquat[t])
            across = 1 - frame.reshape(3, 3)[1] ** 2            # how much each principal axis feels a mass that sits off to the side
            m.body_inertia[t] = self.trunk["body_inertia"] + self.base_mass * kg / m.body_mass[t] * (a["y"] - box[1]) ** 2 * across
            m.body_sameframe[t] = 0                             # its centre of mass is no longer where the model was compiled
        self.stutter = on["stutter"]["ticks"] if "stutter" in on else 0
        if a := on.get("dry_joint"):
            m.dof_frictionloss[6 + a["joint"]] = a["nm"]
        unlisted.apply(self, on)

    # ---- one tick: version 1's, with torque that lags and a floor that isn't at zero ----

    def tick(self, now, connected):
        st, d = self.stats, self.data
        self._faults()
        if now - self.last_cmd_wall > self.watchdog_s:
            self.u = [0.] * 12
        self.torque = [t + self.share * (u - t) for t, u in zip(self.torque, self.u)] if self.motor_ms else self.u
        if self.down_until >= 0:
            st["down_ticks"] += 1
            self.torque = [0.] * 12
            if self.t >= self.down_until:
                yaw = robo.quat_to_euler(*map(float, d.qpos[3:7]))[2]
                self._stand(float(d.qpos[0]), float(d.qpos[1]), yaw)
                self.down_until = -1
                st["resets"] += 1
                self._prev_dist = self._goal_dist()
                self._recompute()
            else:
                self._step([0.] * 12, (0., 0.))
        else:
            self._step([max(-1., min(1., u * g)) for u, g in zip(self.torque, self.gains)], self.push if self.t < self.push_until else (0., 0.))
            st["torque_sq"] += sum(v * v for v in self.torque) / 12
            q, sane = d.qpos, bool(np.all(np.isfinite(d.qpos)))
            roll, pitch, _ = robo.quat_to_euler(*map(float, q[3:7]))
            if not sane or float(q[2]) - self.floor(float(q[0]), float(q[1])) < LOST or abs(roll) > 1.05 or abs(pitch) > 1.05:
                if not sane:
                    self._stand(0., 0., 0.)
                st["falls"] += 1
                self.down_until = self.t + self.reset_ticks
                self.torque = [0.] * 12
            else:
                st["upright_ticks"] += 1
                dist = self._goal_dist()
                st["progress_m"] += self._prev_dist - dist
                if dist < self.reach:
                    self.wp += 1
                    st["waypoints"] += 1
                    dist = self._goal_dist()
                self._prev_dist = dist
        self.t += 1

    def _step(self, ctrl, push):
        self.data.ctrl[:] = ctrl
        self.data.xfrc_applied[self.torso_id, :3] = *push, 0.
        mujoco.mj_step(self.model, self.data)
        mujoco.mj_step(self.model, self.data)

    # ---- what the body is told ----

    def obs(self):
        now = robo.LiveHumanoid.obs(self)
        if self.ground:
            self._leg_height(now)
        unlisted.tell(self, now)
        self.seen.append(now)
        if self.jitter and self.clock.random() < 1 / self.jitter:
            self.extra = 1 - self.extra
        if self.stutter and not self.held and self.clock.random() < 2 / HZ:
            self.held = self.stutter
        # no older reading ever arrives after a newer one, so age grows by at most a tick per tick
        if self.held:
            self.held, self.age = self.held - 1, self.age + 1
        else:
            self.age = min(self.age + 1, self.sense_ticks + self.extra)
        return self.seen[max(0, len(self.seen) - 1 - self.age)]

    def _leg_height(self, message):
        """Heights are told from the place where a foot last touched the floor."""
        d, feet = self.data, (self.l_foot, self.r_foot)
        touched = [float(c.pos[2]) for c in d.contact if self.floor_id in (c.geom1, c.geom2) and (c.geom1 in feet or c.geom2 in feet)]
        if touched and self.down_until < 0:
            self.origin = min(touched)
        place, key = (message, "z") if self.schema == 1 else (message["base"]["pos"], 2) if self.schema == 2 else (message["odom"], "z_m")
        place[key] = round(place[key] - self.origin, 5)


def run(body, family, seed, log=None, motor_ms=None, sense_ticks=None, relief=None, jitter=JITTER, pace=PACE, events=None):
    """Delays, ground and troubles are drawn unless they are given, which is for tests and for sweeps in practice."""
    drawn = draw(family, seed)
    motor_ms, sense_ticks = drawn[0] if motor_ms is None else motor_ms, drawn[1] if sense_ticks is None else sense_ticks
    world, met = type("World", (Rough,), {"motor_ms": motor_ms, "sense_ticks": sense_ticks, "relief": relief, "jitter": jitter}), []

    def planned(f, _):
        met.extend(troubles(f, seed) if events is None else events)
        return met

    before = play.LiveHumanoid, play.PACE, play.plan
    play.LiveHumanoid, play.PACE, play.plan = world, pace, planned
    try:
        out = play.run(body, family, seed, log, 3)
    finally:
        play.LiveHumanoid, play.PACE, play.plan = before
    out.update(motor_ms=round(motor_ms, 3), sense_ms=sense_ticks * 1000 // HZ)
    if any(e["kind"] in unlisted.KINDS for e in met):
        out["judge"] = "unlisted"           # after the log was closed: only the judge's record has it
    return out


if __name__ == "__main__":
    a = sys.argv
    try:
        print(json.dumps(run(a[1], a[2], int(a[3]), a[4] if len(a) > 4 else None)))
    except play.BodyError as err:
        print(json.dumps({"body_error": str(err)}))
