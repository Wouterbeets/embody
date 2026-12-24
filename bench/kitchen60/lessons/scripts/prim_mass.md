# `prim_mass.py`

## Role & Problem Solved
Standalone 28-line wrapper exposing horizontal whole-body CoM offset (`mass_offset(q, body, axes)`) for `prim_arm_ik.py`.

## What Actually Worked (Keep the idea)
- Fast ~40-flop horizontal CoM-minus-pelvis regression (`3.44 mm` p95 across 2,000 poses) combining pelvis/waist orientation, world hand midpoint (`0.045235`), world foot midpoint (`0.044210`), upper-arm (`0.006275`), and thigh (`0.026813`).

## What Was Hacky / Broken (Do NOT repeat)
- 100% verbatim duplicate of `l0_com.mass_offset()`.
- Raw magic indices (`q[0], q[1], q[6], q[7], q[12:15], q[15], q[16], q[22], q[23]`) instead of named joint constants.
- Horizontal-only `(dx, dy)` — could not replace `est_com_pelv()` where vertical `cz` was needed.

## Refactor Target
Delete as a separate file; keep one named-constant 3D CoM estimator in `robot_core.py`.
