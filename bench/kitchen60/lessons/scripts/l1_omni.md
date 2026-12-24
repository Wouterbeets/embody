# `l1_omni.py`

## Role & Problem Solved
Continuous 500 Hz omnidirectional capture-point walker (`OmniGait`: tracking `(v_fwd, v_lat, yaw_rate)`) wrapped by `PoseWalker` to steer the pelvis to an arbitrary `(x, y, yaw)` stance, plant on a step boundary, and settle onto two feet.

## What Actually Worked (Keep the idea)
- **Exact 1-cycle moving average (`_cycle_mean`) with half-cycle lead:** averages `(x, y, unwrapped_yaw, vx, vy, wz)` over `2T / DT` ticks and extrapolates forward by `T` (`m + T * v_m`), cancelling gait sway and yaw ripple for position control while keeping instantaneous yaw error for the fast inner yaw loop.
- **Direction-preserving asymmetric velocity saturation & slew limits:** scales `(vf, vl)` uniformly against `(vf_max, vb_max, vl_max)` with near-target integral trim (`dist < 0.15 m`, `±0.12 m/s`).
- **Immediate loaded-hip yaw damping:** `q[stance_hip_yaw] -= clamp(ky_st*(yaw_rate - wz), ±0.30)` kills yaw overshoot during fast turns.

## What Was Hacky / Broken (Do NOT repeat)
- Copy-pasted `WalkPrim.step()` (~65 duplicated lines).
- **Turn-to-face silently disabled (`face = 99`):** forced slow crab-walking/back-pedaling across rooms.
- **Double aim-offset fighting `pos_tol`:** `PoseWalker` shifted goal by `of = -0.04374 m, ol = +0.00582 m` while `TransitRung` ALSO subtracted `aim = 0.018 m` — planting ~6.2 cm off goal against a 1.8 cm kitchen tolerance!
- **Stale integrators & yaw/tol mismatch:** updating `goal` without `reset()` kept stale `ix, iy` windup; `plant_y = 0.079 rad` exceeded kitchen `yaw_tol = 0.045 rad`, causing premature plants outside tolerance.

## Refactor Target
Keep the **1-cycle moving-average + half-cycle lead estimator** and **direction-preserving velocity/accel limiter** as the clean L1 pose-to-velocity outer controller driving a unified GPU-trained velocity policy. Eliminate duplicate aim offsets, inherit `plant_p`/`plant_y` directly from the goal's tolerances, and reset integrators automatically on any goal revision.
