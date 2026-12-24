# `prim_bodyview.py`

## Role & Problem Solved
Layer 0 proprioceptive self-vision model projecting the robot's own arms, palms, and fingers into head-camera pixel coordinates and reconciling those predictions against visual palm detections and the cortex own-body cover mask.

## What Actually Worked (Keep the idea)
- **Torso-invariant pinhole projection**: head camera is rigidly mounted to torso (`CAM_POS=(0.0576235, 0.01753, 0.42987)`, `CAM_QUAT=(0.65925249, 0.25570717, -0.25570717, -0.65925249)`, `CX=160, CY=120`, vFOV `89.2411275°` -> `FOCAL≈121.60 px`), so arm/hand projection depends ONLY on arm+finger joints (zero pelvis/waist FK error).
- **Analytic 2D tapered-capsule flesh model**: 4 arm capsules (`r=2.8..4.0 cm`) + 9 hand/finger capsules (`r=1.1..2.9 cm`, y-mirrored for right) project into pixel-space capsules (`r_px = FOCAL * rad / depth`) with fast exact signed-distance queries.
- **Dual-cue self/world separation**: `mine(u, v, seen_own)` prevents hands from spawning object tracks; `hides(u, v)` (`inside > -4 px`) keeps occluded world tracks alive during reaches.
- **Steady-bias calibration & hand-state FSM**: classifies each hand as `"seen"`, `"hidden"` (`cover < 0.35`), `"off"` (`gap > 24 px, score > 0.5`), or `"out"` (driving `body.hand_off` events).

## What Was Hacky / Broken (Do NOT repeat)
- All-or-nothing near-plane culling dropped an entire capsule if either endpoint had depth `<= 0.05 m`, leaving blind holes near the lens.
- Sparse 3-point centerline sampling in `_covered()` ignored capsule thickness and partial visibility.
- Coupled cross-hand `steady`/`shift` let one bumped/miscalibrated arm shift every world landmark.
- Hardcoded duplicated finger chains (`29/36`) and capsule geometry.

## Refactor Target
Derive camera extrinsics and arm/finger capsules from `robot_core.py`, clip segments to the near plane before projection, sample capsule area, and decouple per-arm kinematic bias from global camera shift (update global shift only when both hands or static landmarks agree).
