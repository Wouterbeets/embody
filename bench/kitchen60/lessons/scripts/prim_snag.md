# `prim_snag.py`

## Role & Problem Solved
Layer 0 persistent floor-obstacle memory (`Snags`) for low ankle-height hazards (open oven doors, low drawers) invisible to the torso-height range ring; infers axis-aligned obstacle boxes from foot-snag failures, carves away proven-free floor from footsteps, and plans 1- or 2-corner detours.

## What Actually Worked (Keep the idea)
- **Deferred snag-to-box inference (`caught` -> `keep`)**: projects a `0.50 m` deep × `0.90 m` wide box starting `0.18 m` ahead of the leading foot along the approach axis, staged in `hint` and committed only on fatal walk loss (avoiding false obstacles from recovered stumbles).
- **Retroactive + live footstep carving (`treads` + `_cut`)**: buffers up to 120 verified planted footsteps (`foot_z < 0.045 m`, `load > 150 N`, `upright > 0.97`, ankle within `0.16 m` of pelvis). Every new box is carved by recent footsteps, and every new footstep carves stored boxes with `0.06 m` clearance.
- **Escape-safe collision check (`_cross`) & corner routing (`way`)**: forbids only outside->inside transitions (allowing backing out of a box), generates 4 corners (`0.26 m` margin), and picks the shortest 1- or 2-corner detour.

## What Was Hacky / Broken (Do NOT repeat)
- **Lossy single-rectangle carving**: `_cut()` kept only the single largest of 4 sub-rectangles, discarding the opposite half whenever a footstep split a box and erasing real obstacle mass.
- Rigid axis-aligned boxes, fixed `0.50×0.90 m` size, no merging, no time decay, hard `KEPT=8` FIFO cap.
- Fragile snag-axis estimation (different callers passed torso `z_up` vs walk direction) and `way()` validated `open_to` only on the first leg of 2-corner detours.

## Refactor Target
Replace carved rectangles with a lightweight 2D local occupancy grid (e.g. 5 cm cells: low ankle layer + torso range-ring layer) where planted footsteps stamp free space, fatal snags stamp obstacle probability along foot-arrest vectors, and fast grid A* routes around obstacles while allowing escape from inside inflated cells.
