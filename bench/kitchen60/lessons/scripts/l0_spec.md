# `l0_spec.py`

## Role & Problem Solved
Canonical 500 Hz (`DT = 0.002` s) hardware contract: loads `/run/robot/spec.json` (fallback `/live/spec.json`), defines the 43-DOF joint map, PD gain presets, torque-speed motor limiter, quaternion/tilt math, mirroring, slewing, and `bet()` proposal wrapper.

## What Actually Worked (Keep the idea)
- **43-DOF layout**: Left leg `0..5` (Hip P/R/Y, Knee, Ank P/R); Right leg `6..11` (same); Waist `12..14` (Y, R, P); Left arm `15..21` (Sh P/R/Y, Elb, Wr R/P/Y); Right arm `22..28` (same); Hands `29..42` (L `29..35`, R `36..42`).
- **Mirror sign flips**: Swap L↔R legs negating offsets `(1, 2, 5)` (hip R/Y, ank R); negate waist `(12, 13)` (Y, R); swap L↔R arms negating offsets `(1, 2, 4, 6)` (sh R/Y, wr R/Y).
- **Motor speed limits (`RATED`, rad/s)**: hip_pitch/hip_yaw/waist_yaw `32.0`, hip_roll/knee `20.0`, ankle/waist `30.0`, shoulder/elbow/wrist_roll `37.0`, wrist P/Y `22.0`.
- **Torque-speed curve (`motor_curve`)**: For `r = |dq| / v_rated > 0.83`, linearly fades allowed driving torque to `0` at `r = 0.94` and caps past `0.94` at `-0.05 * tau_max` (light braking), projecting `q_tgt` back via `q + (cap*sign(dq) + kd*dq) / kp`.
- **5 PD gain presets** (multipliers on `spec.json` defaults; hands fixed at `kp=1.5, kd=0.15`): `flat` `(0.8/1.4; leg 1.0, ank 1.2, waist 1.2, arm 1.5)`, `kf` `(1.5/1.25; leg 1.9, ank 2.6, waist 2.5, arm 4.0)`, `bal` `(1.6/1.5; leg 2.0, ank 3.4, waist 2.5, arm 2.2)`, `roll` `(1.44/1.0; leg 1.76, ank 1.60, waist 2.24, arm 4.0)`, `damp` `(0.3/1.5)`.
- **Orientation conventions**: Quaternion `(w, x, y, z)` → `(x_fwd, y_left, z_up)` columns; `pitch = -asin(x_fwd.z)` (>0 leans forward), `roll = asin(y_left.z)` (>0 lifts left side); horizontal heading from `(x_fwd.x, x_fwd.y)` with `1e-4` norm guard.

## What Was Hacky / Broken (Do NOT repeat)
- Duplicated side-by-side with `prim_spec.py` and `prim_damp.py`.
- Conflicting joint-limit margins: `safe_q()` pads `±0.03` rad, `servo_limits()` pads `±0.025` rad, `slew()` does not clamp limits at all.
- Fragile substring-order matching for `v_rated`; `motor_curve()` divides by `kp[i]` with no zero guard.
- Mixed runtime bus `bet()` helper into hardware kinematics.

## Refactor Target
Unify `l0_spec.py`, `prim_spec.py`, `prim_damp.py`, and mirror tables into one `robot_core.py` with a single limit-padding policy, safe `motor_curve`, and gain presets; keep `bet()` in the loop/bus layer.
