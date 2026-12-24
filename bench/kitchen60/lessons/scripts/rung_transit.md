# `rung_transit.py`

## Role & Problem Solved
Layer 1 obstacle-aware route planner (`plan_route`) and unified transit/alignment state machine (`idle | fold | go | hold | stop`) managing `nav_walk`, `nav_run`, and `step_stop`.

## What Actually Worked (Keep the idea)
- **Clearance-aware back-out routing (`plan_route`):** when lateral stance offset `|side| > 0.28 m`, backs out to a free lane (`[-0.45, -0.12] m`, clipped by rear clearance minus `0.42 m`) before traversing parallel and entering straight — avoiding side-scraping counters — then wraps segments with `snags.way()`.
- **Low-obstacle snag discovery:** detects `5.0 s` stalls without `0.02 m` headway; if waist ring sees clear floor (`> 0.65 m`), logs a low ankle-height snag.
- **Progress vs arrival dual bets + pre-transit arm fold:** bets `nav_gain delta_ge 0.10 m` far out and `step_aligned = True` close in, with `fail: {walk_blocked: True}`; folds extended arms for `0.70 s` before walking; widens tight tolerances up to `2.0×` when counters block exact stance.

## What Was Hacky / Broken (Do NOT repeat)
- **Yaw vs planar-distance handoff deadlock (K2-turn failure!):**
  1. Reset `self.landed = 0` ONLY on planar move `hypot(dx, dy) > 0.10 m` — pure-yaw look turns retained stale widened tolerances.
  2. Changing `bus["goal"]` while `active in GO` never restarted the leg, leaving route and walker integrators aimed at the old heading!
  3. Clearing `bus["goal_key"] = None` without clearing `bus["goal"]` left `TransitRung` chasing stale goals.
  4. Double aim-offset (`aim=0.018` + `omni.of=-0.04374` = `-6.17 cm`) forced in-place turns to step 6.2 cm backward outside `pos_tol=1.8 cm`, while `plant_y=0.079 rad > yaw_tol=0.045 rad` caused endless `go -> hold -> go` thrashing.
  5. Waypoint advancement checked planar distance `< 0.16 m` only, ignoring heading.
- **Frankenstein gait merge:** merged `{**cfg["walk"], **l1_catch.GAIT, **cfg["omni"]}` — leaking emergency catch gains into everyday walking!

## Refactor Target
Key every transit leg on an **immutable `(goal_id, x, y, yaw, pos_tol, yaw_tol, mode)` goal revision** (including pure-yaw changes!): any revision resets `landed`, replans route, and flushes integrators. Unify `nav_walk`/`nav_run`/`step_stop` onto ONE learned velocity-tracking gait with zero aim-offset stacking and caller-inherited plant tolerances.
