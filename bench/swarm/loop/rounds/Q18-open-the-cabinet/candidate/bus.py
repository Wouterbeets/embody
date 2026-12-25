"""What rungs share: the typed navigation bus, the construction context, and the call for help."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from robot_core import N_BODY, RobotModel, Senses, wrap


@dataclass(frozen=True)
class NavGoal:
    """An immutable stance. Any change, pure yaw included, is a new revision."""
    goal_id: str
    x: float
    y: float
    yaw: float
    pos_tol: float = 0.03
    yaw_tol: float = 0.06
    mode: str = "stance"        # 'stance' = precise, 'look' = heading matters, 'pass' = drive through
    slack: float = 0.0          # m the goal may move to the right (+) or left (-) when furniture beside the body stops it short


@dataclass
class NavBus:
    """Tasks publish goals; navigation alone writes aligned / blocked, stamped with the revision served."""
    goal: NavGoal | None = None
    rev: int = 0
    route: list = field(default_factory=list)
    _aligned_rev: int = -1
    _blocked_rev: int = -1

    def publish(self, goal):
        """Idempotent: republishing an identical goal keeps its revision and its alignment."""
        if goal != self.goal:
            self.goal, self.route = goal, []
            self.rev += 1
        return self.rev

    def clear(self):
        self.publish(None)

    @property
    def aligned(self):
        return self.goal is not None and self._aligned_rev == self.rev

    @property
    def blocked(self):
        return self.goal is not None and self._blocked_rev == self.rev

    def report(self, rev, aligned=False, blocked=False):
        """Reports about a superseded goal are ignored, so stale arrivals cannot leak."""
        if rev == self.rev:
            self._aligned_rev = rev if aligned else -1
            self._blocked_rev = rev if blocked else -1

    def error(self, x, y, yaw):
        """(planar distance, signed yaw error) to the goal, or None."""
        g = self.goal
        return None if g is None else (math.hypot(g.x - x, g.y - y), wrap(g.yaw - yaw))


class Ctx:
    """Handed to every rung. `modules` holds live rungs by role name; absent ones are None."""

    def __init__(self, loop):
        self.robot, self.senses = RobotModel(), Senses()
        self.loop, self.bus = loop, NavBus()
        self.modules = {}

    def __getattr__(self, name):
        if name.startswith("_") or name == "modules":
            raise AttributeError(name)
        return self.modules.get(name)


class WakePrim:
    """Calls the Mind when skills fail more often than their own record says is plausible.

    Trust is frozen at the start of trouble so misses cannot erode the alarm, and each unanswered
    call raises the bar (0.01, 0.01^2, ...), so it backs off instead of going permanently quiet.
    """
    ABSURD, STALL_TICKS, JAM_TICKS = 0.01, 30000, 1000

    def __init__(self, ctx):
        self.ctx, self.calls = ctx, 0
        self.reset()

    def reset(self, reason="episode"):
        if reason != "episode":
            return
        self.calls = 0
        self._calm()
        self.falls, self.was_down, self.jam, self.jammed = 0, True, 0, False

    def _calm(self):
        self.luck, self.prior, self.navs, self.since = 1.0, {}, 0, 0

    def step(self, state, results):
        """Returns (wake or None, events)."""
        events, d, idx = [], state["derived"], range(15, N_BODY)
        q, rob = state["motors"]["q"], self.ctx.robot
        out = any(not rob.q_min[i] - 0.3 <= q[i] <= rob.q_max[i] + 0.3 for i in idx)
        self.jam = self.jam + 1 if out else 0
        if self.jam > self.JAM_TICKS and not self.jammed:
            events.append({"name": "body.arm_jam", "payload": {"tick": state.get("tick", 0)}})
        self.jammed = self.jam > self.JAM_TICKS
        for r in results:
            if r["role"] == "attempt" and r["kept"]:
                self._calm()
                continue
            if r["kept"]:
                if r["role"] == "recovery":
                    self.prior.pop(r["id"], None)
                continue
            if r["role"] == "nav":
                self.navs += 1
                if self.navs % 3 == 0:
                    self.luck *= 0.5
                continue
            p = self.prior.setdefault(r["id"], min(0.8, self.ctx.loop.trust(r["id"])))
            self.luck *= 1.0 - p
        if d["down"] and not self.was_down:
            self.falls += 1
            if self.falls > 1:
                self.luck *= 0.5
        self.was_down = d["down"]
        self.since += 1
        if self.since % self.STALL_TICKS == 0:
            self.luck *= 0.5
        if self.luck < self.ABSURD ** (1 + self.calls) and not self.jammed:
            self.calls += 1
            events.append({"name": "body.call_mind", "payload": {
                "tick": state.get("tick", 0), "luck": self.luck, "falls": self.falls, "calls": self.calls,
                "task": (state.get("task") or {}).get("name", ""), "prior": dict(self.prior)}})
            return "call_mind", events
        return None, events
