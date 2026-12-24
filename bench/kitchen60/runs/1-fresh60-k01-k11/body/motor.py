"""The body: senses once per tick, asks every rung, lets the BetLoop pick one action."""
from __future__ import annotations

import importlib
import math
import traceback

from bet_loop import BetLoop
from bus import Ctx, WakePrim
from robot_core import N

# (name in ctx, module, class), in observation order: perception, then goals, then motion.
# The first module that exists wins a name, so a learned policy displaces its scripted stand-in.
RUNGS = (
    ("eye", "vision", "Eye"),
    ("obstacles", "obstacles", "Obstacles"),
    ("task", "tasks", "TaskRung"),
    ("nav", "nav", "Navigator"),
    ("balance", "whole_body", "Balance"),
    ("getup", "loco_policy", "GetUp"),
    ("balance", "stance", "Stand"),
    ("plant", "stance", "Plant"),     # feet that stay put while the hands work
)
BENCH_TICKS = 500       # a rung that raises sits out this long


def well_formed(bet):
    """Reject at the door what would otherwise raise inside the arbitration kernel."""
    if not isinstance(bet, dict) or not 0 <= bet.get("want", 1) <= 1:
        return False
    if bet.get("owns", "body") == "body":
        act = bet.get("act")
        if not isinstance(act, dict) or len(act.get("q") or ()) != N:
            return False
        if not all(math.isfinite(x) for k in ("q", "kp", "kd", "tau", "dq") for x in act.get(k) or ()):
            return False
    elif bet.get("act") is None:
        return False
    if bet.get("role") == "idle":
        return True
    within = bet.get("within", 1)
    return type(within) is int and within >= 1 and isinstance(bet.get("expect"), dict) and bool(bet["expect"])


class Body:
    def __init__(self):
        self.loop = BetLoop()
        self.ctx = Ctx(self.loop)
        self.wake = WakePrim(self.ctx)
        self.events, self.benched, self.errors = [], {}, 0
        self.key, self.valid = None, True
        for name, module, cls in RUNGS:
            if name in self.ctx.modules:
                continue
            try:
                made = importlib.import_module(module)
            except ModuleNotFoundError as err:
                if err.name != module:      # present but broken is an error; absent is a choice
                    raise
                self.events.append({"name": "body.rung_absent", "payload": {"rung": name, "module": module}})
                continue
            try:
                self.ctx.modules[name] = getattr(made, cls)(self.ctx)
            except FileNotFoundError as err:    # weights not landed yet: try the next stand-in
                self.events.append({"name": "body.rung_absent", "payload": {
                    "rung": name, "module": module, "missing": str(err.filename)}})
            except Exception:
                self._bench(name, "__init__", traceback.format_exc()[-1500:])

    def _each(self, method, *args):
        """Call an optional hook on every healthy rung. One bad rung must not drop the robot."""
        for name, rung in self.ctx.modules.items():
            fn = getattr(rung, method, None)
            if fn is None or self.benched.get(name, 0) > 0:
                continue
            try:
                yield name, fn(*args)
            except Exception:
                self._bench(name, method, traceback.format_exc()[-1500:])

    def _bench(self, name, hook, why):
        self.errors += 1
        self.benched[name] = BENCH_TICKS
        self.events.append({"name": "body.rung_error", "payload": {"rung": name, "hook": hook, "trace": why}})

    def reset(self, reason):
        """'episode': the world changed under us. 'fault': telemetry was invalid and has recovered."""
        self.ctx.senses.reset(reason)
        if reason == "episode":
            self.ctx.bus.clear()
            self.loop.void("body")
            self.wake.reset(reason)
        for _ in self._each("reset", reason):
            pass

    def observe(self, state, mem=None):
        for name in [n for n, t in self.benched.items() if t > 0]:
            self.benched[name] -= 1
            if not self.benched[name]:
                for _ in self._each("reset", "fault"):
                    pass
        key = (state.get("ep"), (state.get("task") or {}).get("idx"))
        valid = bool(state["body"].get("valid", True))
        if key != self.key:
            self.key = key
            self.reset("episode")
        elif valid and not self.valid:
            self.reset("fault")
        self.valid = valid
        self.ctx.senses.derive(state)
        if valid:
            for _ in self._each("observe", state):
                pass

    def propose(self, state):
        q = state["motors"]["q"]
        damp = {"safe_damp": {"act": self.ctx.robot.safe_damp(q), "role": "idle", "want": 0.0}}
        if not self.valid:
            return damp                     # L0 guard: no rung acts on bad telemetry
        out = damp
        for name, bets in self._each("propose", state):
            bad = [k for k, b in (bets or {}).items() if k in out or not well_formed(b)]
            if bad:
                self._bench(name, "propose", f"duplicate or malformed proposals: {bad}")
            else:
                out.update(bets or {})
        return out

    def after_step(self, step, mem=None):
        results = step.get("result") or []
        for r in results:
            for _ in self._each("on_result", r):
                pass
        wake, events = self.wake.step(step["state"], results)
        self.events += events
        if wake:
            step["wake"] = wake

    def snapshot(self):
        """What rungs must still know after a restart (an install) in the middle of an episode."""
        return {name: kept for name, kept in self._each("snapshot") if kept}

    def restore(self, kept):
        for name, rung in self.ctx.modules.items():
            if name in kept and hasattr(rung, "restore"):
                rung.restore(kept[name])

    def hear(self, event):
        """A message from the Mind, already in the log."""
        for _ in self._each("hear", event):
            pass

    def pop_events(self):
        for _, events in self._each("pop_events"):
            self.events += events or ()
        out, self.events = self.events, []
        return out
