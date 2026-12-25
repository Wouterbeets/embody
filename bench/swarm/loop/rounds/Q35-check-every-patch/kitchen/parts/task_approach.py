"""The phases that bring the feet to the stance: SEARCH, TRIANGULATE, APPROACH, BACKOFF.

Contract
  Inputs   _seen (`task_sight.py`), _prior (`task_prior.py`), _choose (`task_choice.py`); bus.aligned and bus.blocked from `nav.py`; eye.look (waist gaze);
           obstacles.walled.
  Outputs  NavGoals on ctx.bus: "<task>/search<n>", "look<n>", "<skill id>#<blocked>", "back<n>" (m, rad, world frame). self.frame, doubt, choice, blocked, phase.
  Start    SEARCH at a new scene, and after some misses (`task_verdict.py`).
  Phases   SEARCH       until something is seen; else step up, then turn through self.turns, in the end trust the prior.
           TRIANGULATE  walk to the viewpoints LOOKS until doubt <= MAX_DOUBT or all are used.
           APPROACH     walk to the chosen skill's stance, steering on fresh sightings. Ends when `task_act.py` begins the attempt.
           BACKOFF      after a blocked walk: to one of the viewpoints LOOKS, then APPROACH again.
  Failure  bus.blocked: counted per skill in self.blocked, the choice is made again.
  Used by  `task_tick.py` calls _ground; `nav.py` follows the goals; `task_act.py` starts when aligned.
  Numbers  LOOK_TICKS (ticks), VIEW_SLACK (m, rad), ROOM (m); LOOKS, MAX_DOUBT, OVERHEAD, LEAN_BACK in `task_shared.py`; tolerances (m, rad) at each _publish call.
"""
from __future__ import annotations

import math

import pickplace
from bus import NavGoal
from robot_core import wrap
from skill_drawer import CLEAR
from skill_sink import SWEEP
from task_book import ANCHORS
from task_shared import FARTHEST, LEAN_BACK, LOOKS, MAX_DOUBT, NEAREST, OVERHEAD, SETTLE

LOOK_TICKS = 700
VIEW_SLACK = (0.15, 0.3)    # m, rad an anchor estimate may move its viewpoint before it is worth walking again: a look needs no precision
ROOM = 0.40                 # m from the pelvis to furniture behind when stepping back to look


class Approach:
    """Share of TaskRung: the phases up to the stance, and the walking goals they publish."""

    def _ground(self, state):
        """Drive the perception half of the machine and publish the matching navigation goal."""
        bus, name = self.ctx.bus, self.name
        seen = self._seen(state)
        if self.phase == "SEARCH":
            if seen:
                doubt = self._take(seen)
                overhead = self.frame.z > OVERHEAD
                self._to("TRIANGULATE" if doubt > MAX_DOUBT or overhead or self.wary else "APPROACH")
                self.look = 1
            else:
                self._search_on(state)
                return
        elif self.phase == "TRIANGULATE":
            if seen:
                doubt = self._take(seen)
                if doubt <= MAX_DOUBT and not self.wary and (self.look > 1 or self.frame.z <= OVERHEAD):
                    self._to("APPROACH")
            if self.phase == "TRIANGULATE":
                if self.look >= len(LOOKS):
                    self.wary = False
                    self._to("APPROACH")
                elif state.get("tick", 0) % 25 == 0 and not bus.aligned and self._walled(state, self.look) \
                        and any(not self._walled(state, k) for k in range(self.look + 1, len(LOOKS))):
                    self.events.append({"name": "task.look_walled", "payload": {"look": self.look, "tick": state.get("tick", 0)}})
                    self.look, self.look_t = self.look + 1, 0       # a counter stands there: do not lean on it, look from the other side
                else:
                    self._publish(f"look{self.look}", LOOKS[self.look], "look", 0.08, 0.10)
                    shown = bus.aligned and self.ctx.eye.look(self.frame.z > LEAN_BACK)
                    if bus.blocked or shown:
                        self.look, self.look_t = self.look + 1, 0
                return
        if self.phase == "APPROACH":
            self._approach(state, seen)
        if self.phase == "BACKOFF":
            n = sum(self.blocked.values())
            self._publish(f"back{n}", LOOKS[(n - 1) % len(LOOKS)], "look", 0.10, 0.15)
            if bus.aligned or bus.blocked:
                self._to("APPROACH")

    def _search_on(self, state):
        """SEARCH with nothing seen: walk on the prior, look, step up, turn; in the end trust the prior."""
        bus = self.ctx.bus
        if self.quiet > SETTLE // 2 and (not (self.turn or self.near) or bus.aligned or bus.blocked):
            self.look_t += 1                        # time only counts once we face the new way
            high = ANCHORS[self.name][2][2] > OVERHEAD
            shown = self.ctx.eye.look(ANCHORS[self.name][2][2] > LEAN_BACK) if self.ctx.eye and (high or self.near) else None
        else:
            shown = None
        self.frame, self.doubt = self._prior(state), 9.0
        if shown or shown is None and self.look_t > (LOOK_TICKS if self.ctx.eye else 1):
            self.look_t = 0
            ahead = self.front is None or NEAREST < self.front < FARTHEST
            if self.ctx.eye and not self.near and ahead and self.name != SWEEP:     # its sink may be off to the side: turn first
                self.near = True                    # step up to where it should be before doubting the heading
            elif self.ctx.eye and self.turn + 1 < len(self.turns):
                self.near = self.near or not ahead  # open floor ahead: there is nothing to step up to
                self.turn += 1                      # nothing this way: turn on the spot and look again
            else:
                self.turn, self.near, self.settle_for = 0, False, True
                if self.shut and not self._seen(state):
                    self.shut = []              # every drawer in sight has been pushed in vain: one of them deserves another try
                self._to("APPROACH")                # nothing anywhere: trust the prior, let the hand find it
                return
        if self.turn:
            self._search_goal()
        elif self.near:
            high = self.frame.z > OVERHEAD      # the camera looks down: overhead things show from further back
            self._publish("search0", LOOKS[0] if high else self._choose()["stance"], "look", 0.08, 0.12)
        return

    def _approach(self, state, seen):
        """APPROACH: steer on the freshest view, choose the skill, publish its stance; blocked, count it and back off."""
        bus, name = self.ctx.bus, self.name
        if seen and (self.retry or not bus.aligned) and seen[1] <= max(MAX_DOUBT, self.doubt) and not self._rival(seen):
            f = seen[0]
            if math.hypot(f.x - self.frame.x, f.y - self.frame.y) > 0.015 or abs(f.z - self.frame.z) > 0.015:
                self._take(seen)                        # steer on the freshest view until the stance is reached
        self.retry = self.retry and not seen
        s = self.choice = self._choose()
        if self.scene:                                  # sized for the counter as seen right now
            s = pickplace.fit(next(p for p in self.pool[name] if p["id"] == s["id"]), self.scene)
            self.choice = s
        n = self.blocked.get(s["id"], 0)
        # furniture that stopped us once will again: ask for less, the arm plans from where the body really is
        self._publish(f"{s['id']}#{n}", s["stance"], "stance", min(0.03 * (1 + n), 0.07), 0.06, s.get("beside", 0.0))
        if bus.blocked:
            x, y, _ = self.frame.into((*state["body"]["pelvis_pos"][:2], self.frame.z))
            beside = abs(s["stance"][0] - x) > abs(s["stance"][1] - y)      # stopped by something at the side: standing further back does not help
            for p in self.pool[name]:                   # a fresh goal id makes navigation try again
                (px, py, pa), (qx, qy, qa) = p["stance"], s["stance"]
                if p["id"] == s["id"] or (beside or py >= qy) and abs(px - qx) < 0.1 and abs(pa - qa) < 0.1:     # nor for another motion there, nor further in
                    self.blocked[p["id"]] = self.blocked.get(p["id"], 0) + 1
            self.choice = None
            if not self._choose().get("corner"):        # a corner stance is right where we were stopped
                self._to("BACKOFF")                     # pushing on the same spot never frees a caught limb

    def _walled(self, state, k):
        """Is viewpoint k known to be inside furniture, or behind it?"""
        obs = self.ctx.obstacles
        return obs is not None and obs.walled(state["body"]["pelvis_pos"][:2], self.frame.pose_out(LOOKS[k])[:2])

    def _search_goal(self):
        x, y, yaw = self.spawn
        t = self.turns[self.turn]
        a, back = wrap(yaw + t), 0.0
        overhead = ANCHORS[self.name][2][2] > OVERHEAD
        if self.far and (overhead or self.name == "CloseDrawer"):   # the camera looks down: overhead things show from a look's distance only
            room = next(d for u, d in self.far.items() if abs(wrap(u - t - math.pi)) < 0.1) - ROOM
            back = max(0.0, min(-LOOKS[0][1] - ANCHORS[self.name][2][1] - self.far[t] if overhead else CLEAR, room))    # an open drawer fills the spot we would turn on
        self.ctx.bus.publish(NavGoal(f"{self.name}/search{self.turn}", round(x - back * math.cos(a), 3), round(y - back * math.sin(a), 3),
                                     round(a, 4), 0.15 if back < 0.15 else 0.08, 0.15, "look"))

    def _publish(self, tag, stance, mode, pos_tol, yaw_tol, slack=0.0):
        x, y, yaw = self.frame.pose_out(stance)
        g = self.ctx.bus.goal
        near, turn = VIEW_SLACK if tag.startswith("look") else (0.012, 0.03)
        if g is not None and g.goal_id == f"{self.name}/{tag}" and math.hypot(g.x - x, g.y - y) < near \
                and abs(wrap(g.yaw - yaw)) < turn:
            return                                          # percept jitter must not restart the walk
        self.ctx.bus.publish(NavGoal(f"{self.name}/{tag}", round(x, 3), round(y, 3), round(yaw, 4), pos_tol, yaw_tol, mode, slack))
