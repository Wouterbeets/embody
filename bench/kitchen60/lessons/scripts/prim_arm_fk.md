# `prim_arm_fk.py`

## Role & Problem Solved
Zero-numpy 500 Hz analytical forward kinematics, 3×7 linear and 3×7 angular geometric Jacobians for both 7-DOF arms (propagated through the 3-DOF waist), exact 3×3 pivoted solver (`solve_3x3`), pelvis-frame CoM regression (`est_com_pelv`), parameterized standing-squat leg pose (`stand_leg_pose`), and counter-clearance arm lift (`lift_wps`).

## What Actually Worked (Keep the idea)
- **Exact 3+7 DOF chain & axes (from pelvis)**:
  - Waist: `12:WAIST_Y (z, [0,0,0])`, `13:WAIST_R (x, [-0.0039635,0,0.035])`, `14:WAIST_P (y, [0,0,0.019])`.
  - Left arm `15..21` (`L_SH_P, L_SH_R, L_SH_Y, L_ELB, L_WR_R, L_WR_P, L_WR_Y`), axis sequence `(y, x, z, y, x, y, z)`, offsets `(0.0039563,+0.10022,0.23778)`, `(0,+0.038,-0.013831)`, `(0,+0.00624,-0.1032)`, `(0.015783,0,-0.080518)`, `(0.1,+0.00188791,-0.01)`, `(0.038,0,0)`, `(0.046,0,0)`.
  - `SH_P` carries a `~+16°` roll base-quat cant (`w=0.990264, x=+0.139201`), cancelled by `SH_R` (`x=-0.139172`).
  - Right arm `22..28` mirrors `y` offsets and `x/z` base-quat signs (URDF asymmetry: `-0.10021` vs `+0.10022`).
- **Hand/tip offsets (wrist-yaw frame)**: `EEF_OFFSET = (0.05, 0, 0)`, `L/R_TIP_FROM_EEF = (0.141, ±0.005, 0)`, total `L/R_TIP_OFFSET = (0.191, ±0.005, 0)`.
- **Analytical geometric Jacobian**: linear col `k = j_ax[k] × (ee - j_org[k])`, angular col `k = j_ax[k]` (world joint axis after base quat, before `q[jidx]`) — exact and runs well under 2 ms at 500 Hz.
- **Squat curve & counter-clear lift**: `stand_leg_pose(h)` interpolates piecewise-linearly over `h ∈ [0.660, 0.792]` m around nominal `0.752` m (`hip_p=-0.32, hip_r=0.03, knee=0.65, ank_p=-0.36`); `lift_wps` retracts elbow behind torso (`sh_p=+0.55, sh_r=s·0.35, sh_y=s·1.45, elb=-0.50`, `s=+1` L / `-1` R) before pitching up to `sh_p=-1.20` so the thumb never hooks under a worktop lip.

## What Was Hacky / Broken (Do NOT repeat)
- Hardcoded URDF link transforms, base quats, and 14-term CoM regression weights (`COM_WX/WZ/WY`, `FOOT_CENTER_X=0.035`).
- `est_com_pelv(q)` averages left/right legs and arms symmetrically — drifts severely in twisted-waist or reach-across poses, forcing extra `mass_offset` and pelvis integral trim patches downstream.
- Waist joints are evaluated in FK but excluded from `J`, preventing coordinated 10-DOF waist+arm IK.
- `lift_wps` is an open-loop blind macro whose end pose traps 6-DOF `blade` IK in an elbow-in local minimum (callers had to insert a separate hand-tuned `READY` waypoint).

## Refactor Target
Build a single fast `Kinematics` engine (loaded/verified from `/live/spec.json` or URDF) exposing arbitrary-frame FK, both 7-DOF arm and 10-DOF waist+arm Jacobians, and exact multi-body CoM + CoM Jacobian. Replace `lift_wps` with a workspace-aware clearance arc that enters IK elbow-out.
