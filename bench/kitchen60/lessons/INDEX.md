# Distilled Lessons Library — Master Index

You are starting from a **fresh, blank body** (`embody.py` + `self.py` + clean `servo.py` + blank `motor.py`) with **zero inherited controllers and zero inherited weights**.

This `/lessons/` directory distills **all 42 legacy scripts** from the previous `r001` body (~4.4 MB of accumulated patches) plus empirical failure logs from Kitchens 1–6, 11–14, Sprint, Hands, GPU Dojo, and Mothership into clean engineering knowledge.

**Your job is a ground-up refactor and optimization across 60 kitchens:** build a clean, minimal, high-performance body (~8–12 cohesive modules instead of 42 fragmented files), verify everything with `sim_run` / `dojo_run` / `gcp_run`, and hot-install via `./install`.

---

## Recommended Refactored Architecture (~9 Clean Modules)

| New Module | Consolidates Legacy Scripts | Core Responsibility |
|---|---|---|
| `embody.py` *(immutable)* | `embody.py` | 95-line bet-arbitration kernel — keep untouched |
| `self.py` + `servo.py` *(starter provided)* | `self.py`, `servo.py`, `lean_adapter.py`, `inspect_self.py` | 500 Hz wire, single-writer log + inbox, symmetric-preemption `BetLoop` (fix double-crediting!) |
| `robot_core.py` | `l0_spec`, `prim_spec`, `prim_damp`, `l0_com`, `prim_mass`, `prim_frame`, `prim_arm_fk` | Single 43-DOF `RobotModel`, exact FK + 10-DOF waist+arm Jacobians, 3D CoM, SE(2)+Z `Frame`, serializable `DerivedState`, `safe_damp`, `motor_curve` |
| `whole_body.py` | `l0_balance`, `prim_balance_reflex`, `l0_net`, `l1_catch`, `rung_balance`, `rung_safe` | Unified CoM balance (`ω_world = R·ω_local`), capture-point stability estimator (no dead zones!), lazy C MLP `Policy` runtime |
| `loco_policy` + `nav.py` | `l1_getup`, `l1_gait`, `l1_omni`, `l1_run`, `run_policy.c`, `loco_params`, `rung_transit`, `rung_sprint` | GPU-trained (`dojo_run`) mirror-symmetric 50 Hz getup + omnidirectional velocity/recovery policies (compiled C kernel) + revision-keyed pose/path tracker (no aim-offset stacking, handles pure-yaw!) |
| `vision.py` (+ C net) | `cortex_eye.c`, `prim_eye`, `prim_bodyview`, `prim_target` | Detached-thread AVX2 U-Net (if/when trained via `dojo_run`/`sim_run`), interpolated pose ring, anisotropic 3D triangulation with `doubt()`, torso-invariant self-occlusion, robust worktop `FrontRange` |
| `obstacles.py` | `prim_snag`, `prim_cortex_edge` | 2D local occupancy grid (low snag layer + 8-ray waist ring) with footstep carving + A*, plus filtered `ArmContactDetector` |
| `manip.py` | `prim_arm_ik`, `prim_blade`, `prim_grasp` | Unified fixture-frame SE(3) DLS/QP waist+arm IK (per-axis weights, quaternion-log SO(3), adaptive damping, arbitrary tool frame) + mirrored compliant Hand Impedance Controller |
| `tasks.py` + `skills.json` | `motor.py`, `rung_task_base`, `rung_task_fixture`, `rung_task_pickplace`, `skills.json`, `prim_wake` | Typed `NavBus`, explicit perception-action FSM (`SEARCH -> TRIANGULATE -> ACT -> JUDGE`), compact parameterized skill templates, clean `WakePrim` |

*(Omit `prim_jepa.py` / `jepa_predict.py` from the hot loop until a closed-loop consumer beats deterministic detectors offline.)*

---

## Script-by-Script Lesson Cards (`/lessons/scripts/`)

### Layer 0 — Substrate & Plumbing (7)
- [embody.md](scripts/embody.md) — 95-line bet kernel (keep verbatim)
- [self.md](scripts/self.md) — Event-sourced state & inbox absorption
- [servo.md](scripts/servo.md) — 500 Hz wire, log rotation, UTF-8 & double-credit fixes
- [lean_adapter.md](scripts/lean_adapter.md) — Robotics bet adapter (`until`/`void`, symmetric preemption)
- [inspect_self.md](scripts/inspect_self.md) — Mind-side read/write client over `/state/inbox`
- [prim_wake.md](scripts/prim_wake.md) — Frozen-prior Bayesian surprise alarm & arm-jam mute
- [live_question.md](scripts/live_question.md) — Incident telemetry stream lessons (K2 handoff illusion)

### Layer 0 — Kinematics & Whole-Body (9)
- [l0_spec.md](scripts/l0_spec.md) — 43-DOF layout, mirror flips, rated speeds, `motor_curve`, PD presets
- [l0_com.md](scripts/l0_com.md) — Waist+arm URDF chain, CoM models, `stand_leg_pose`, 2D hull margin
- [l0_balance.md](scripts/l0_balance.md) — `squat_manifold`, standing/reach balance (fix `ω_world = R·ω_local`)
- [l0_net.md](scripts/l0_net.md) — Zero-numpy C MLP `Policy` & `Library` wrapper
- [prim_spec.md](scripts/prim_spec.md) — `compute_derived` & 8-ray clearance ring (merge into `robot_core`)
- [prim_frame.md](scripts/prim_frame.md) — SE(2)+Z fixture `Frame` (fix partial-Z transform bug)
- [prim_mass.md](scripts/prim_mass.md) — Duplicate CoM wrapper (delete)
- [prim_damp.md](scripts/prim_damp.md) — Duplicate damp/hold helper (delete)
- [prim_balance_reflex.md](scripts/prim_balance_reflex.md) — Duplicate balance + dead `counterweight` (merge)

### Layer 1 — Locomotion, Recovery & Sprint (10)
- [l1_getup.md](scripts/l1_getup.md) — 50 Hz ELU-MLP getup (kill open-loop `7.4× kp` whip, fix dead zone)
- [l1_catch.md](scripts/l1_catch.md) — Capture-point estimator & catch reflex (kill proposal suppression)
- [l1_gait.md](scripts/l1_gait.md) — Analytical LIPM leg IK (`L1=0.3366, L2=0.3000`, retire `TurnPrim`)
- [l1_omni.md](scripts/l1_omni.md) — 1-cycle moving-average + half-cycle lead pose controller (kill double aim offset)
- [l1_run.md](scripts/l1_run.md) — Mirror-symmetric 50 Hz ELU-MLP + self-modulated clock + C kernel (promote!)
- [loco_params.md](scripts/loco_params.md) — Analytical param soup (never `{**walk, **catch, **omni}`!)
- [rung_balance.md](scripts/rung_balance.md) — Squat-to-stand entry & `[0.55, 0.65] m` height gap fix
- [rung_safe.md](scripts/rung_safe.md) — Fault damping guard outside the bet loop
- [rung_sprint.md](scripts/rung_sprint.md) — Track sprint intent producer
- [rung_transit.md](scripts/rung_transit.md) — Back-out routing & K2 yaw/handoff deadlock fix

### Layer 0/1 — Vision, Memory & Snags (8)
- [cortex_eye.md](scripts/cortex_eye.md) — Detached-thread AVX2 15-layer U-Net on `320×240` RETA head panel
- [prim_eye.md](scripts/prim_eye.md) — 250 Hz pose ring + anisotropic 3D information filter + clock alignment
- [prim_bodyview.md](scripts/prim_bodyview.md) — Torso-invariant pinhole camera & capsule self-occlusion
- [prim_cortex_edge.md](scripts/prim_cortex_edge.md) — Sensorless 500 Hz arm-contact detector (delete broken `scan_retina_edges`)
- [prim_target.md](scripts/prim_target.md) — Spawn-centered grounding, mate validation, `FrontRange` worktop depth
- [prim_snag.md](scripts/prim_snag.md) — Deferred low-obstacle boxes + footstep carving -> 2D occupancy grid
- [jepa_predict.md](scripts/jepa_predict.md) — C99 SIGReg predictor & prequential honesty baselines
- [prim_jepa.md](scripts/prim_jepa.md) — Dead 50 Hz JEPA hook (omit until closed-loop consumer proven)

### Layer 1 — Manipulation & Arm IK (4)
- [prim_arm_fk.md](scripts/prim_arm_fk.md) — Exact waist+arm offsets, base quats, tip offsets (`0.191 m`), lift clearance
- [prim_arm_ik.md](scripts/prim_arm_ik.md) — 3-DOF/6-DOF DLS IK, `STRAIGHT=1.28`/`BESIDE=0.33`, tactile `feel`, `HOLD_BACK=-0.03`
- [prim_blade.md](scripts/prim_blade.md) — Nullspace projection, elbow-out rest posture, quaternion-log upgrade
- [prim_grasp.md](scripts/prim_grasp.md) — Exact L/R 7-DOF hand indices (`29..35`/`36..42`), compliant impedance & thumb tuck

### Layer 2 — Task Architecture & Skills (5)
- [motor.md](scripts/motor.md) — Top-level `Body` dispatcher -> typed `NavBus` & uniform hooks
- [rung_task_base.md](scripts/rung_task_base.md) — Goal/body channels, `task_fell` falsifier, height-parametric stances, pre-touch steering
- [rung_task_fixture.md](scripts/rung_task_fixture.md) — Multi-view `SIDES`/`JUDGE`, single-leaf synthesis, restore `loop.trust()`
- [rung_task_pickplace.md](scripts/rung_task_pickplace.md) — Procedural counter-to-sink sweep (kill `d["cube"]` & lambdas)
- [skills_json.md](scripts/skills_json.md) — Compact schema-validated templates + >=2 strategies for every task

---

## Companion Guides
- [FAILURES.md](FAILURES.md) — Top empirical failure modes from K1–K6, K11–K14, and Mothership
- [RUNTIME_API.md](RUNTIME_API.md) — Exact 500 Hz wire, `sim_run`, `dojo_run`, `gcp_run`, `snap.py`, and `./install` reference
