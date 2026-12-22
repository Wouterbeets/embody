"""Layer 1 multi-waypoint corridor navigation & safe swing-foot landing rung (500 Hz)."""
import json
import math
from pathlib import Path

from prim_balance_reflex import balance_reflex, squat_manifold
from prim_gait_turn import TurnPrim
from prim_gait_walk import WalkPrim, wrap_angle
from prim_spec import DT, HALF_PI, L_ELB, L_SH_P, R_ELB, R_SH_P, clamp

_PARAMS_PATH = Path(__file__).resolve().parent / "loco_params.json"
_WALK_MODES = ("TUCK_PREP", "TURN_TO_WP", "WALK_TO_WP", "STOP_WALK", "STOP_TURN", "SETTLE_MID", "TURN_TO_YAW", "SETTLE_FINAL")


def plan_corridor_route(px, py, tx, ty, tyaw):
    """Collision-free open-floor waypoints [(wx, wy, wyaw, skip_yaw), ...] to (tx, ty, tyaw)."""
    pts = []
    if px > 4.25:
        pts.append((3.75, min(py, -1.78), 0.0, True))
    elif py < -2.10:
        pts.append((clamp(px, 0.75, 3.90), -1.65, 0.0, True))
    cx, cy = (pts[-1][0], pts[-1][1]) if pts else (px, py)
    # Transit lane at y = -1.58 clears any open oven, dishwasher, or drawer doors
    if cy > -1.30 and abs(cx - tx) > 0.28:
        pts.append((clamp(cx, 0.55, 4.20), -1.58, 0.0, True))
        cx, cy = pts[-1][0], pts[-1][1]
    if abs(cx - tx) > 0.25 or cy < -1.68:
        ax = 3.77 if (3.55 <= tx <= 3.82) else (2.46 if (2.45 <= tx <= 2.56) else tx)
        pts.append((ax, -1.58, HALF_PI, True))
    pts.append((tx, ty, tyaw, False))
    out, prev_x, prev_y = [], px, py
    for idx, wp in enumerate(pts):
        if idx == len(pts) - 1 or math.hypot(wp[0] - prev_x, wp[1] - prev_y) >= 0.18:
            out.append(wp)
            prev_x, prev_y = wp[0], wp[1]
    return out


class CorridorRung:
    """Composes WalkPrim + TurnPrim for safe corridor walking and swing-foot step_stop."""

    IDS = ("nav_walk", "step_stop")

    def __init__(self, robot, nav_bus):
        self.robot = robot
        self.bus = nav_bus
        cfg = json.loads(_PARAMS_PATH.read_text(encoding="utf-8"))
        self.cfg = dict(cfg["nav"])
        self.walker = WalkPrim(robot, cfg["walk"])
        self.turner = TurnPrim(robot, cfg["turn"])
        self.reset()

    def reset(self, q_now=None):
        self.mode, self.mode_t, self.next_mode = "IDLE", 0.0, "DONE"
        self.replans = self.yaw_replans = 0
        self.yr_filt = 0.0
        self.need_stop = False
        self.active = None
        self.wp_tgt = None
        self.walker.reset(q_now)
        self.turner.reset(q_now)

    def _set_mode(self, m, q_cmd):
        self.mode, self.mode_t = m, 0.0
        if m == "WALK_TO_WP":
            self.yr_filt = 0.0
            self.walker.reset(q_cmd)
        elif m in ("TURN_TO_WP", "TURN_TO_YAW"):
            self.turner.reset(q_cmd)

    def request_stop(self, q_cmd):
        if self.mode in ("TURN_TO_WP", "TURN_TO_YAW"):
            self.need_stop, self.next_mode = True, "DONE_NOW"
            self._set_mode("STOP_TURN", q_cmd)
        elif self.mode == "WALK_TO_WP":
            self.need_stop, self.next_mode = True, "DONE_NOW"
            self._set_mode("STOP_WALK", q_cmd)
        elif self.mode in ("STOP_WALK", "STOP_TURN", "SETTLE_MID"):
            self.need_stop, self.next_mode = True, "DONE_NOW"
        else:
            self.reset(q_cmd)

    def _bal(self, body, d, q_cmd, tuck=True):
        base = squat_manifold(self.robot, 1.0, tuck_arms=tuck)
        tgt = balance_reflex(self.robot, base, body, d, squat_s=1.0)
        return self.robot.slew(q_cmd, tgt, max_rate=3.8), self.robot.kp_bal, self.robot.kd_bal

    def attach_derived(self, state, d):
        if self.bus.get("goal") is None:
            d["nav_cost"], d["loco_settled"] = 0.0, True
            return
        route = self.bus.get("route") or []
        wi = min(self.bus.get("wp_idx", 0), max(0, len(route) - 1))
        wp = route[wi] if route else (*self.bus["goal"], False)
        xf = d["axes"][0]
        yaw = math.atan2(xf[1], xf[0])
        dx, dy = wp[0] - d["px"], wp[1] - d["py"]
        wd = math.hypot(dx, dy)
        ae = abs(wrap_angle((math.atan2(dy, dx) if wd > 0.14 else wp[2]) - yaw))
        d["nav_cost"] = wd + 0.35 * ae
        d["loco_settled"] = (self.mode in ("IDLE", "DONE")) and (not self.bus.get("micro_active")) and d["upright"] >= 0.85 and d["min_fn"] >= 60.0
        self.bus["corridor_active"] = self.mode in _WALK_MODES

    def on_result(self, res, q_cmd):
        if res.get("id") == "nav_walk" and not res.get("kept") and self.mode in _WALK_MODES:
            self.request_stop(q_cmd)

    def on_handoff(self, active_id, q_cmd, state):
        if active_id in self.IDS:
            if active_id != self.active and self.mode not in _WALK_MODES:
                self.reset(q_cmd)
            self.active = active_id
        else:
            if self.active in self.IDS and self.mode not in _WALK_MODES:
                self.reset(q_cmd)
            self.active = None

    def _step_wp(self, state, q_cmd, wp):
        body, q_now, d = state["body"], state["motors"]["q"], state["derived"]
        xf, yl, _ = d["axes"]
        tx, ty, tyaw, skip_y = wp
        if self.wp_tgt is None or math.hypot(tx - self.wp_tgt[0], ty - self.wp_tgt[1]) > 0.02:
            self.wp_tgt = (tx, ty, tyaw)
            self.replans = self.yaw_replans = 0
            self.mode, self.mode_t = "IDLE", 0.0
        yaw = math.atan2(xf[1], xf[0])
        dx, dy = tx - d["px"], ty - d["py"]
        d_wp = math.hypot(dx, dy)
        b_err = wrap_angle((math.atan2(dy, dx) if d_wp > 1e-4 else tyaw) - yaw)
        y_err = wrap_angle(tyaw - yaw)
        along = dx * math.cos(yaw) + dy * math.sin(yaw)
        c, self.mode_t = self.cfg, self.mode_t + DT
        done = False

        if self.mode == "IDLE":
            # Either arm: a right-arm reach left extended by a task strategy must fold (TUCK_PREP) before the first step.
            untucked = any(abs(q_now[e] - 1.25) > 0.12 or abs(q_now[sp] - 0.05) > 0.06 for e, sp in ((L_ELB, L_SH_P), (R_ELB, R_SH_P)))
            nxt = "TURN_TO_YAW" if d_wp <= c["pos_tol_m"] else ("TURN_TO_WP" if abs(b_err) > c["turn_enter_rad"] else "WALK_TO_WP")
            if d_wp <= c["pos_tol_m"] and (skip_y or abs(y_err) <= c["yaw_tol_rad"]):
                self._set_mode("SETTLE_FINAL", q_cmd)
            elif untucked:
                self.next_mode = nxt
                self._set_mode("TUCK_PREP", q_cmd)
            else:
                self._set_mode(nxt, q_cmd)

        if self.mode == "TUCK_PREP":
            qc, kp, kd = self._bal(body, d, q_cmd, True)
            v, a = body["pelvis_vel"], body["pelvis_angvel"]
            if (self.mode_t >= 0.85 and abs(v[0]) < 0.03 and abs(v[1]) < 0.03 and abs(a[0]) < 0.08 and abs(a[1]) < 0.08) or self.mode_t >= 1.60:
                self._set_mode(self.next_mode, qc)
        elif self.mode == "TURN_TO_WP":
            yr = clamp(c["yaw_rate_turn_kp"] * b_err, -c["yaw_rate_turn_max"], c["yaw_rate_turn_max"])
            if abs(b_err) > 0.16 and abs(yr) < c["yaw_rate_turn_min"]:
                yr = c["yaw_rate_turn_min"] if b_err > 0.0 else -c["yaw_rate_turn_min"]
            fb = -0.024 if (d["min_m"] < 0.34 and abs(b_err) > 1.2) else 0.0
            qc, kp, kd = self.turner.step(body, q_now, xf, yl, yaw_rate=yr, fwd_bias=fb)
            if abs(b_err) <= c["turn_exit_rad"] or self.mode_t >= 7.5:
                self.next_mode = "WALK_TO_WP" if abs(b_err) <= c["turn_exit_rad"] else "CHECK_POS"
                self._set_mode("STOP_TURN", qc)
        elif self.mode == "WALK_TO_WP":
            vc = c["v_walk_nom"] if d_wp > c["slow_dist_m"] else c["v_walk_slow"] + (c["v_walk_nom"] - c["v_walk_slow"]) * (d_wp / max(0.05, c["slow_dist_m"]))
            yr_r = 0.0 if d_wp < 0.14 else clamp(c["yaw_rate_walk_kp"] * b_err, -c["yaw_rate_walk_max"], c["yaw_rate_walk_max"])
            self.yr_filt += 0.02 * (yr_r - self.yr_filt)
            qc, kp, kd = self.walker.step(body, q_now, xf, yl, v_fwd=vc, yaw_rate=self.yr_filt)
            nds = self.walker.t_in_step < 0.055 or self.walker.t_in_step > self.walker.p["T"] - 0.055
            wpos = (d_wp <= c["pos_tol_m"] + c["stop_lead_m"] and self.mode_t >= 0.30) or (d_wp < 0.28 and along <= 0.020 and self.mode_t >= 0.40)
            wang = abs(b_err) > c["realign_rad"] and d_wp > 0.25 and self.mode_t >= 0.60
            if wpos or (wang and nds):
                self.next_mode = "CHECK_POS" if wpos else "TURN_TO_WP"
                self._set_mode("STOP_WALK", qc)
        elif self.mode == "STOP_WALK":
            qc, kp, kd = self.walker.step(body, q_now, xf, yl, stopping=True)
            if self.mode_t >= c["stop_walk_s"]:
                self._set_mode("SETTLE_MID", qc)
        elif self.mode == "STOP_TURN":
            qc, kp, kd = self.turner.step(body, q_now, xf, yl, stopping=True)
            if self.mode_t >= c["stop_turn_s"]:
                self._set_mode("SETTLE_MID", qc)
        elif self.mode == "SETTLE_MID":
            qc, kp, kd = self._bal(body, d, q_cmd, True)
            v, a = body["pelvis_vel"], body["pelvis_angvel"]
            st = abs(v[0]) < 0.06 and abs(v[1]) < 0.06 and abs(a[0]) < 0.15 and abs(a[1]) < 0.15 and abs(a[2]) < 0.25
            if (self.mode_t >= c["settle_mid_s"] and st) or self.mode_t >= c["settle_mid_s"] + 0.55:
                if self.next_mode == "DONE_NOW" or self.need_stop:
                    self._set_mode("DONE", qc)
                elif self.next_mode == "CHECK_POS":
                    if (not skip_y) and d["py"] > -1.25 and d_wp <= 0.26:
                        self._set_mode("TURN_TO_YAW" if abs(y_err) > 0.35 else "DONE", qc)
                    elif d_wp > c["pos_tol_m"] and self.replans < c["max_replans"]:
                        if d_wp > 0.14 and abs(b_err) > c["turn_enter_rad"]:
                            self.replans += 1; self._set_mode("TURN_TO_WP", qc)
                        elif abs(b_err) <= 0.55 and along > 0.025:
                            self.replans += 1; self._set_mode("WALK_TO_WP", qc)
                        else:
                            self._set_mode("SETTLE_FINAL" if (skip_y or abs(y_err) <= c["yaw_tol_rad"]) else "TURN_TO_YAW", qc)
                    else:
                        self._set_mode("SETTLE_FINAL" if (skip_y or abs(y_err) <= c["yaw_tol_rad"]) else "TURN_TO_YAW", qc)
                else:
                    self._set_mode(self.next_mode, qc)
        elif self.mode == "TURN_TO_YAW":
            yr = clamp(c["yaw_rate_turn_kp"] * y_err, -c["yaw_rate_turn_max"], c["yaw_rate_turn_max"])
            myr = 0.22 if abs(y_err) < 0.28 else c["yaw_rate_turn_min"]
            if abs(y_err) > 0.09 and abs(yr) < myr:
                yr = myr if y_err > 0.0 else -myr
            qc, kp, kd = self.turner.step(body, q_now, xf, yl, yaw_rate=yr)
            if abs(y_err) <= 0.045 or self.mode_t >= 7.5:
                self.next_mode = "SETTLE_FINAL"
                self._set_mode("STOP_TURN", qc)
        elif self.mode == "SETTLE_FINAL":
            qc, kp, kd = self._bal(body, d, q_cmd, d["py"] > -0.98)
            if self.mode_t >= c["settle_final_s"]:
                if (not skip_y) and d["py"] > -1.25 and d_wp <= 0.26 and abs(y_err) <= 0.42:
                    self._set_mode("DONE", qc)
                elif d_wp > max(0.115, c["pos_tol_m"] + 0.04) and self.replans < c["max_replans"]:
                    self.replans += 1
                    self._set_mode("TURN_TO_WP" if abs(b_err) > c["turn_enter_rad"] else "WALK_TO_WP", qc)
                elif not skip_y and abs(y_err) > max(0.075, c["yaw_tol_rad"] + 0.015) and self.yaw_replans < 2:
                    self.yaw_replans += 1
                    self._set_mode("TURN_TO_YAW", qc)
                else:
                    self._set_mode("DONE", qc)
        else:
            qc, kp, kd = self._bal(body, d, q_cmd, d["py"] > -0.98)
            done = True
        return qc, kp, kd, done

    def propose(self, state, q_cmd):
        if self.bus.get("goal") is None or self.bus.get("micro_active"):
            return {}
        d = state["derived"]
        mid = self.mode in _WALK_MODES
        if d["upright"] < 0.72 or d["z"] < 0.55:
            self.reset()
            return {}
        if not mid:
            v = state["body"]["pelvis_vel"]
            if d["z"] < 0.65 or d["upright"] < 0.90 or d["min_fn"] < 70.0 or abs(v[0]) > 0.06 or abs(v[1]) > 0.06:
                return {}
        if self.bus.get("aligned"):
            return {}
        tx, ty, tyaw = self.bus["goal"]
        route = self.bus.get("route") or plan_corridor_route(d["px"], d["py"], tx, ty, tyaw)
        self.bus["route"] = route
        wi = min(self.bus.get("wp_idx", 0), len(route) - 1)
        xf = d["axes"][0]
        dg, ye = math.hypot(tx - d["px"], ty - d["py"]), abs(wrap_angle(tyaw - math.atan2(xf[1], xf[0])))

        if self.need_stop:
            qc, kp, kd, done = self._step_wp(state, q_cmd, route[wi])
            if done or not mid:
                self.reset(qc)
            return {"step_stop": {"act": {"q": qc, "kp": kp, "kd": kd}, "expect": {"derived.loco_settled": True}, "within": 950, "maintain": False, "want": 0.96, "channel": "rung"}}

        micro_r = 0.28 if (d["py"] > -1.25 and ye <= 0.45) else 0.14
        if not mid and wi >= len(route) - 1 and dg <= micro_r and ye <= 0.45:
            return {}  # hand off to MicroAlignRung!

        if not mid and dg > 0.45 and wi >= len(route) - 1:
            self.bus["route"] = route = plan_corridor_route(d["px"], d["py"], tx, ty, tyaw)
            self.bus["wp_idx"] = wi = 0

        qc, kp, kd, done = self._step_wp(state, q_cmd, route[wi])
        if done:
            if wi < len(route) - 1:
                self.bus["wp_idx"] = wi + 1
                self.wp_tgt = None
                self.mode = "IDLE"
            else:
                self.reset(qc)
        return {"nav_walk": {"act": {"q": qc, "kp": kp, "kd": kd}, "expect": {"derived.nav_cost": {"delta_le": -0.025}}, "within": 4000, "maintain": False, "want": 0.92, "channel": "rung"}}
