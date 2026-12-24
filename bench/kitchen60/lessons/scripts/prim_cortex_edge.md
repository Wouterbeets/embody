# `prim_cortex_edge.py`

## Role & Problem Solved
Layer 0 500 Hz microsecond-budget (`~3.5 us/tick`) haptic arm-contact and 8-sector spatial-ring discontinuity detector, plus a standalone Sobel retina edge helper (`scan_retina_edges`).

## What Actually Worked (Keep the idea)
- **Sensorless 500 Hz arm-contact trigger (`cortex_edge_l/r`)**: detects physical contact without torque sensors across the 7 arm joints (`15..21` L, `22..28` R) via two rules: sustained stall + arrested hand (`max|q_cmd - q| > 0.16 rad` & `v < 0.10 m/s`) OR moderate stall + sharp deceleration (`stall > 0.10 rad` & `dv < -0.55 m/s` per 2 ms tick). Actively used by `contact_advance`.
- **Zero-allocation scalar execution**: pure scalar loops keep 500 Hz overhead negligible.

## What Was Hacky / Broken (Do NOT repeat)
- Mostly zombie/unused outputs (`cortex_avoid_fwd/lat`, `cortex_edge_jump`, `cortex_dfn`, `cortex_edges.json`, dummy 20 Hz `cortex_edge` monitor proposal) with zero downstream consumers.
- Unfiltered 500 Hz finite differences (`dv` over 2 ms) without low-pass filtering or debounce; `last_pos` dropped the right hand if both arms fired simultaneously.
- **Broken `scan_retina_edges()`**: read `retina.bin` via `Path.read_bytes()` without skipping the 64-byte RETA header (misaligning pixels and RGB channels) and ignored the seqlock.

## Refactor Target
Delete `scan_retina_edges()`, unused avoidance fields, and the dummy monitor proposal. Keep a clean `ArmContactDetector` with low-pass filtered hand velocity/deceleration, joint tracking residual, and per-arm debounce.
