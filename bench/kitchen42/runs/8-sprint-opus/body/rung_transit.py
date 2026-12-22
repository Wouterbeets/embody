"""L1 transit + alignment: one continuous walk to a task stance, re-planting until the feet are inside the stance tolerance (500 Hz)."""
import json
import math
from pathlib import Path

import l0_spec
from l1_catch import GAIT
from l1_omni import PoseWalker, wrap
from l1_run import RunWalker
from prim_balance_reflex import balance_reflex, squat_manifold
from prim_spec import DT, L_ELB, L_SH_P, R_ELB, R_SH_P, clamp

PASS_R = 0.16
SIDE_FREE = 0.28     # sideways shuffle allowed right at the stance; more than this goes round through the free floor behind it
BACK, KEEP_OFF = 0.45, 0.42


def plan_route(d, tx, ty, tyaw):
    """Pass-through points [(x, y, yaw), ...] ending at the stance: back out from the furniture, travel along it, go straight in.
    How far back: BACK metres, less when the ring sees something behind (an island, a wall)."""
    c, s = math.cos(tyaw), math.sin(tyaw)
    ex, ey = d["px"] - tx, d["py"] - ty
    along, side = ex * c + ey * s, ex * s - ey * c        # body relative to the stance: ahead of it, to its right
    pts = []
    if abs(side) > SIDE_FREE:
        lane = min(-0.12, max(-BACK, along - max(0.0, d["clear"](-c, -s) - KEEP_OFF)))
        if along > lane + PASS_R:
            pts.append((d["px"] + (lane - along) * c, d["py"] + (lane - along) * s, tyaw))
        pts.append((tx + lane * c, ty + lane * s, tyaw))
    pts.append((tx, ty, tyaw))
    return pts


class TransitRung:
    """nav_walk / nav_run drive the route, plant, and re-plant on a miss; step_stop plants early when the bet is lost.
    nav_run is the learned gait; it is offered when the goal asks for a pace (bus["pace"], m/s) and has to earn its trust."""

    GO = ("nav_walk", "nav_run")
    IDS = (*GO, "step_stop")

    def __init__(self, robot, nav_bus):
        self.robot, self.bus = robot, nav_bus
        cfg = json.loads(Path(__file__).with_name("loco_params.json").read_text(encoding="utf-8"))
        self.aim = cfg["omni"]["aim"]
        self.runner = RunWalker(l0_spec.RobotModel())
        self.walker = self.stepper = PoseWalker(l0_spec.RobotModel(), {**cfg["walk"], **GAIT, **cfg["omni"]}, self._stand)
        self.leg, self.leg_ticks, self.cost, self.gain = None, 0, 0.0, 0.0       # metres of the way made good; a new goal or route starts a new leg, not a loss
        self.reset()

    def _stand(self, state, q_cmd):
        s, d = self.stepper.n["sq"], state["derived"]
        tgt = balance_reflex(self.robot, squat_manifold(self.robot, s, tuck_arms=True), state["body"], d, squat_s=s)
        return self.robot.slew(q_cmd, tgt, max_rate=3.8), self.robot.kp_bal, self.robot.kd_bal

    def reset(self, q_now=None):
        self.mode, self.t = "idle", 0.0         # idle | fold | go | hold | stop
        self.active = None
        self.walker.reset(q_now)
        self.inside = False
        self.go_id = "nav_walk"

    def _choose(self, loop):
        """The faster gait unless its record is clearly worse than walking."""
        self.go_id, self.walker = ("nav_run", self.runner) if self._runs(loop) else ("nav_walk", self.stepper)

    def _runs(self, loop):
        return bool(self.bus.get("pace")) and (loop is None or loop.trust("nav_run") >= 0.35)

    @staticmethod
    def _yaw(d):
        return math.atan2(d["axes"][0][1], d["axes"][0][0])

    def attach_derived(self, state, d):
        busy = self.mode in ("fold", "go", "stop")
        if self.bus.get("goal") is None:
            d["nav_cost"], d["loco_settled"], d["micro_err"], d["step_aligned"] = 0.0, True, 0.0, False
            self.leg, d["nav_gain"] = None, self.gain
            self.bus["aligned"] = False
            return
        goal, v, w = self.bus["goal"], state["body"]["pelvis_vel"], state["body"]["pelvis_angvel"]
        ex, ey, ew = abs(goal[0] - d["px"]), abs(goal[1] - d["py"]), abs(wrap(goal[2] - self._yaw(d)))
        d["micro_err"] = max(ex, ey, 0.35 * ew)
        self.inside = ex <= self.bus["pos_tol"] and ey <= self.bus["pos_tol"] and ew <= self.bus["yaw_tol"]
        quiet = max(abs(v[0]), abs(v[1])) < 0.05 and max(abs(w[0]), abs(w[1])) < 0.14 and d["upright"] >= 0.88 and d["min_fn"] >= 60.0
        self.bus["aligned"] = d["step_aligned"] = self.inside and quiet and not busy
        route = self.bus.get("route") or [self.bus["goal"]]
        i = min(self.bus.get("wp_idx", 0), len(route) - 1)
        x, y, cost = d["px"], d["py"], 0.0
        for w in route[i:]:
            cost += math.hypot(w[0] - x, w[1] - y)
            x, y = w[0], w[1]
        d["nav_cost"] = cost + 0.35 * abs(wrap(self.bus["goal"][2] - self._yaw(d)))
        leg = (*goal, len(route))
        self.gain += self.cost - d["nav_cost"] if leg == self.leg else 0.0
        self.leg_ticks = self.leg_ticks + 1 if leg == self.leg else 0
        self.leg, self.cost, d["nav_gain"] = leg, d["nav_cost"], self.gain
        d["loco_settled"] = not busy and d["upright"] >= 0.85 and d["min_fn"] >= 60.0

    def on_result(self, res, q_cmd):
        stale = self.leg_ticks < res.get("within_init", 0)       # bet placed on an earlier goal: says nothing about this one
        if res.get("id") in self.GO and not res.get("kept") and not stale and self.mode in ("fold", "go"):
            self._stop()

    def _stop(self):
        self.mode = "stop"
        if self.walker.mode == "go":
            self.walker.mode, self.walker.t = "plant", 0.0

    def on_handoff(self, active_id, q_cmd, state):
        if active_id not in self.IDS and self.active in self.IDS:
            self.reset(q_cmd)
        self.active = active_id if active_id in self.IDS else None

    def propose(self, state, q_cmd):
        if self.bus.get("goal") is None:
            return {}
        d, goal = state["derived"], self.bus["goal"]
        if d["upright"] < 0.72 or d["z"] < 0.55:
            self.reset()
            return {}
        if self.mode == "hold":         # planted inside the stance: wait (briefly) for quiet, then the task strategy takes over
            if self.bus.get("aligned"):
                self.reset(q_cmd)
                return {}
            if not self.inside or self.t > 1.0:
                self.mode, self.active = "go", None
        if self.mode == "idle":
            v = state["body"]["pelvis_vel"]
            still = d["z"] >= 0.65 and d["upright"] >= 0.90 and d["min_fn"] >= 50.0 and math.hypot(v[0], v[1]) <= 0.10
            if self.bus.get("aligned") or not (still or self._runs(self.bus.get("loop"))):      # the learned gait takes over a body in motion
                return {}
        if self.active == "nav_walk" and self.mode in ("go", "hold") and self._runs(self.bus.get("loop")):
            self.active = None          # the goal now asks for a pace: change gait at once instead of walking it out
        if self.mode != "stop" and self.active not in self.GO:       # (re)start: fold any extended arm, then go
            self._choose(self.bus.get("loop"))
            self.bus["route"] = plan_route(d, *goal) if self.walker is self.stepper else [goal]       # the learned gait is for open floor: straight there
            self.bus["wp_idx"] = 0
            q = state["motors"]["q"]
            far = any(abs(q[e] - 1.0) > 0.55 or abs(q[s] - 0.1) > 0.45 for e, s in ((L_ELB, L_SH_P), (R_ELB, R_SH_P)))
            self.mode, self.t = ("fold" if far and self.walker is self.stepper else "go"), 0.0
            self.walker.reset(q_cmd)
        self.t += DT
        if self.mode in ("fold", "hold"):
            q, kp, kd = self._stand(state, q_cmd)
            if self.mode == "fold" and self.t >= 0.70:
                self.mode = "go"
                self.walker.reset(q)
        else:
            route = self.bus["route"] or [goal]
            i = min(self.bus.get("wp_idx", 0), len(route) - 1)
            last = i == len(route) - 1
            aim = self.aim if last and self.walker is self.stepper else 0.0       # plants land ~2 cm past the target along the heading: aim short
            wx, wy, ww = route[i]
            if self.bus.get("halt") and self.walker is self.runner and self.mode == "go" and self.walker.mode == "go":
                self.walker.mode, self.walker.t = "plant", 0.0
            self.runner.n["v"] = min(self.bus.get("pace") or 0.0, self.runner.gait.vmax)
            q, kp, kd, planted = self.walker.step(state, q_cmd, (wx - aim * math.cos(ww), wy - aim * math.sin(ww), ww), through=self.mode == "go" and (not last or self.bus.get("through", False)))
            if not last and math.hypot(route[i][0] - d["px"], route[i][1] - d["py"]) < PASS_R:
                self.bus["wp_idx"] = i + 1
            if planted and self.mode == "stop":
                self.reset(q)
            elif planted:
                self.mode, self.t = "hold", 0.0
        if self.mode == "stop":
            return {"step_stop": {"act": {"q": q, "kp": kp, "kd": kd}, "expect": {"derived.loco_settled": True}, "within": 950, "maintain": False, "want": 0.96, "channel": "rung"}}
        exp, within = ({"derived.nav_gain": {"delta_ge": 0.10}}, 4000) if d["nav_cost"] > 0.25 else ({"derived.step_aligned": True}, 7500)
        return {self.go_id: {"act": {"q": q, "kp": kp, "kd": kd}, "expect": exp, "within": within, "maintain": False, "want": 0.92, "channel": "rung"}}
