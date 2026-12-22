"""Layer 1 closed-loop omnidirectional micro-align rung composing TurnPrim (500 Hz)."""
import json
import math
from pathlib import Path

from prim_balance_reflex import balance_reflex, squat_manifold
from prim_gait_turn import TurnPrim
from prim_gait_walk import wrap_angle
from prim_spec import DT, L_ELB, L_SH_P, R_ELB, R_SH_P, clamp

_PARAMS_PATH = Path(__file__).resolve().parent / "loco_params.json"
_MICRO_MODES = ("MICRO_ALIGN", "STOP_MICRO", "SETTLE_MICRO")
KF, KL, SF_MAX, SL_MAX, BIAS_K, KY, YAW_MODE, KV, YGATE = 0.55, 0.55, 0.045, 0.055, 1.0, 2.0, "feet", 0.3, 0.3
VLP_T = 0.33


class MicroAlignRung:
    """Fine <=11 cm closed-loop XY+yaw micro-stepping with 500 Hz tilt safety guard."""

    IDS = ("micro_align", "micro_stop")

    FOLD_FIRST = True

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
        self.fold_t = None
        self.off = self.est = self.yest = None
        self.ybuf, self.yk, self.ys, self.yc = None, 0, 0.0, 0.0
        self.turner.reset(q_now)

    def _set_mode(self, m, q_cmd):
        self.mode, self.mode_t = m, 0.0
        if m == "MICRO_ALIGN":
            self.vf_f = self.vl_f = self.yr_f = 0.0
            self.off = self.est = self.yest = None
            self.vfl = self.vll = 0.0
            self.ybuf, self.yk, self.ys, self.yc = None, 0, 0.0, 0.0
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
        # Fold first, then step: an arm left extended by a task strategy is tucked on a no-step balance before micro-stepping.
        # Reach signature only (elbow nearly straight or shoulder raised forward): both standing arm poses (1.25/0.05, 0.60/0.18) pass.
        far = any(q_now[e] < 0.30 or q_now[sp] < -0.25 for e, sp in ((L_ELB, L_SH_P), (R_ELB, R_SH_P)))
        if self.FOLD_FIRST and self.fold_t is None and far and (self.tgt is None or self.mode == "IDLE"):
            self.fold_t = 0.0
        if self.fold_t is not None:
            self.fold_t += DT
            qc, kp, kd = self._bal(body, d, q_cmd)
            if (not far and self.fold_t >= 0.40) or self.fold_t >= 1.60:
                self.fold_t = None
                self.turner.reset(qc)
            return qc, kp, kd, False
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
                lf, rf = body["l_foot"], body["r_foot"]
                mx, my = 0.5 * (lf[0] + rf[0]), 0.5 * (lf[1] + rf[1])
                fyaw = math.atan2(lf[1] - rf[1], lf[0] - rf[0]) - 0.5 * math.pi
                if self.off is None:
                    self.off = (d["px"] - mx, d["py"] - my, wrap_angle(yaw - fyaw))
                hds = 0.5 * self.turner.p["ds_frac"]
                ph = self.turner.phase
                if self.est is None or ph < hds or ph >= 1.0 - hds:
                    self.est = (mx + self.off[0], my + self.off[1])
                    self.yest = wrap_angle(fyaw + self.off[2])
                if YAW_MODE == "avg":
                    if self.ybuf is None:
                        nb = max(1, int(2.0 * self.turner.p["t_step"] / DT))
                        self.ybuf = [(math.sin(yaw), math.cos(yaw))] * nb
                        self.ys, self.yc = nb * math.sin(yaw), nb * math.cos(yaw)
                    s0, c0 = self.ybuf[self.yk]
                    s1, c1 = math.sin(yaw), math.cos(yaw)
                    self.ybuf[self.yk] = (s1, c1)
                    self.yk = (self.yk + 1) % len(self.ybuf)
                    self.ys += s1 - s0
                    self.yc += c1 - c0
                    ye = wrap_angle(tyaw - math.atan2(self.ys, self.yc))
                elif YAW_MODE == "feet":
                    ye = wrap_angle(tyaw - self.yest)
                ex, ey = tx - self.est[0], ty - self.est[1]
                ef, el = ex * cy + ey * sy, -ex * sy + ey * cy
                vw = body["pelvis_vel"]
                vfb, vlb = vw[0] * cy + vw[1] * sy, -vw[0] * sy + vw[1] * cy
                if VLP_T > 0.0:
                    a = DT / VLP_T
                    self.vfl += a * (vfb - self.vfl)
                    self.vll += a * (vlb - self.vll)
                    vfb, vlb = self.vfl, self.vll
                g = clamp(1.0 - abs(ye) / YGATE, 0.0, 1.0) if YGATE > 0.0 else 1.0
                sf = g * clamp(KF * ef - KV * vfb, -SF_MAX, SF_MAX)
                sl = g * clamp(KL * el - KV * vlb, -SL_MAX, SL_MAX)
                if sy > 0.5 and (self.est[1] >= ty - 0.005 or d["py"] > -0.875):
                    sf = min(sf, 0.0)
                bf = clamp(BIAS_K * (0.95 * ef + 0.008), -0.030, 0.030)
                bl = clamp(BIAS_K * (0.95 * el + 0.004), -0.030, 0.030)
                if sy > 0.5 and (self.est[1] >= ty - 0.005 or d["py"] > -0.875):
                    bf = min(bf, 0.005)
                bn = math.hypot(bf, bl)
                if bn > 0.032:
                    sc = 0.032 / bn; bf *= sc; bl *= sc
                yr = clamp(KY * ye - 0.05, -0.22, 0.22)
                self.vf_f += 0.04 * (bf - self.vf_f)
                self.vl_f += 0.04 * (bl - self.vl_f)
                self.yr_f += 0.04 * (yr - self.yr_f)
                qc, kp, kd = self.turner.step(body, q_now, xf, yl, yaw_rate=self.yr_f, fwd_bias=self.vf_f, lat_bias=self.vl_f, step_f=sf, step_l=sl)
                st_p, st_y = max(0.013, ptol * 0.92), max(0.036, ytol * 0.92)
                if (abs(ex) <= st_p and abs(ey) <= st_p and abs(ye) <= st_y and self.mode_t >= 0.35) or self.mode_t >= 5.0:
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
        micro_r = 0.28 if (d["py"] > -1.25 and abs(ye) <= 0.45) else 0.14
        if not mid:
            v = state["body"]["pelvis_vel"]
            if not on_last or dist > micro_r or abs(ye) > 0.45 or d["min_fn"] < 70.0 or abs(v[0]) > 0.06 or abs(v[1]) > 0.06:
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
