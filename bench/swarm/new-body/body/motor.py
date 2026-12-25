"""The body: senses once per tick, asks every module what it would do, hands the proposals to the bet loop.

A module is any object with some of:
    observe(ctx)            look at this tick                     propose(ctx) -> [proposals]   see bets.py
    settled(ctx, result)    a bet of any module was settled       facts(ctx) -> {flat JSON}     what bets may expect
    record() / restore(r)   what must survive a restart           scene()                       a new scene: forget the room
Parts grown elsewhere (getup, walk, arms, hands, where, room, near) are plugged in by `parts.py`.
"""
import math
import traceback

import numpy as np

import bets
import robot_core as core
from pose import Pose

TIER = {"recover": 3.0, "reach": 2.5, "look": 2.2, "walk": 2.0, "stand": 1.0}


class Context:
    """Shared by all modules. `s` is this tick's Sense, `state` the raw line, `goal` the navigation goal."""

    def __init__(self, spec):
        self.spec, self.s, self.state, self.modules, self.parts, self.events = spec, None, {}, {}, {}, []
        self.owner = None                                   # id of the bet that had the body last tick
        self.good = 0                                       # consecutive valid ticks of the task's success flag

    def tell(self, name, **payload):
        self.events.append({"name": name, "payload": payload})


class Body:
    def __init__(self, modules=None):
        self.spec = core.Spec(core.SPEC_PATHS)
        self.ctx, self.reader = Context(self.spec), core.Body()
        self.loop, self.facts, self.frozen, self.faults = bets.BetLoop(self), {}, False, 0
        self.benched, self.scene_id, self.pose = {}, None, Pose()
        if modules is None:
            import parts
            modules = parts.build(self.ctx)
        self.ctx.modules = modules

    # ---- containment: a module that raises sits out for a second, the robot stays up
    def _call(self, name, fn, *args, default=None):
        if self.benched.get(name, 0) > self.ctx.s.tick:
            return default
        try:
            return fn(*args)
        except Exception:
            self.benched[name] = self.ctx.s.tick + bets.BENCH
            self.ctx.tell("body.rung_error", module=name, error=traceback.format_exc(limit=-3))
            return default

    def _each(self, method):
        return [(n, getattr(m, method)) for n, m in self.ctx.modules.items() if hasattr(m, method)]

    def run(self, key, act):
        """Commands may be functions, so only the winner's is computed."""
        name = key.split(".")[0]
        out = self._call(name, act, self.ctx)
        return out if out is not None and all(np.isfinite(out[k]).all() for k in ("q", "dq", "kp", "kd", "tau")) else None

    def damp(self):
        """No idea, no harm: limp and slow."""
        return core.command(self.ctx.s.q, np.zeros(core.N), np.minimum(self.spec.kd, 2.0))

    # ---- one tick
    def observe(self, state, mem=None):
        c = self.ctx
        c.state, c.s = state, self.reader.read(state)
        self.frozen = not c.s.valid
        if self.frozen:
            self.faults += 1
            return
        self._scene(state)
        c.good = c.good + 1 if state.get("task", {}).get("success") else 0
        for name, fn in self._each("observe"):
            self._call(name, fn, c)
        s = c.s
        self.facts = {"subject": "body", "down": s.down, "standing": s.standing, "calm": s.calm, "tipping": s.margin < -0.04, "held": c.good >= 495}
        for name, fn in self._each("facts"):
            self.facts.update(self._call(name, fn, c, default={}))

    def _scene(self, state):
        """A new scene forgets the room. A telemetry fault or a restart does not."""
        now = (state.get("ep", 0), state.get("task", {}).get("name", ""))
        tick = state.get("tick", 0)
        if self.scene_id is None or self.scene_id[:2] != now or tick < self.scene_id[2]:
            for name, fn in self._each("scene"):
                self._call(name, fn)
            if self.scene_id is not None:
                self.ctx.tell("body.scene", ep=now[0], task=now[1])
        self.scene_id = (*now, tick)

    def propose(self, state):
        if self.frozen:
            return []
        out = []
        for name, fn in self._each("propose"):
            for p in self._call(name, fn, self.ctx, default=[]) or []:
                why = bets.check(p)
                if why is None:
                    out.append(p)
                else:
                    self.benched[name] = self.ctx.s.tick + bets.BENCH
                    self.ctx.tell("body.rung_error", module=name, error=f"{p.get('id')}: {why}")
        return out

    def settled(self, result):
        for name, fn in self._each("settled"):
            self._call(name, fn, self.ctx, result)

    def after_step(self, step, mem=None):
        bet = step.get("bet")
        self.ctx.owner = bet["id"] if bet else None

    def tick(self, state):
        """-> (step, command or None). A command is always complete."""
        state = self.pose.tick(state)
        if self.pose.last and state.get("tick", 0) % 500 == 0:
            w = self.pose.last
            self.ctx.tell("body.pose", at=[round(float(x), 3) for x in (*w["pos"], w["yaw"])], doubt=[round(w["sigma_xy"], 4), round(w["sigma_yaw"], 4)], lidar=w["lidar"])
        self.observe(state)
        step = self.loop.tick(state, self.propose)
        self.after_step(step)
        return step, step["bet"]["act"] if step["bet"] else self.damp()

    def pop_events(self):
        out, self.ctx.events = self.ctx.events, []
        return out

    # ---- what must survive an install
    def record(self):
        mods = {n: self._call(n, fn, default=None) for n, fn in self._each("record")}
        return {"scene": self.scene_id, "trust": self.loop.record(), "pose": self.pose.record(), "modules": {n: r for n, r in mods.items() if r is not None}}

    def restore(self, saved, tail=(), state=None):
        """Trust always returns. Module records return only into the scene they came from."""
        self.loop.restore(saved.get("trust", {}), tail)
        scene = saved.get("scene")
        if not scene or state is None:
            return False
        same = scene[:2] == [state.get("ep", 0), state.get("task", {}).get("name", "")] and state.get("tick", 0) >= scene[2]
        if same:
            self.scene_id = tuple(scene)
            self.pose.restore(saved.get("pose"))
            for name, fn in self._each("restore"):
                if name in saved.get("modules", {}):
                    try:
                        fn(saved["modules"][name])
                    except Exception:
                        self.ctx.tell("body.rung_error", module=name, error="restore: " + traceback.format_exc(limit=-2))
        return same
