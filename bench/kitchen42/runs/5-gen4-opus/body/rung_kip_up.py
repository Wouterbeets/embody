"""Layer 1 supine kip-up rung composing prim_interp (500 Hz).

Competes TWO genuinely distinct strategies:
1. kip_up: direct exact-r019 supine launch (conditional arm-untangle -> settle -> K1..K4).
2. kip_up_pivot: 0.87 s supine yaw-pivot to rotate out of MuJoCo pyramidal friction-cone
   anisotropy bands (e.g. 15-30 deg mod 90) before settling and launching K1..K4.
"""
from pathlib import Path

from k2_swing import Canary
from prim_interp import smoothstep_q
from prim_spec import DT, L_ELB, L_SH_P, L_SH_Y, R_ELB, R_SH_P, R_SH_Y


class KipUpRung:
    """Launch from flat supine floor posture into debounced bilateral squat."""

    ID = "kip_up"
    IDS = ("kip_up", "kip_up_pivot")
    K2_DITHERS = (0.27, 0.28, 0.26, 0.29, 0.31)

    def __init__(self, robot, lib):
        self.robot = robot
        self.kip_poses = lib["kip_poses"]
        self.kip_durs = lib["kip_durs"]
        self.arm_clear = lib["arm_clear"]
        self.supine_ready = lib["supine_ready"]
        self.piv_poses, self.piv_durs = lib["kip_pivot"]
        self.active = False
        self.active_id = None
        self.stage = "CLEAR"
        self.stage_t = 0.0
        self.total_t = 0.0
        self.q0 = None
        self.attempts = 0
        self.dir_misses = 0
        self.k2 = Canary(Path(__file__).with_name('k2_jepa.json'),
                         '46f254225b6e53d1d0b1c8a2220878e2d62fd42cadf44c18b5565372faad85eb')
        self.k2_duration = None

    def _reset(self, q_cmd, start_stage="CLEAR"):
        self.k2_duration = None
        self.stage = start_stage
        self.stage_t = 0.0
        self.total_t = 0.0
        self.q0 = list(q_cmd)

    @staticmethod
    def _arm_dirty(q_now):
        return (
            q_now[L_SH_P] < -0.75 or q_now[L_SH_P] > 0.90 or abs(q_now[L_SH_Y]) > 0.65 or q_now[L_ELB] < -0.15
            or q_now[R_SH_P] < -0.75 or q_now[R_SH_P] > 0.90 or abs(q_now[R_SH_Y]) > 0.65 or q_now[R_ELB] < -0.15
        )

    def on_handoff(self, active_id, q_cmd, state):
        if active_id in self.IDS:
            if not self.active or active_id != self.active_id:
                self.active = True
                self.active_id = active_id
                self.attempts += 1
                if active_id == "kip_up_pivot":
                    self.dir_misses = 0
                    self._reset(q_cmd, "PIV1")
                else:
                    self._reset(q_cmd, "CLEAR" if self._arm_dirty(state["motors"]["q"]) else "SETTLE")
            else:
                self.stage_t += DT
                self.total_t += DT
        else:
            self.active = False
            self.active_id = None
            self.stage = "CLEAR"
            self.stage_t = 0.0
            self.total_t = 0.0
            self.q0 = None

    def on_result(self, res, q_cmd):
        if res.get("id") in self.IDS:
            if res.get("kept"):
                self.dir_misses = 0
            else:
                if res.get("id") == "kip_up":
                    self.dir_misses += 1
                else:
                    self.dir_misses = 0
                self.active = False
                self.active_id = None
                self._reset(q_cmd)

    def _advance_stage(self, nxt, q_cmd):
        self.stage = nxt
        self.stage_t = 0.0
        self.q0 = list(q_cmd)

    def _eval_active(self, state, q_cmd):
        d = state["derived"]
        q_now = state["motors"]["q"]
        q0 = self.q0 if self.q0 is not None else q_cmd
        kp, kd = self.robot.kp_kf, self.robot.kd_kf

        if self.stage == "PIV1":
            q = smoothstep_q(q0, self.piv_poses[0], self.stage_t, self.piv_durs[0])
            if self.stage_t >= self.piv_durs[0]:
                self._advance_stage("PIV2", q)
        elif self.stage == "PIV2":
            q = smoothstep_q(q0, self.piv_poses[1], self.stage_t, self.piv_durs[1])
            if self.stage_t >= self.piv_durs[1]:
                self._advance_stage("CLEAR" if self._arm_dirty(q_now) else "SETTLE", q)
        elif self.stage == "CLEAR":
            q = smoothstep_q(q0, self.arm_clear, self.stage_t, 0.45)
            if not self._arm_dirty(q_now) or self.stage_t >= 0.70:
                self._advance_stage("SETTLE", q)
        elif self.stage == "SETTLE":
            q = smoothstep_q(q0, self.supine_ready, self.stage_t, 0.65)
            if self.stage_t >= 0.65:
                kp, kd = self.robot.kp_flat, self.robot.kd_flat
            vel = state["body"]["pelvis_vel"]
            still = abs(vel[0]) < 0.06 and abs(vel[1]) < 0.06 and abs(vel[2]) < 0.06
            arms_ok = abs(q_now[L_SH_P] - 0.22) < 0.35 and abs(q_now[R_SH_P] - 0.22) < 0.35
            t_cap = 3.55 if self.active_id == "kip_up_pivot" else 2.60
            if (self.stage_t >= 1.15 and still and arms_ok and d["xfz"] >= 0.75) or self.total_t >= t_cap:
                self._advance_stage("K1", q)
        elif self.stage in ("K1", "K2", "K3", "K4"):
            idx = int(self.stage[1]) - 1
            dur = self.kip_durs[idx]
            if idx == 1:
                if self.k2_duration is None:
                    baseline = self.K2_DITHERS[(self.attempts - 1) % len(self.K2_DITHERS)]
                    self.k2_duration = self.k2.select(state, self.active_id, baseline)
                dur = self.k2_duration
            q = smoothstep_q(q0, self.kip_poses[idx], self.stage_t, dur)
            if self.stage_t >= dur:
                self._advance_stage(f"K{idx + 2}" if idx < 3 else "HOLD", q)
        else:
            q = self.robot.slew(q_cmd, self.kip_poses[3], max_rate=3.5)
            kp, kd = self.robot.kp_bal, self.robot.kd_bal
        return q, kp, kd

    def propose(self, state, q_cmd):
        self.k2.watch(state)
        d = state["derived"]
        if (
            d["squat_ready"]
            or (d.get("min_foot_z", 0.05) < 0.008 and d.get("max_fn", 0.0) > 600.0)
            or d.get("min_hand_z", 0.10) < -0.015
        ):
            return {}
        if not self.active and (d["xfz"] < 0.80 or d["z"] > 0.22 or d["arm_jam"] or d["min_m"] < 0.48 or d["max_foot_y"] > -0.95):
            return {}
        if self.active and self.stage in ("CLEAR", "SETTLE") and self.total_t >= 0.65 and d["xfz"] < 0.35:
            self.active = False
            self.active_id = None
            self._reset(q_cmd)
            return {}

        q_now = state["motors"]["q"]
        if self.active and self.active_id == "kip_up":
            q_dir, kp_dir, kd_dir = self._eval_active(state, q_cmd)
        else:
            tgt = self.arm_clear if self._arm_dirty(q_now) else self.supine_ready
            q_dir = smoothstep_q(q_cmd, tgt, 0.0, 0.45)
            kp_dir, kd_dir = self.robot.kp_kf, self.robot.kd_kf

        if self.active and self.active_id == "kip_up_pivot":
            q_piv, kp_piv, kd_piv = self._eval_active(state, q_cmd)
        else:
            q_piv = smoothstep_q(q_cmd, self.piv_poses[0], 0.0, self.piv_durs[0])
            kp_piv, kd_piv = self.robot.kp_kf, self.robot.kd_kf

        aid = lambda bid: f"{bid}:{self.attempts + (0 if (self.active and self.active_id == bid) else 1)}"
        prefer_piv = self.dir_misses >= 1
        return {
            "kip_up": {
                "act": {"q": q_dir, "kp": kp_dir, "kd": kd_dir},
                "expect": {"derived.squat_ready": True},
                "within": 3400,
                "maintain": False,
                "want": 0.70 if prefer_piv else 0.78,
                "channel": "rung",
                "skill": "kip_up",
                "attempt_id": aid("kip_up"),
            },
            "kip_up_pivot": {
                "act": {"q": q_piv, "kp": kp_piv, "kd": kd_piv},
                "expect": {"derived.squat_ready": True},
                "within": 3900,
                "maintain": False,
                "want": 0.84 if prefer_piv else 0.75,
                "channel": "rung",
                "skill": "kip_up_pivot",
                "attempt_id": aid("kip_up_pivot"),
            },
        }
