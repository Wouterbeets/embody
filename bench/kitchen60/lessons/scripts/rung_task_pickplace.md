# `rung_task_pickplace.py`

## Role & Problem Solved
Eye-guided L2 rung for `PickPlaceCounterToSink` in arbitrary kitchens: scans for sink + counter object (`beside_sink`), measures counter edge via range ring (`FrontRange.edge`), computes a collision-free stance, and executes a procedural blade-sweep (`sweep_wps`) to drag the object into the sink basin.

## What Actually Worked (Keep the idea)
- **Procedural geometry-adaptive sweep**: adapts arm side, stance clamped to `edge - 0.225 m`, forward torso lean (`extra_y / 0.35`), wrist roll (`0.35` on front rim `y < -0.23` vs `0.20`), and strategy family (`BOARD` if `|x| < 0.24 m`, else `wide`/`quick` strokes for bowls vs small items).
- **Singularity-free IK entry & curled finger cage**: `READY` 7-DOF pre-pose enters blade IK elbow-out; `CURL` forms a 10 cm finger cage; `see_over` enables mid-approach visual re-aiming (`0.02 < dist < 0.12 m`).
- **Object cycling across passes/restarts**: persists `(obj, passes)` in `task_note`; switches to another beside-sink object after `3` passes or `doubt()`.

## What Was Hacky / Broken (Do NOT repeat)
- **Implicit legacy contract (`d["cube"]`)**: injected `d["cube"], d["cube_age"], d["cube_n"]` into `state["derived"]` because `ArmServoPrim` blade mode read `"cube"` directly.
- **Blind full reset on every miss**: any non-kept sweep set `eye_forget=True` and restarted a full multi-pose scan instead of quick local re-verification.
- **Unserializable lambda waypoints & disabled freeze guard**: embedded closures `aim=lambda o: ...` and set `freeze_ok_ticks = 10**6` to silently disable arm-freeze detection.
- **Hardcoded raw motor indices**: `CURL` hardcoded `29, 32..35` / `36, 39..42`, magic `READY` angles, `EDGE=-0.345`.

## Refactor Target
Pass target point explicitly to the arm servo (kill `d["cube"]`), replace lambda `aim` callbacks with declarative `target_offset` + `track: True`, use named hand primitives instead of raw finger indices, and try a quick local look before full `eye_forget`.
