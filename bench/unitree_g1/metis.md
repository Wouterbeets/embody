# Robotics & Embody Metis (Distilled from Prior Blind Humanoid Run)

These are verified, morphology-agnostic lessons learned by an earlier blind agent that went from dead flat on the floor (18 shuffled motors, zero resets) all the way through standing, walking, obstacle slalom, and self-coached 10 m sprints (PR 13.87 s, 141/142 autonomous floor recoveries). **Your new body has different joints, different shuffled motor/marker IDs, real 6 ms transport latency, motor back-EMF, and hardware fall penalties — never assume IDs or gains from the old robot; re-identify your exact body first, then apply these principles:**

## 1. Fast Blind System ID (~3–5 min)
- Immediately install one short `# resident: jsonl` `probe.py` that pulses each anonymous motor `0..N-1` one at a time with gentle torque (`±0.15..0.30` for 80–120 ms, `0.15 s` quiet gap between pulses) while logging synchronized `body` (`imu`, `cam_p`, `fn`) + `motors` (`q`, `dq`, `tau`, `max_tau`, `q_min`, `q_max`), then emits `wake_mind` and retires itself (`# when: never`).
- From 3D camera marker displacements (`cam_p`), IMU gyro reactions, rated `max_tau`, and `q_min`/`q_max` mirror ranges, reconstruct the exact kinematic tree, L/R symmetric motor pairs (mirror roll/yaw signs, matching pitch signs), waist/trunk joints, arm/wrist joints, and ground-contacting feet/hands (`fn`).
- Persist the verified motor & marker table immediately via `self hear` (`fact.learned`) so every future wake inherits it cleanly.

## 2. Floor-to-Stand Biomechanics (Zero Human Resets)
- **Skip naive supine sit-ups and symmetric bear-squats** — they waste 30+ minutes fighting poor leverage.
- Proven multi-stage recovery sequence from any fallen orientation (compute pelvis rotation matrix `r20` = supine/prone, `r21` = left/right side, `r22` = up_z from `pelvis_q`):
  1. **Roll to prone**: bottom arm straight overhead, top leg bent at knee and whipped across + top arm pushing behind back → onto side → flop flat onto belly.
  2. **Starfish brake**: widen limbs briefly on belly to kill residual roll velocity.
  3. **Child-pose → vertical kneel**: actively hold waist joints neutral/stiff (if the robot has a waist!), tuck knees/shins under hips, push chest upright with hands/arms onto vertical knees.
  4. **Half-kneel lunge OR vertical-pop kneel-jump → stand**: plant feet solidly underneath COM, shift weight over planted feet, drive smoothly upright into an overdamped active `stand` balance reflex (active COM/pitch/roll feedback).
- Respect any hardware fall cool-down (`task.hw.cooldown_s > 0`): wait calmly until motors re-enable, then reset your get-up state machine cleanly.

## 3. Stable Walking, Obstacle Avoidance & Sprinting
- **Verified swing-foot liftoff (`sw_lifted`)** before allowing touchdown leg-switch — prevents double-trigger shuffling.
- **High knee + hip lift bell** during swing for reliable ground clearance.
- **Symmetric deadbeat LIPM capture-point foot placement** + ground-relative stance ankle pitch/roll with toe push-off + lateral-velocity-aware initial stance leg.
- **Damp extra DOFs cleanly**: keep waist roll/pitch/yaw stiffly stabilized around neutral (or gently compensating trunk pitch/roll) and wrists/arms cleanly damped (or counter-swinging shoulders) so uncommanded limbs never destabilize the trunk.
- **Sprinting**: add speed-scaled paw-back retraction and a forward **speed governor** (`gov_brake` when `v_fwd > v_des`) so the robot accelerates fast without over-pitching and faceplanting mid-track.

## 4. Real-Hardware Physics & Offline Simulation
- This robot has **6 ms command latency (3 ticks)**, **operator slew-rate clamping**, **BLDC back-EMF torque-speed dropoff** near `max_dq`, and **hardware fall wear + 5 s cool-down penalties**.
- Add velocity damping (`kd`) / phase lead to stay stable under 6 ms lag, and avoid wasting dozens of falls tuning blind live: **build a fast local C dynamics/LIPM/multi-body simulator** calibrated against gentle live traces, evolve/sweep parameters offline, and hot-swap only vetted controllers live.

## 5. `embody` Spinal-Cord Craft
- Compile all 500 Hz controllers to **C `# resident: shm`** via `embody header` + `embody pack ... --resident shm` (~2–8 µs/tick).
- Build a clean layered graph: `getup` (`!task.upright`, `want 0.90`), `stand` (`task.upright`, `want 0.50`), `walk` (`stage_idx 1..3`, `want 0.85`, `fallback stand`), `sprint_arm` (`stage_idx=4`, `want 0.85`, `fallback stand`), `sprint_go` (`stage_idx=4 armed|running`, `want 0.90`, `fallback stand`).
- Subscribe to **`embody.mine`** in every stateful C reflex and reset internal phase timers cleanly on handoffs.
- **Wire real `predict` / `expect` bets** (e.g. `predict.expect.*` / `predict.tol.*` / `predict.horizon` in `shm` or `# expect:` / `# within:`) so `view/ledger` tracks actual precision and surprise wakes alert you automatically when a controller regresses or stalls.
- Keep verified discoveries in `self` (`fact.learned`) and call **`embody sleep "<concise handoff>"`** after landing each coherent milestone to flush context and wake fresh.
