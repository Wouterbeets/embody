# `prim_eye.py`

## Role & Problem Solved
Layer 0 visual frontend lifting 10 Hz 2D camera keypoints from `libcortex_eye.so` into persistent 3D world-frame tracks (`derived.tracks`) via pose-history lookup, anisotropic 3D triangulation, clock/latency calibration, self-occlusion filtering, and visibility-based pruning.

## What Actually Worked (Keep the idea)
- **250 Hz pose ring buffer**: records `(t, q, pelvis_pos, pelvis_quat, upright_ok)` every 2nd tick (`maxlen=160` = 640 ms) so delayed frames align with capture-time torso FK while walking.
- **Anisotropic 3D information filter (`Track`)**: 3x3 symmetric information matrix (`info`) + vector (`eta`) solved in closed form. Noise is tight across the ray (`SL = 0.004 + 0.006*d` m) and loose along it (`SD = 0.30 + 0.30*d` m), defeating systematic monocular depth bias (~-14 cm) while letting parallax triangulate accurately.
- **Parallax-gated weighting & uncertainty (`doubt`)**: views within `0.04 m` of prior camera pose get `0.04` weight (avoiding correlated overconfidence); moving >4 cm gets weight `1.0` with `FADE=0.996`. `doubt() = sqrt(n^T I^{-1} n)` along the horizontal front normal quantifies 1-sigma depth uncertainty.
- **Two-stage clock alignment**: 61-sample median of `cortex_peek` diffs cancels coarse clock offset; motion-Jacobian regression (`±0.15 s`) on moving palms and mature tracks (`votes > 4`) cancels pipeline latency.
- **Self-occlusion-aware deletion**: tracks increment `gone` (pruned at 40 frames = 4 s) only when projected inside a 20 px rim at `0.25 < d < 1.3 m` and NOT covered by `body.hides(u, v)`.

## What Was Hacky / Broken (Do NOT repeat)
- Nearest-neighbor pose lookup without interpolation or staleness rejection (silently paired stale frames with oldest pose in ring).
- Destructive map wipe (`self.forget()`) whenever `|late - drawn| > 0.015`, wiping all tracks mid-task.
- Greedy score-ordered association with fixed gates (`0.05` across / `0.35` along) instead of Mahalanobis distance.
- `FADE=0.996` locked onto static world assumptions (couldn't follow moving doors/objects without external `eye_forget`); unnormalized linear EMA of `(nx, ny)`.

## Refactor Target
Interpolate poses (linear/SLERP) from the timestamped ring and reject out-of-window frames; lock latency once converged instead of wiping the map; use Mahalanobis gating + Hungarian assignment; separate static fixture tracks from dynamic handle/object tracks.
