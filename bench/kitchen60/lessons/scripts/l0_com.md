# `l0_com.py`

## Role & Problem Solved
Zero-numpy 500 Hz analytic waist+arm forward kinematics and geometric position Jacobian, two whole-body CoM estimators, height-indexed standing leg pose, and 2D convex-hull support margin.

## What Actually Worked (Keep the idea)
- **Exact waist+arm kinematic chains** `(jidx, offset_m, fixed_quat_wxyz, axis)`:
  - Waist: `12` `(0,0,0)` Z; `13` `(-0.0039635,0,0.035)` X; `14` `(0,0,0.019)` Y.
  - L-arm (R-arm mirrors `y` and `qx, qz`): ShP `15` `(0.0039563, ±0.10022/-0.10021, 0.23778)` tilted ~16° (`qw=0.990264, qx=±0.139201`) Y; ShR `16` `(0, ±0.038, -0.013831)` un-tilted (`qw=0.990268, qx=∓0.139172`) X; ShY `17` `(0, ±0.00624, -0.1032)` Z; Elb `18` `(0.015783, 0, -0.080518)` Y; WrR `19` `(0.1, ±0.00188791, -0.01)` X; WrP `20` `(0.038, 0, 0)` Y; WrY `21` `(0.046, 0, 0)` Z.
  - `EEF_OFFSET = (0.05, 0, 0)`, `L/R_TIP_OFFSET = (0.191, ±0.005, 0)`, `FOOT_CENTER_X = 0.035` m ahead of ankle.
- **Two CoM estimators**:
  - `est_com_pelv(q)`: 14-feature sagittal trig fit + 5-term lateral `cy`.
  - `mass_offset(q, body, axes)`: horizontal CoM-minus-pelvis regression (`3.44 mm` p95 on 2,000 poses) combining torso basis, world hands (`0.045235`), world feet (`0.044210`), upper-arm (`0.006275`), and thigh (`0.026813`).
- **`stand_leg_pose(height_m)`**: piecewise-linear over `[0.660, 0.792]` m with knee at `0.752` m: crouch `0.660` → `(-0.68, 0.05, 1.30, -0.63)`; nominal `0.752` → `(-0.32, 0.03, 0.65, -0.36)`; tall `0.792` → `(-0.11, 0.02, 0.24, -0.13)`.
- **`hull_margin(pts, x, y)`**: Andrew's monotone-chain 2D convex hull returning `(inward_signed_dist, outward_nx, outward_ny)`.

## What Was Hacky / Broken (Do NOT repeat)
- Duplicated verbatim in `prim_arm_fk.py` (FK/CoM/stand_leg_pose) and `prim_mass.py` (`mass_offset`).
- Two incompatible CoM models (`est_com_pelv` misses asymmetric reaches; `mass_offset` lacks vertical `cz`).
- `hull_margin` fails on `< 3` points.

## Refactor Target
Fold into `robot_core.py` with one canonical kinematic tree, one accurate 3D CoM estimator, and safe `hull_margin`.
