"""Layer 1 closed-loop omnidirectional micro-align rung composing TurnPrim (500 Hz)."""
import json
import math
from pathlib import Path

from prim_balance_reflex import balance_reflex, squat_manifold
from prim_gait_turn import TurnPrim
from prim_gait_walk import wrap_angle
from prim_spec import DT, clamp

_PARAMS_PATH = Path(__file__).resolve().parent / "loco_params.json"
_MICRO_MODES = ("MICRO_ALIGN", "STOP_MICRO", "SETTLE_MICRO")


class MicroAlignRung:
    """Fine <=11 cm closed-loop XY+yaw micro-stepping with 500 Hz tilt safety guard."""

    IDS = ("micro_align", "micro_stop")

    def __init__(self, robot, nav_bus):
        self.robot = robot
        self.bus = nav_bus
        cfg = json.loads(_PARAMS_PATH.read_text(encoding="utf-8"))
        self.turner = TurnPrim(robot, cfg["turn"])
        self.reset()

    def reset(self, q_now=None):
        self.mode, self.mode_t, self.replans = "IDLE", 0.0, 0
        self.vf_f = self.vl_f = self.yr_f = 0.0
        self.need_stop = False
        self.active = None
        self.tgt = None
        self.turner.reset(q_now)

    def _set_mode(self, m, q_cmd):
        self.mode, self.mode_t = m, 0.0
        if m == "MICRO_ALIGN":
            self.vf_f = self.vl_f = self.yr_f = 0.0
            self.turner.reset(q_cmd)

    def _errs(self, state):
        d = state["derived"]
        tx, ty, tyaw = self.bus["goal"]
        xf = d["axes"][0]
        yaw = math.atan2(xf[1], xf[0])
        dx, dy = tx - d["px"], ty - d["py"]
        ye = wrap_angle(tyaw - yaw)
        return dx, dy, math.hypot(dx, dy), yaw, ye

    def attach_derived(self, state, d):
        if self.bus.get("goal") is None:
            d["micro_err"], d["step_aligned"] = 0.0, False
            self.bus["micro_active"] = self.bus["aligned"] = False
            return
        dx, dy, _, _, ye = self._errs(state)
        ptol, ytol = self.bus["pos_tol"], self.bus["yaw_tol"]
        d["micro_err"] = max(abs(dx), abs(dy), 0.35 * abs(ye))
        m_act = self.mode in _MICRO_MODES
        self.bus["micro_active"] = m_act
        v, a = state["body"]["pelvis_vel"], state["body"]["pelvis_angvel"]
        settled = (
            not m_act and not self.bus.get("corridor_active")
            and abs(v[0]) < 0.05 and abs(v[1]) < 0.05 and abs(a[0]) < 0.14 and abs(a[1]) < 0.14
            and d["upright"] >= 0.88 and d["min_fn"] >= 60.0
        )
        aligned = settled and abs(dx) <= ptol and abs(dy) <= ptol and abs(ye) <= ytol
        self.bus["aligned"] = aligned
        d["step_aligned"] = aligned

    def on_result(self, res, q_cmd):
        if res.get("id") == "micro_align" and not res.get("kept") and self.mode in _MICRO_MODES:
            self.need_stop = True
            if self.mode == "MICRO_ALIGN":
                self._set_mode("STOP_MICRO", q_cmd)

    def on_handoff(self, active_id, q_cmd, state):
        if active_id in self.IDS:
            if active_id != self.active and self.mode not in _MICRO_MODES:
                self.reset(q_cmd)
            self.active = active_id
        else:
            if self.active in self.IDS and self.mode not in _MICRO_MODES:
                self.reset(q_cmd)
            self.active = None

    def _bal(self, body, d, q_cmd):
        base = squat_manifold(self.robot, 1.0, tuck_arms=(d["py"] > -0.98))
        tgt = balance_reflex(self.robot, base, body, d, squat_s=1.0)
        return self.robot.slew(q_cmd, tgt, max_rate=3.8), self.robot.kp_bal, self.robot.kd_bal

    def _step_micro(self, state, q_cmd):
        body, q_now, d = state["body"], state["motors"]["q"], state["derived"]
        xf, yl, _ = d["axes"]
        tx, ty, tyaw = self.bus["goal"]
        ptol, ytol = self.bus["pos_tol"], self.bus["yaw_tol"]
        if self.tgt is None or math.hypot(tx - self.tgt[0], ty - self.tgt[1]) > 0.008 or abs(wrap_angle(tyaw - self.tgt[2])) > 0.02:
            self.tgt = (tx, ty, tyaw)
            self.replans = 0
            self._set_mode("MICRO_ALIGN", q_cmd)

        dx, dy, _, yaw, ye = self._errs(state)
        cy, sy = math.cos(yaw), math.sin(yaw)
        ef, el = dx * cy + dy * sy, -dx * sy + dy * cy
        self.mode_t += DT
        done = False

        if self.mode == "IDLE":
            self._set_mode("SETTLE_MICRO" if (abs(dx) <= ptol and abs(dy) <= ptol and abs(ye) <= ytol) else "MICRO_ALIGN", q_cmd)

        if self.mode == "MICRO_ALIGN":
            if d["upright"] < 0.935:
                self.need_stop = True
                self._set_mode("STOP_MICRO", q_cmd)
            else:
                bf = clamp(0.75 * ef + 0.006, -0.024, 0.024)
                bl = clamp(0.75 * el + 0.004, -0.024, 0.024)
                if d.get("cortex_edge_jump", 0.0) > 0.45 and d.get("min_m", 1.0) < 0.30:
                    bf = clamp(bf + d.get("cortex_avoid_fwd", 0.0), -0.024, 0.024)
                    bl = clamp(bl + d.get("cortex_avoid_lat", 0.0), -0.024, 0.024)
                bn = math.hypot(bf, bl)
                if bn > 0.028:
                    sc = 0.028 / bn; bf *= sc; bl *= sc
                yr = clamp(2.0 * ye - 0.05, -0.22, 0.22)
                self.vf_f += 0.04 * (bf - self.vf_f)
                self.vl_f += 0.04 * (bl - self.vl_f)
                self.yr_f += 0.04 * (yr - self.yr_f)
                qc, kp, kd = self.turner.step(body, q_now, xf, yl, yaw_rate=self.yr_f, fwd_bias=self.vf_f, lat_bias=self.vl_f)
                st_p, st_y = max(0.013, ptol * 0.92), max(0.036, ytol * 0.92)
                if (abs(dx) <= st_p and abs(dy) <= st_p and abs(ye) <= st_y and self.mode_t >= 0.35) or self.mode_t >= 5.0:
                    self._set_mode("STOP_MICRO", qc)
                return qc, kp, kd, False

        if self.mode == "STOP_MICRO":
            qc, kp, kd = self.turner.step(body, q_now, xf, yl, stopping=True)
            if self.mode_t >= 0.90:
                self._set_mode("SETTLE_MICRO", qc)
        elif self.mode == "SETTLE_MICRO":
            qc, kp, kd = self._bal(body, d, q_cmd)
            v, a = body["pelvis_vel"], body["pelvis_angvel"]
            st = abs(v[0]) < 0.04 and abs(v[1]) < 0.04 and abs(a[0]) < 0.12 and abs(a[1]) < 0.12
            if (self.mode_t >= 0.55 and st) or self.mode_t >= 1.05:
                if self.need_stop or (abs(dx) <= ptol and abs(dy) <= ptol and abs(ye) <= ytol):
                    self._set_mode("DONE", qc)
                elif self.replans < 4:
                    self.replans += 1
                    self._set_mode("MICRO_ALIGN", qc)
                else:
                    self._set_mode("DONE", qc)
        else:
            qc, kp, kd = self._bal(body, d, q_cmd)
            done = True
        return qc, kp, kd, done

    def propose(self, state, q_cmd):
        if self.bus.get("goal") is None or self.bus.get("corridor_active"):
            return {}
        d = state["derived"]
        mid = self.mode in _MICRO_MODES
        if d["upright"] < 0.72 or d["z"] < 0.55:
            self.reset()
            return {}
        if self.need_stop:
            qc, kp, kd, done = self._step_micro(state, q_cmd)
            if done or not mid:
                self.reset(qc)
            return {"micro_stop": {"act": {"q": qc, "kp": kp, "kd": kd}, "expect": {"derived.loco_settled": True}, "within": 950, "maintain": False, "want": 0.96, "channel": "rung"}}

        if self.bus.get("aligned"):
            return {}
        dx, dy, dist, _, ye = self._errs(state)
        route = self.bus.get("route") or []
        on_last = self.bus.get("wp_idx", 0) >= max(0, len(route) - 1)
        if not mid:
            v = state["body"]["pelvis_vel"]
            if not on_last or dist > 0.14 or abs(ye) > 0.45 or d["min_fn"] < 70.0 or abs(v[0]) > 0.06 or abs(v[1]) > 0.06:
                return {}
        qc, kp, kd, done = self._step_micro(state, q_cmd)
        if done and not self.bus.get("aligned"):
            self.reset(qc)
        ptol = self.bus["pos_tol"]
        if d["micro_err"] > ptol + 0.025:
            exp, w = {"derived.micro_err": {"delta_le": -0.015}}, 4500
        elif d["micro_err"] > ptol:
            exp, w = {"derived.micro_err": {"<=": ptol}}, 5500
        else:
            exp, w = {"derived.step_aligned": True}, 6500
        return {"micro_align": {"act": {"q": qc, "kp": kp, "kd": kd}, "expect": exp, "within": w, "maintain": False, "want": 0.94, "channel": "rung"}}
