"""The attempt and the withdrawal: a skill from skills.json becomes motor commands and a bet.

Contract
  Inputs   self.choice, self.frame, self.touch; bus.aligned; self.quiet; the servo (`manip.py`); legs from ctx.plant (`stance.py`) or ctx.balance (`whole_body.py`).
  Outputs  propose(state): {skill id: bet}, {"withdraw": bet} or None. A bet carries `act` (43 motors: q rad, kp, kd, tau N m) and when it is won or lost.
  Start    Phase APPROACH, a choice, bus.aligned and at least SETTLE quiet ticks: _begin starts the servo at the frame, moved by the learned touch.
  End      Kept on derived.task_held. Lost on derived.down, on derived.task_jam, or after `within` ticks (sum of the steps' times + 3 s, + 2 * HOLD).
           From FREEZE ticks of success on the arm holds still; when success goes away it moves on.
  Withdraw After a miss the servo's way_out is run, until derived.task_clear; lost on a fall or after its own time + 2 s.
  Used by  `bet_loop.py` compares tier and want * trust, `robot_core.py` limits the command.
  Numbers  FREEZE (ticks), REACHING (tier: navigation 2, recovery 3); 0.76 m, the pelvis height `h` of the skills counts from.
"""
from __future__ import annotations

import math

from robot_core import DT, Frame
from task_shared import HINGED, HOLD, SETTLE

FREEZE = 150                # valid true ticks before the arm stops moving, so the motion gains some margin first
REACHING = 2.5              # above navigation (2), below recovery (3): walking must not interrupt a hand in contact


class Act:
    """Share of TaskRung: the attempt, the withdrawal, and the legs under both."""

    def propose(self, state):
        if self.name not in self.pool or state["derived"]["down"] or self.ctx.balance is None:
            return None
        s = self.choice
        if self.leaving:
            return {"withdraw": self._withdraw(state)}
        if self.acting is None:
            if self.phase != "APPROACH" or s is None or not self.ctx.bus.aligned or self.quiet < SETTLE:
                return None
            self._begin(s, state)
        return {self.acting: self._bet(state)}

    def _begin(self, s, state):
        f = self.frame
        dx, dy = f.turn_out(0.0, self.touch)
        self.frame = Frame(f.x + dx, f.y + dy, f.z, f.yaw)
        self.touch = 0.0
        self.fixed = self.frame if self.name in HINGED else None
        if self.fixed and self.born:
            f = self.frame
            self.born = {**self.born, "fixed": [f.x, f.y, f.z, f.yaw], "door": self.door, "tried": self.tried}
        self.acting, self.after, self.skill, self.yaw0 = s["id"], 0, s, state["derived"]["yaw"]
        self.pace, self.stalled, self.faults = [], False, 0
        self.servo.start(s, self.frame, state, self.ctx.senses.kin)
        self._to("ACT")

    def _withdraw(self, state):
        """A missed reach ends with the arm folded, on feet that stay put. Tipping, the learned legs may step to catch it."""
        if self.leaving == "due":
            self.leaving = self.servo.way_out()
            self.servo.start(self.leaving, self.servo.frame, state, self.ctx.senses.kin)
        if self.held >= FREEZE:
            self.servo.freeze(state)
        cmd = self.servo.step(state, self.ctx.senses.kin)
        secs = sum(x["t"] + x.get("wait", 0.0) for x in self.leaving["steps"])
        return {"act": self._with_legs(state, cmd, steps=self.toppling), "expect": {"derived.task_clear": True}, "fail": {"derived.down": True},
                "within": int((secs + 2.0) / DT), "want": 0.9, "tier": REACHING, "role": "withdraw"}

    def _bet(self, state):
        if self.held >= FREEZE:
            self.servo.freeze(state)
        elif self.held == 0:
            self.servo.thaw()               # it slipped back: finish the motion instead of guarding a loss
        cmd = self.servo.step(state, self.ctx.senses.kin)
        self.after = self.after + 1 if self.servo.done else 0
        act = self._with_legs(state, cmd)
        secs = sum(x.get("t", x.get("hold", 0.0)) + x.get("wait", 0.6)
                   + (math.dist(x["probe"], (0, 0, 0)) / x.get("v", 0.06) if "probe" in x else 0.0) for x in self.skill["steps"])
        return {"act": act, "expect": {"derived.task_held": True}, "fail": {"derived.down": True, "derived.task_jam": True},
                "within": max(800, int((secs + 3.0) / DT) + 2 * HOLD), "want": self.skill["want"], "tier": REACHING, "role": "attempt"}

    def _with_legs(self, state, cmd, steps=False):
        """Legs from the balance module around our upper body; joint targets stay limit-safe."""
        up, dh, plant = cmd["q"][12:29], self.servo.h - 0.76, None if steps else self.ctx.plant
        q, kp, kd = plant.stand(state, up, dh, self.servo.lean[1], self.servo.bow, self.servo.tall, -self.servo.lean[0]) if plant else self.ctx.balance.stand(state, up, dh)
        for j in range(12):
            cmd["q"][j], cmd["kp"][j], cmd["kd"][j] = q[j], kp[j], kd[j]
        m = state["motors"]
        act = self.ctx.robot.act(cmd["q"], cmd["kp"], cmd["kd"], m["q"], m["dq"])
        act["tau"] = [round(t, 3) for t in cmd["tau"]]
        return act
