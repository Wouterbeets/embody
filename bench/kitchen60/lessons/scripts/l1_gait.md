# `l1_gait.py`

## Role & Problem Solved
Analytical 500 Hz zero-numpy stepping primitives (`Gait` base, `WalkPrim` 3D-IK LIPM forward walker, and `TurnPrim` 2D-IK in-place turner) providing closed-form leg IK, capture-point foot placement, and PD gain tables.

## What Actually Worked (Keep the idea)
- **Closed-form 2D/3D flat-foot leg IK:** exact law-of-cosines IK for `L1 = 0.3366 m, L2 = 0.3000 m`, reach clamped to `[0.16, 0.6326] m`, `hr = atan2(fy, max(0.15, -fz))`, planar `(hp, kn, ap = -(hp+kn))`, ankle roll `-hr` keeping soles parallel to pelvis.
- **Smoothstep capture-point swing (`WalkPrim`):** parameterized step period `T`, smoothstep `3u² - 2u³`, `sin²(πu)` lift, early touchdown (`t >= T*td` and `swing_fn > 25 N`), feedforward + LIPM capture feedback (`(v_est - v)/ω`, `ω = 3.797`) + tilt lead + inter-foot clearance guard.
- **World-level swing sole:** cancelling pelvis tilt on swing ankle (`ap_sw - pitch, ar_sw - roll`) + counter-phase arm swing.

## What Was Hacky / Broken (Do NOT repeat)
- **Dead duplicate gait (`TurnPrim`):** ~100 lines completely unused after `OmniGait` replaced walk-then-turn.
- **Copy-paste fork:** `OmniGait` subclassed `WalkPrim` only to copy-paste and fork `step()`, causing silent drift across walk/catch/omni gaits.
- **Fixed-clock kinematics vs contact reality:** pure position-PD ankle tracking fights uneven ground or furniture contact with no force distribution.

## Refactor Target
Retire analytical LIPM gaits as the primary locomotion stack in favor of a GPU-trained omnidirectional velocity-tracking policy (`dojo_run`). Keep `leg_ik_2d`/`leg_ik_3d` (reading `L1, L2` from `robot_core.py`) only as a small geometric helper if needed.
