# `motor.py`

## Role & Problem Solved
Top-level 500 Hz `Body` dispatcher bridging `embody.Loop` with all observers (`EyePrim`, `JepaObserver`, `CortexEdgePrim`, `WakePrim`) and competing L0/L1/L2 rungs (`CatchReflex`, `SafeRung`, `GetUpRung`, `BalanceRung`, `TransitRung`, `FixtureTaskRung`, `PickPlaceTaskRung`, `SprintRung`). Replaces monolithic state-machine glue with `observe(state, mem)` -> `propose(state)` -> `after_step(step, mem)` so `embody.Loop` arbitrates by `want * trust`.

## What Actually Worked (Keep the idea)
- **L0 bottom-up preemption**: `CatchReflex.propose()` overrides all other rungs when valid physics triggers a capture-point fall reflex; on catch entry, resets transit and records obstacle snags if walking.
- **Non-competing async monitor slots**: `jepa_monitor` (10 Hz, `every=50`, `owns=('monitor',)`) and `cortex_edge` (20 Hz, `every=25`, `owns=('cortex',)`) run concurrently without contending for the 500 Hz `('body',)` slot.
- **Idle-yield clamp**: when any proposal sets `task_strategy=True`, `balance_stand["want"]` is clamped to `0.01`, preventing idle standing from outbidding low-trust task strategies while still letting trust rank strategies against each other.
- **Clean observation ordering**: Eye updates -> L2 task rungs publish nav goal -> L1 transit computes nav/micro errors against that goal -> monitors update.
- **Hand-calibration anomaly event**: emits `body.hand_off` once per eye frame when kinematic vs. visual hand error persists for `3` frames.

## What Was Hacky / Broken (Do NOT repeat)
- **Catch disabled during tasks**: `self.catch.task_ids = frozenset()` — mid-reach catch preemptions voided task bets instead of recovering cleanly, leaving manipulation unguarded.
- **Dual `RobotModel` specs**: instantiated separate `prim_spec.RobotModel()` and `l0_spec.RobotModel()` instances.
- **Untyped `nav_bus` god-dict**: mixed navigation state (`goal`, `goal_key`, `route`, `wp_idx`, `aligned`, `pos_tol`, `yaw_tol`, `snags`) with ad-hoc side-channel flags (`eye_forget`, `pace`).
- **Bolted-on hooks**: inline `Ear` import and scanning `events_out` for specific string event names.

## Refactor Target
Replace `nav_bus` dict with a typed `NavBus` dataclass, unify into one `RobotModel`, design an explicit catch-to-task handoff contract (pause/resume or explicit fall-miss) so `CatchReflex` guards manipulation, and promote observers/alarms to a uniform hook interface.
