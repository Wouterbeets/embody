# `skills.json`

## Role & Problem Solved
100 KB declarative fixture-relative skill library (7 tasks, 34 strategies, 357 waypoints) so manipulation trajectories live outside Python code and transfer across kitchens once anchored to a perceived fixture frame.
- Breakdown: `OpenDrawer` (3), `CloseDrawer` (3), `TurnOnSinkFaucet` (7), `StartCoffeeMachine` (7), `OpenMicrowave` (7), `TurnOnMicrowave` (1), `OpenCabinet` (6, +6 synthesized single-leaf).
- Waypoint types: default 3-DOF IK (253), `joint` (66), 6-DOF `reach` (38).

## What Actually Worked (Keep the idea)
- Fixture-relative `(x, y, z)` coordinates + `reach: [arm_len, dz]` + `turn` angle + `needs: {l/r: shut/open}` cleanly cover diverse fixture heights, corner obstructions, and 2-step doors without per-kitchen hardcoding.
- `feel` waypoints (tactile depth probing) and `abort_to` retract targets enable contact-adaptive manipulation and safe early abort on jam/failure.

## What Was Hacky / Broken (Do NOT repeat)
- **45 unvalidated waypoint keys with leaky task-specific hacks**: e.g. `TurnOnSinkFaucet` used `adapt_door*` on 6 strategies and `adapt_faucet*` on 1; scattered low-level controller knobs (`freeze_ok_ticks`, `freeze_relax`, `early_advance`, `unwind`, `retract_on_ok`, `recoil_to_last`, `ki_y`, `wr_r_pref`).
- **Heavy duplication & bloat**: 7 near-clone 15-waypoint faucet trajectories and repeated default fields inflated the file to 100 KB.
- **No fallback on `TurnOnMicrowave`**: only 1 strategy (`mw_press`), leaving zero alternate stance/approach if snagged or depth-miscalibrated.
- **Fragile priority micro-tuning**: `want` values (`0.999`, `0.998`, `0.9965`) acted as brittle implicit tie-breakers.

## Refactor Target
Use a compact, schema-validated skill format with strategy-level defaults and parameterized motion generators (e.g. sweep/press/hook/pull templates parameterized by fixture geometry instead of 7 copied 15-wp arrays), unified geometric adaptation (`arc_center`, `yaw_track`), and >=2 distinct approach strategies for every task including `TurnOnMicrowave`.
