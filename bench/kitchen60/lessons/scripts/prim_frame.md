# `prim_frame.py`

## Role & Problem Solved
SE(2)+Z fixture coordinate frame (`Frame`) letting manipulation servos and waypoints execute identically at any fixture location/orientation, plus symmetry adapters (`mirror_strategy`, `shifted`).

## What Actually Worked (Keep the idea)
- **Fixture frame convention**: origin at anchor `(x, y, z)`, `+y` points **into** the fixture (against outward normal), `+x` runs **right** along the front when facing it, `+z` up; `Frame.facing(x, y, z, fx, fy)` sets `yaw = atan2(fy, fx) - π/2`.
- **Clean 2D rigid transforms**: `into`/`out`/`turn_in`, stance-to-world `pose_out(stance)` → `(wx, wy, wrap(yaw + π/2 + stance_yaw))`, and metric `gap(o) = max(hypot(dx, dy), |dz|, 0.3*|Δyaw|)`.
- **State localization (`Frame.local`)**: transforms pelvis/hands/feet (shifting Z by `-self.z`), `pelvis_vel`, `pelvis_quat` (`R_z(-yaw)`), and `axes` so manipulation targets stay frame-invariant.
- **Arm/hand reflection**: `_ARM_SIGN = (1, -1, -1, 1, -1, 1, -1)` and hand-index swap `29..35 ↔ 36..42` (`±7`).

## What Was Hacky / Broken (Do NOT repeat)
- **Half-transformed `derived` dict in `Frame.local(state)`**: shifted `pelvis_pos.z` and `l/r_hand`/`l/r_foot` Z by `-self.z`, but left `derived["z"]`, `min_foot_z`, `l_hand_z`, `r_hand_z` in world Z — silent bug trap!
- Leaked kitchen-specific waypoint keys (`adapt_door_cx`, `adapt_faucet_cx`, `wr_r_pref`) into L0 `mirror_strategy()`.
- `shifted()` hardcoded `"_1"` ID suffix (collides on double shift) and missed translating `adapt_*_cx`.

## Refactor Target
Keep `Frame` in `robot_core.py`, ensuring `local()` transforms EVERY Z field consistently (or constructs a minimal typed `LocalFrameState`), and move strategy mirroring up to the manipulation layer.
