"""The per-tick watch over the task: is it done, is the attempt lost, may the legs move again.

Contract
  Inputs   The state of every valid tick: task.success, derived (down, upright, margin, min_fn, yaw); the servo's jam, done and meas.
  Outputs  derived.task_held   success has been true for HOLD valid ticks in a row: the attempt's bet is kept.
           derived.task_jam    the attempt is lost, any of: capture point beyond TIPPING for so many ticks; servo.jam; body turned more than the
                               skill's `spin` (else TWIST) while the hand stood still; motion finished for over 750 ticks. The last three only
                               while success is false.
           derived.task_clear  no hand is out on its way back.
           self.quiet          ticks of quiet standing; self.held: ticks of success in a row; self.tip: ticks of tipping in a row.
           events              task.phase, task.hand_out, handed to `motor.py` by pop_events.
  When     Every valid tick; calls `_ground` (`task_approach.py`) while no attempt and no withdrawal is running and success is false.
  Failure  A fall (derived.down) drops the attempt and the withdrawal.
  Used by  `task_act.py` puts the three derived flags into its bets; `bet_loop.py` settles them.
  Numbers  TWIST (rad), STALLED (m in about a second), SAVED (ticks); HOLD, TIPPING (m, ticks) in `task_shared.py`; 0.92 upright, 40 N per foot, 750 ticks in observe.
"""
from __future__ import annotations

import math

from robot_core import wrap
from task_shared import HOLD, TIPPING

TWIST, STALLED = 0.4, 0.005  # rad the feet have spun while the hand moved less than this (m) in a second: pushing a post, a fall is next (a skill's `spin` allows more: a stiff lever starts late)
SAVED = 200                 # valid true ticks after which a hold outlasts a fall that starts now (a fall takes 300+): finish it


class Tick:
    """Share of TaskRung: the per-tick watch over an attempt."""

    def observe(self, state):
        self.name = (state.get("task") or {}).get("name", "")
        if self.name not in self.pool:
            return
        if self.spawn is None:
            self._latch_spawn(state)
        d = state["derived"]
        if self.out and not d["down"]:
            self.servo.resume(self.out, state, self.ctx.senses.kin)
            self.leaving = "due"
            self.events.append({"name": "task.hand_out", "payload": {"side": self.servo.side, "way": len(self.servo.trail), "tick": state.get("tick", 0)}})
        self.out = None
        self.quiet = 0 if d["down"] or d["upright"] < 0.92 or d["min_fn"] < 40 or not self.acting and d["margin"] < 0 else self.quiet + 1
        self.held = self.held + 1 if state["task"].get("success") and state["body"].get("valid", True) else 0
        twisted = self.acting and self._hand_stalled() and abs(wrap(d["yaw"] - self.yaw0)) > self.skill.get("spin", TWIST)
        self.tip = self.tip + 1 if self.acting and self.held < SAVED and d["margin"] < TIPPING[0] else 0
        d["task_jam"] = bool(self.tip >= TIPPING[1] or self.acting and not self.held and (self.servo.jam or twisted or self.servo.done and self.after > 750))
        d["task_held"] = self.held >= HOLD      # first-true is not a hold: keep the body until the world advances
        d["task_clear"] = self.leaving is None or self.leaving != "due" and self.servo.done
        if d["down"]:
            self.acting = self.leaving = None
            return
        if self.leaving and d["task_clear"]:
            self.leaving = None
        if self.leaving:                    # the hand is still out there: no new goal, or the legs' clock runs against it
            return
        if self.acting is None and self.phase == "ACT":
            self._to("APPROACH")            # a telemetry fault dropped the attempt without a verdict: go again
        if self.acting is None and self.held == 0:
            self._ground(state)

    def _hand_stalled(self):
        """Has the tool stood still in the fixture frame over the last second? A stiff lever still creeps; a post does not."""
        self.pace.append(tuple(self.servo.meas))
        if len(self.pace) > 500:
            self.stalled = math.dist(self.pace[0], self.pace[-1]) < STALLED
            self.pace = self.pace[250:]
        return self.stalled

    def _is_mine(self, sid):
        return any(s["id"] == sid for s in self.pool.get(getattr(self, "name", ""), ()))

    def _to(self, phase):
        if phase != self.phase:
            self.events.append({"name": "task.phase", "payload": {"from": self.phase, "to": phase, "frame": self._frame_list(), **({"scene": self.scene} if self.scene else {})}})
        self.phase, self.look_t = phase, 0

    def _frame_list(self):
        f = self.frame
        return None if f is None else [round(v, 3) for v in (f.x, f.y, f.z, f.yaw)]

    def pop_events(self):
        out, self.events = self.events, []
        return out
