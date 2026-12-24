# `prim_spec.py`

## Role & Problem Solved
The `prim_*`/`rung_*` copy of L0 robot spec (`RobotModel`, 43-DOF indices, `quat_to_axes`, `pelvis_rel_feet_and_vel`) plus the 500 Hz `compute_derived(state)` feature extractor and 8-ray spatial clearance geometry (`ring_clear`, `ring_reach`).

## What Actually Worked (Keep the idea)
- **Single-pass `compute_derived(state)`**: computes pelvis height/XY/tilt (`z, px, py, upright=z_up.z`), foot contact forces (`min_fn, max_fn, sum_fn`), foot/hand Z bounds, heading-frame pelvis offset & velocity (`rel_fwd, rel_left, v_fwd, v_left`), and world axes once per 500 Hz tick.
- **8-ray clearance ring** (`45°` increments): `ring_clear(ring, ux, uy)` projects rays within `dot > 0.70` (~±45.6° cone) as facing walls (`min(r / dot)`, capped at `3.0` m); `ring_reach(ring, p, q)` measures signed penetration past that wall to yield `foot_clear` and `hand_in`.
- **Open-floor projections**: `open_head = open_dir · z_up_xy` and `open_left = open_dir · y_left_xy` orient fallen-body recovery toward clear space.

## What Was Hacky / Broken (Do NOT repeat)
- **Stale fork of `l0_spec.py`**: duplicated `RobotModel` while omitting `motor_curve()`, `v_rated`/`tau_max`, `damp_act()`, `hold_act()`, `heading()`, and `tilt()`, forcing dual instantiation across the codebase.
- Embedded a live lambda closure (`"clear": lambda ...`) inside `state["derived"]` (breaking JSON serialization).
- Missing spatial data silently defaulted to `[1.5]*8` (falsely reporting 1.5 m clearance); `hand_in` hardcoded countertop height `z > 0.78` m.

## Refactor Target
Delete `prim_spec.py`; merge `compute_derived` and 8-ray clearance into `robot_core.py` as a clean, serializable `DerivedState` (no lambdas, explicit `spatial_valid` flag).
