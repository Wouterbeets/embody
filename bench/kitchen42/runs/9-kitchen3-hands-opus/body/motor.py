"""Thin Pantheon dispatcher (< 120 lines) — emits competing L1/L2 rung proposals to embody.Loop.

Zero phase-machine if/elif glue and zero legacy monoliths: every 500 Hz tick, all
Layer 1 micro-skills and Layer 2 competing task strategy rungs propose simultaneously
with falsifiable expectations; embody.Loop chooses by want * trust and executes
automatic EWMA conditional fallback at every layer.
"""
import math

import l0_spec
from l1_catch import CatchReflex
from prim_cortex_edge import CortexEdgePrim
from prim_eye import EyePrim
from prim_interp import build_floor_library
from prim_jepa import JepaObserver
from prim_spec import DT, N_MOTORS, RobotModel, compute_derived
from rung_balance import BalanceRung
from rung_transit import TransitRung
from rung_kip_up import KipUpRung
from rung_roll_supine import RollSupineRung
from rung_safe import SafeRung
from rung_task_fixture import FixtureTaskRung
from rung_task_pickplace import PickPlaceTaskRung
from rung_wall_escape import RestReflex, WallEscapeRung

HAND_OFF = 3           # frames in a row a hand is seen elsewhere than the joints say: tell it


class Body:
    def __init__(self):
        self.robot = RobotModel()
        self.lib = build_floor_library(self.robot)
        self.jepa = JepaObserver()
        self.cortex = CortexEdgePrim()
        self.eye = EyePrim()
        self.loop = None  # optionally bound by servo.py for EWMA trust queries
        self.nav_bus = {"goal_key": None, "goal": None, "pos_tol": 0.018, "yaw_tol": 0.045, "route": [], "wp_idx": 0, "aligned": False, "corridor_active": False, "micro_active": False}
        self.task_rungs = [
            FixtureTaskRung(self.robot, self.nav_bus),
            PickPlaceTaskRung(self.robot, self.nav_bus),
        ]
        self.corridor_rung = TransitRung(self.robot, self.nav_bus)
        self.rest = RestReflex()
        self.catch = CatchReflex(l0_spec.RobotModel())
        # r018: the catch guards stand / walk / align / stop only. Task strategies were qualified without it (a catch mid-reach
        # voids the bet); to arm it during tasks: self.catch.task_ids = frozenset(all strategy ids) after a paired sim gate.
        self.catch.task_ids = frozenset()
        self.floor_rungs = [
            SafeRung(self.robot),
            WallEscapeRung(self.robot, self.lib),
            RollSupineRung(self.robot, self.lib),
            KipUpRung(self.robot, self.lib),
        ]
        self.rungs = [
            *self.floor_rungs,
            BalanceRung(self.robot),
            self.corridor_rung,
            *self.task_rungs,
        ]
        self.q_cmd = None
        self.active_id = None
        self.last_state, self.off_told = None, {}
        self.squat_ready_ticks = self.hung_ticks = 0
        self.stand_ticks = 0
        self.best_stand_s = 0.0
        self.events_out = []

    def observe(self, state, mem=None):
        """Attach 500 Hz derived physical features BEFORE Loop.observe() evaluates expectations."""
        d = compute_derived(state)
        if d["upright"] > 0.58 and d["z"] > 0.28 and d["min_fn"] > 35.0 and d["sum_fn"] > 120.0:
            self.squat_ready_ticks += 1
        else:
            self.squat_ready_ticks = 0
        d["squat_ready"] = self.squat_ready_ticks >= 15
        # held off the floor by something that is not the feet (hung up in an open appliance door, on a stool, over a drawer)
        hung = 0.30 < d["z"] < 0.72 and d["upright"] < 0.85 and d["sum_fn"] < 80.0
        self.hung_ticks = min(1500, self.hung_ticks + 1) if hung else max(0, self.hung_ticks - 4)
        d["lodged"] = self.hung_ticks >= 1000
        state["derived"] = d
        self.last_state = state
        if self.q_cmd is None:
            app = state.get("applied") or {}
            aq = app.get("q")
            self.q_cmd = [float(x) for x in aq] if (app.get("active") and isinstance(aq, list) and len(aq) == N_MOTORS) else list(state["motors"]["q"])
        self.catch.observe(state, d, self.active_id)
        if self.nav_bus.pop("eye_forget", False):
            self.eye.forget()
        self.eye.update(state, d)
        d["tracks"], d["hands"], d["eye_tick"] = self.eye.tracks, self.eye.body.hands, self.eye.tick
        for side, h in d["hands"].items():
            if h["state"] == "off" and h["frames"] == HAND_OFF and self.off_told.get(side) != self.eye.frames:
                self.off_told[side] = self.eye.frames
                self.events_out.append({"name": "body.hand_off", "payload": {"tick": state.get("tick", 0), "side": side, "err_px": [round(v, 1) for v in h["err"]], "rung": self.active_id}})
        # L2 task rungs publish winning strategy goal before L1 step rungs compute nav/micro errors
        for tr in self.task_rungs:
            tr.attach_derived(state, d, self.loop)
        self.corridor_rung.attach_derived(state, d)
        if d["upright"] > 0.90 and d["z"] > 0.65 and d["min_fn"] > 80.0:
            self.stand_ticks += 1
            self.best_stand_s = max(self.best_stand_s, self.stand_ticks * DT)
        else:
            self.stand_ticks = 0
        self.jepa.update(state, d, self.q_cmd)
        self.cortex.update(state, d, self.q_cmd)
        d["jepa_voe"] = round(float(self.jepa.voe), 4)
        d["jepa_surprise"] = round(float(self.jepa.surprise), 2)
        if self.jepa.last_stats:
            d["jepa_ag"] = float(self.jepa.last_stats.get("action_gain", 0.0))

    def propose(self, state):
        """Collect competing proposals from all L1/L2 rungs for embody.Loop.choose()."""
        proposals = {}
        # L0 spine: the always-on catch reflex (capture-point fall detector + capture stepping) preempts every rung bottom-up.
        caught = self.catch.propose(state, self.q_cmd) if state["body"].get("valid", True) else None
        rest = self.rest.propose(state["derived"], state["motors"]["q"])
        if rest:
            proposals[self.rest.ID] = rest
        elif caught:
            proposals[self.catch.ID] = caught
        else:
            for rung in self.rungs:
                proposals.update(rung.propose(state, self.q_cmd))
        # Concurrent 10 Hz async monitor channel (never competes with 500 Hz 'body' motor slot)
        if self.jepa.last_stats:
            proposals["jepa_monitor"] = {
                "act": {"monitor": "jepa"},
                "expect": {"derived.jepa_ag": {">=": 0.10}},
                "within": 250,
                "maintain": True,
                "want": 0.50,
                "channel": "jepa",
                "owns": ("monitor",),
                "every": 50,
                "async": True,
                "skill": "jepa_monitor",
            }
        # Idle never outbids a READY task strategy: strategies folded to trust <= .125 (want*trust < balance_stand .25*.5) left the
        # body standing ALIGNED at the stance without ever firing (OpenCabinet visit 5, OpenMicrowave lap 2 visit 8). A strategy
        # bet is only proposed while standing aligned (or mid-pass), so there the idle hold yields; trust still orders strategies.
        if "balance_stand" in proposals and any(p.get("task_strategy") for p in proposals.values()):
            proposals["balance_stand"] = dict(proposals["balance_stand"], want=0.01)
        # Concurrent 20 Hz async cortex edge-detection slot (owns=('cortex',))
        proposals["cortex_edge"] = {
            "act": {"monitor": "cortex"},
            "expect": {"derived.cortex_ok": True},
            "within": 150,
            "maintain": True,
            "want": 0.50,
            "channel": "cortex",
            "owns": ("cortex",),
            "every": 25,
            "async": True,
            "skill": "cortex_edge",
        }
        return proposals

    def after_step(self, step, mem=None):
        """Synchronize winning rung handoffs, command state, and rung transition events."""
        state = self.last_state
        res = step.get("result")
        if res is not None:
            for r in (res if isinstance(res, list) else [res]):
                for rung in self.rungs:
                    if hasattr(rung, "on_result"):
                        rung.on_result(r, self.q_cmd)
        bet = step.get("bet")
        if not bet:
            return
        act = bet.get("act")
        if isinstance(act, dict) and isinstance(act.get("q"), list):
            self.q_cmd = list(act["q"])
        new_id = bet.get("id")
        if new_id != self.active_id:
            prev_id = self.active_id
            self.active_id = new_id
            d = state["derived"]
            if new_id == self.catch.ID:
                self.corridor_rung.reset(self.q_cmd)
            self.events_out.append({
                "name": "rung.transition",
                "payload": {
                    "tick": state.get("tick", 0),
                    "from": prev_id,
                    "to": new_id,
                    "wake": step.get("wake"),
                    "z": round(d["z"], 3),
                    "up": round(d["upright"], 3),
                    "mm": round(d["min_m"], 2),
                },
            })
        for rung in self.rungs:
            rung.on_handoff(self.active_id, self.q_cmd, state)

    def pop_events(self):
        ev, self.events_out = self.events_out, []
        return ev

    def status_info(self):
        d = self.last_state["derived"] if self.last_state else {}
        info = {
            "phase": self.active_id or "INIT",
            "task": (self.last_state.get("task") or {}).get("name") if self.last_state else None,
            "st_s": round(self.stand_ticks * DT, 1),
            "best_st": round(self.best_stand_s, 1),
            "mm": round(d.get("min_m", 1.5), 2),
        }
        if self.active_id in ("nav_walk", "step_stop"):
            info["me"] = round(d.get("micro_err", 0.0), 3)
            info["wp"] = f"{self.nav_bus['wp_idx']}/{len(self.nav_bus['route'])}"
        body = self.eye.body
        if body.hands:         # predicted against seen: state, and pixels between them
            info["hands"] = {k[0]: [h["state"], h["err"] and round(math.hypot(*h["err"]), 1)] for k, h in body.hands.items()}
            info["shift"], info["late_ms"] = [round(v, 1) for v in body.shift], round(1e3 * self.eye.late)
        if self.jepa.last_stats:
            info["jc"] = round(self.jepa.last_stats.get("competence", 0.0), 3)
            info["jag"] = round(self.jepa.last_stats.get("action_gain", 0.0), 3)
        return info

    def save_state(self):
        self.jepa.save()
        return {"active_id": self.active_id, "best_stand_s": round(self.best_stand_s, 2)}

    def close(self):
        self.jepa.close()
