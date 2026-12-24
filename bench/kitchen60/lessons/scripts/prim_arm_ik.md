# `prim_arm_ik.py`

## Role & Problem Solved
500 Hz whole-body standing manipulation servo (`ArmServoPrim`) combining 3-DOF DLS position IK, 6-DOF `blade`/`reach` orientation IK, joint-space interpolation, CoM-regulated ankle/hip/waist balance, tactile depth probing (`feel`), slip/recoil guards, and post-success hold freezing.

## What Actually Worked (Keep the idea)
- **3-DOF DLS + integral servo**: 3 iters/tick on `ik_q` (measured waist), `(J Jᵀ + 0.0016 I) y = dx`, `|dq| ≤ 0.25 rad`, early exit at `||e|| < 3 mm`; outer Cartesian integral `err_int ∈ [-0.09, 0.09]` m (`ki=1.85`) cancels steady-state droop; `unwind` zeroes integral on error sign-flip to prevent friction-breakthrough overshoot; `carry` preserves `err_int`/`ref` across waypoints to avoid ~10 cm transition sag.
- **Singularity & torso-collision guardrails (`reach` mode)**: `±0.025 rad` margin inside `q_min/q_max`, `STRAIGHT = 1.28 rad` elbow cap (short of `1.4` hyperextension/branch flip), and `BESIDE = 0.33 rad` shoulder-roll cap (`L_SH_R ≥ +0.33`, `R_SH_R ≤ -0.33`) so upper arm never plans through torso.
- **6-DOF joint integral**: tracks smoothstep (`3s²-2s³` over `0.85·dur`) via `blade_ik_step(step=0.012)` plus per-joint integral `j_int ∈ [-0.22, 0.22]` rad (`ki=5.0·DT`).
- **Tactile depth probing (`feel`)**: starts short of visual fixture front (`from < 0`), creeps `+y` at `0.06 m/s` past `dur` until `target_y - ee_y ≥ lag` (`0.030 m` default, `0.010 m` drawers), calibrating vision depth error and carrying the offset to subsequent waypoints.
- **Whole-body balance & clean hold**: standing PD multipliers (`legs 2.05×/1.40×`, `ankles 2.85×/1.75×`, `waist 2.60×/1.45×`, `arms 4.20×/1.65×`, `hands 2.5/0.25`), slew limits (`5.5` arm / `4.2 rad/s` body). On task success, `HOLD_BACK = -0.03 m` shifts weight back (so belly sway doesn't shut an open drawer) and `freeze_relax` locks measured `q_now` instead of `q_cmd` to stop a limit-jammed hand from shoving the body sideways.

## What Was Hacky / Broken (Do NOT repeat)
- Monolithic 355-line `step()` overloaded with ~25 brittle waypoint flags (`adapt_*`, `fwd_hold`, `hold_px/py`, `lat_wr`, `com_model="mass"` fade patch, `contact_advance`, `fwd_abort`, `tap_y_thresh`, `recoil_to_last`, `retract_on_ok`, `drop`, `idle_arm_back`).
- Hardcoded world `+y` fixture convention baked into `feel`, `hold_py`, `hold_px`, `tap_y_thresh`, and `blade_axes(HALF_PI + yaw, ...)`.
- Unprojected wrist bias (`0.14*(wr_pref - q)`) added directly to `dq` in 3-DOF IK introduces steady-state tip error; `feel` logic is duplicated with divergent math between `_blade` and 3-DOF branches.
- Coarse failure recovery jumps waypoint indices instead of re-engaging; `type="joint"` without `interp=True` relies only on raw slew rate, risking violent swings/snags.

## Refactor Target
Decouple into: (1) a fixture-frame SE(3) Task Trajectory & Contact-Event sequencer (explicit probe/press/pull/hold primitives with force/position termination rules), (2) a unified weighted 10-DOF (waist+arm) QP/DLS whole-body IK with gravity feedforward and exact nullspace projection, and (3) an independent Balance + Safety supervisor driven by exact multi-body CoM.
