# `rung_task_fixture.py`

## Role & Problem Solved
Single L2 rung handling 7 RoboCasa fixture tasks (`OpenDrawer`, `CloseDrawer`, `TurnOnSinkFaucet`, `StartCoffeeMachine`, `OpenMicrowave`, `TurnOnMicrowave`, `OpenCabinet`) in arbitrary kitchens using fixture-relative strategies and visual detections. Solves head-camera pitch occlusion on overhead handles (`z > 1.25 m`) via waist-leaned `gaze_wps`, two-view triangulation (`SIDES`), and post-pass `JUDGE` views, plus multi-leaf door tracking (`shut_leaves`).

## What Actually Worked (Keep the idea)
- **Single-leaf synthesis from `door_pair`**: derives `door_right` by shifting `needs=={"r"}` strategies by `-0.045 m` and `door_left` by mirroring, eliminating duplicate cabinet definitions.
- **Adaptive multi-view triangulation & verification**: triggers `SIDES` (`x=±0.30, y=-0.98, yaw=±0.29`, `wp=-0.45`) for `z > 1.25 m` or uncertain depth (`depth_sigma > 0.045 m`); uses `JUDGE` (`y=-1.04`) + ray-plane `shut_leaves()` to classify which leaves remain closed (falling back to `_leaf_depth` when half-open).
- **Tactile depth correction**: if `servo.feel > 0.01`, shifts `self.frame` forward by `servo.feel` so subsequent passes compensate for visual depth error by touch.
- **Unreachable view barring**: bars a side/judge view after 2 blocked walks or 1 fall and proceeds with remaining views.

## What Was Hacky / Broken (Do NOT repeat)
- **Silently bypassed `embody.Loop` trust**: `_pick_strategy` overrode base ranking whenever any strategy had `"needs"` (`OpenMicrowave`, `OpenCabinet`), completely ignoring `loop.trust()`.
- **15-flag implicit state machine**: 15 interacting booleans/counters across 6 methods had subtle ordering bugs (e.g. `on_result` scheduling `JUDGE` right before `_afresh()` wiped `judge`/`views`).
- **In-place mutation of `strategies_by_task`**: overwrote the strategy list to switch between `LOOKS`, `SIDES`, `JUDGE`, and manipulation skills.
- **Hardcoded task exceptions**: `RELOOK = {"OpenMicrowave": 8, "OpenCabinet": 40}` (default 3), `MOVES = ("drawer", "drawer_open", "mw_handle")`, hardcoded head geometry offsets.

## Refactor Target
Replace the 15 boolean flags with an explicit finite-state perception/verification machine (`SEARCH -> TRIANGULATE -> ACT -> JUDGE -> HALF_OPEN_RELOCK`), keep strategy pools immutable, restore `loop.trust()` for `needs`-gated tasks, and move per-task policies into the skill manifest.
