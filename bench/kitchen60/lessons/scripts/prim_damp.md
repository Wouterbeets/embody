# `prim_damp.py`

## Role & Problem Solved
Two 1-line constructors (`safe_damp_act`, `soft_hold_act`) returning low-stiffness damping (`kp_damp/kd_damp` at `q_now`) and gentle flat-floor posture hold (`kp_flat/kd_flat` at `q_cmd`) for `rung_safe.py`.

## What Actually Worked (Keep the idea)
- Clean separation between energy-dissipating compliant damping (`0.3×kp`, `1.5×kd` tracking measured `q_now`) and soft static hold (`kp_flat`, `kd_flat` tracking `q_cmd`).

## What Was Hacky / Broken (Do NOT repeat)
- 100% verbatim duplicate of `RobotModel.damp_act()` and `RobotModel.hold_act()` in `l0_spec.py`; existed only because `prim_spec.RobotModel` drifted behind `l0_spec.RobotModel`.

## Refactor Target
Delete as a separate file; expose `damp_act` and `hold_act` directly on the single `RobotModel` in `robot_core.py`.
