# `prim_target.py`

## Role & Problem Solved
Layer 1 target grounding module (`choose`, `FrontRange`, `beside_sink`) converting raw visual tracks, spawn pose, and task/instruction strings into a canonical fixture `Frame`, skill kind, countertop-refined depth, or counter-to-sink object target without touching simulator ground truth.

## What Actually Worked (Keep the idea)
- **Spawn-centered 4-heading search (`choose`)**: models the benchmark pattern that the robot spawns facing its fixture or rotated by `k*90°` about standing feet (`0.45 m` ahead of lying pelvis), scoring all 4 cardinal rotations against expected distances (`0.97–1.50 m`) with a `0.10 m` turned penalty.
- **Manhattan normal snapping**: snaps noisy visual front normals (12–25° error) to the nearest 90° room axis to stabilize manipulation frames.
- **Multi-part mate validation (`MATES`)**: eliminates false positives (e.g. oven buttons under microwave) by requiring nearby companion tracks (`mw_start` within `0.27 m` of `mw_handle`; `mw_handle` within `0.55 m` of `mw_start/mw_stop`; `faucet` within `0.55 m` of `spout/sink`).
- **Deterministic retry cycling & sink-relative object tracking (`beside_sink`)**: cycles through identical button rows via `passes % len(L)`; filters counter items in sink frame (`|x|<1.0, |y|<0.42, dz ∈ (-0.10, 0.12)`), excluding items already inside basin (`|x|<=0.24, dz<=-0.08`).
- **Range-ring worktop depth refinement (`FrontRange`)**: fuses forward-aligned 10 Hz range rays (`dot > 0.98`, upright `> 0.9`, `z > 0.6`) to locate the countertop edge and place closed drawer handles `0.030 m` behind it (clamped `±0.07 m`).

## What Was Hacky / Broken (Do NOT repeat)
- Heavy benchmark overfitting: hardcoded 6 task names, substring checks (`"Drawer"`, `"doors"`), magic z-bands, and strict 90° axes.
- **Outlier-fragile `FrontRange`**: used mean within `min(v) + 0.012 m` over 40 hits — a single spurious close ray permanently biased the worktop plane forward until evicted.
- **Ignored `track.doubt()`**: gated solely on `votes >= 3.0`, treating poorly triangulated straight-on tracks identically to parallax-triangulated ones.

## Refactor Target
Separate generic relational scene grounding (class + mate constraints + `track.doubt()` uncertainty gating) from soft spawn priors, and replace `FrontRange`'s `min(v)` cluster with a robust percentile/RANSAC 1D plane estimator.
