# `loco_params.json`

## Role & Problem Solved
Parameter store holding CMA-ES / black-box optimized gains, timings, and tolerances for analytical walking, turning, navigation, and omnidirectional stepping (`omni`: `T=0.11 s`, `h_walk=0.61 m`, `z_lift=0.126 m`, `vf/vb/vl = 0.557/0.427/0.272 m/s`, `yr=0.519 rad/s`).

## What Actually Worked (Keep the idea)
- Decoupling tuned physics/nav constants from control logic with explicit provenance tags.

## What Was Hacky / Broken (Do NOT repeat)
- **>40% dead configuration:** entire `turn` (46 params) and `nav` (19 params) blocks were never read anywhere.
- **Accidental 3-way parameter contamination (`{**cfg["walk"], **GAIT, **cfg["omni"]}`):** silently leaked emergency fall-catching gains (`slew=17.18, kp_ank=6.79, td=0.669`) into everyday kitchen walking!
- **Contradictory overfit hacks:** `"face": 99` disabled turning toward distant goals; `"of": -0.04374` stacked onto `"aim": 0.018` creating `-6.2 cm` aim bias; `"half_w": -0.00568` was negative; `"plant_y": 0.07855 rad` violated kitchen `yaw_tol = 0.045 rad`.

## Refactor Target
Retire analytical gait parameter soup once replaced by a unified learned velocity policy whose config lives in one self-describing `<policy>_policy.json` + one strict schema-validated `nav_config.json`. Never merge dicts across skills.
