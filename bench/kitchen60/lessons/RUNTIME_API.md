# Runtime & Tooling API Reference

This documents the exact sandbox tools, simulator APIs, GPU Dojo APIs, and live robot wire contract available in this harness.

---

## 1. Live Robot Control Wire (500 Hz)
- Your controller lives in `/home/agent/work` (`embody.py`, `self.py`, `servo.py`, `motor.py`, plus any `.py`, `.c`, `.h`, `.so`, `.bin`, `.json`, `.txt`, `.dat`, `.pkl` modules you build; max 64 MiB snapshot).
- **Keep `embody.py` untouched** (95-line immutable arbitration kernel).
- `control.py` runs `/app/servo.py` inside a networkless sandbox with `/state` (`SELF_HOME=/state`), `/kit`, `/run/robot/spec.json`, and `/live/retina`.
- Every 2 ms (`500 Hz`, `DT = 0.002`), `servo.py` receives one JSON state line on `stdin` and outputs one JSON command line on `stdout`:
  - `{"q": [43 floats], "dq": [43 floats], "kp": [43 floats], "kd": [43 floats], "tau": [43 floats]}` (or `null` to hold prior targets).
  - Hard gain caps enforced by physics: `kp <= 250.0` (29 body) / `25.0` (14 hand); `kd <= 40.0` (29 body) / `5.0` (14 hand); torques clipped to actuator `effort_limit`.
- **Installing a new revision live**: run `./install` (atomic snapshot into `archive/rNNN` + hot-swap into the live 500 Hz bridge; always verify syntax/import and run a `sim_run` smoke test BEFORE `./install`).
- **Task scoring invariant**: the world records `tasks_done` on the first valid true tick, **but a task ONLY advances and counts as a hold after 500 consecutive valid true ticks** (`holds.json`). Upon task advance, the scene reloads with the robot supine on the floor.

---

## 2. `sim_run` — Isolated 500 Hz CPU RoboCasa + EGL Simulator
- CLI:
  - `sim_run [--timeout SEC] -c "<code>" [args...]`
  - `sim_run [--timeout SEC] script.py [args...]` (script must live under `/home/agent/work`)
- Runs inside a networkless bwrap worker with MuJoCo 3.3.1, NumPy, NVIDIA EGL (`MUJOCO_GL=egl`), `/kit`, `/dojo`, `/lessons`, `/live`, `/history`, `/state`, and writable `/home/agent/work`.
- Up to 4 concurrent local workers, timeout up to `600s` (default `180s`).
- **`/kit/sim_env.py`**:
  ```python
  import sim_env
  w = sim_env.make_sim_world(
      task="OpenDrawer",     # 8 tasks: OpenDrawer, CloseDrawer, TurnOnSinkFaucet,
                             # StartCoffeeMachine, OpenMicrowave, TurnOnMicrowave,
                             # OpenCabinet, PickPlaceCounterToSink
      seed=42, layout_id=1, style_id=1,
      duration_s=60.0, settle_ticks=500,
      render=False,          # False: ~930 Hz headless; True: EGL RETA v1 960x240 RGB24
      render_every=50,
      retina_path=None,      # set path + os.environ["RETINA_PATH"] when render=True
  )
  s = w.step()               # returns 500 Hz observation dict
  w.apply_command(cmd_dict)  # applies {"q": [...], "kp": [...], "kd": [...], ...}
  w.reset_floor()            # fast in-place reset to supine floor spawn (no XML rebuild)
  ```

---

## 3. `dojo_run` — Isolated RTX 4090 GPU Dojo (`mujoco_warp`)
- CLI:
  - `dojo_run [--timeout SEC] -c "<code>" [args...]`
  - `dojo_run [--timeout SEC] script.py [args...]`
- Runs on local **RTX 4090** with `mujoco_warp`, `warp-lang`, CUDA (`CUDA_VISIBLE_DEVICES=0`), writable `/tmp/warp_cache`, and `/dojo` (`batch.py`, `physics.py`, `rolls.py`, `models/{hull,capsule}.xml`, `rig/`).
- Up to ~1M steps/s at `nworld=4096` for rapid RL / ES / trajectory optimization of standup, balance, catch, and locomotion policies.
- **CRITICAL SIM-TO-REAL RULE**: `dojo_run` uses MuJoCo 4.2 Warp + simplified hull/capsule geometry (not full kitchen meshes). **Always verify transfer on CPU RoboCasa via `sim_run` before installing.**
- Key `/dojo` modules:
  - `physics.py`: `Rig(root)` CPU 500 Hz ground-truth headless G1 (`reset`, `step`, `contacts`, `observe`).
  - `batch.py`: `Batch(xml_path, data, n)` CUDA-graph batched 500 Hz Warp evaluator (`nq=50, nv=49, nu=43, dt=0.002`).
  - `rolls.py`: `RollBatch(Batch)` evolutionary search template (`spawn`, `race`, `diverse`).

---

## 4. `gcp_run` — Dynamic GCP Spot CPU Compute Pool (Parallel Rollouts & Sweeps)
- CLI:
  - `gcp_run [--cpus 8|16] [--timeout SEC] [--sync-back GLOB] script.py [args...]`
  - `gcp_run status` (inspect active Spot VMs, remaining €100 compute budget, and queue)
- Dynamically provisions ephemeral Spot CPU VMs on GCP (configured via `GCP_PROJECT`, up to 24 vCPUs across pool, auto-reaped after idle TTL or €100 spend cap) pre-staged with the CPU environment + `/kit/sim_env.py`.
- Ideal for **large parallel multi-kitchen / multi-seed evaluation sweeps**, hyperparameter searches, and cross-kitchen regression testing across 8–24 parallel CPU cores without touching local 500 Hz real-time CPU cores!
- Note: GCP pool is **CPU-only** (no cloud GPUs); use `dojo_run` for RTX 4090 GPU Warp training and `sim_run` for EGL rendered vision tests.

---

## 5. `snap.py` — Live Retina Snapshot Reader
- `/live/retina/retina.bin` (or custom `RETINA_PATH`) is a seqlock-protected **RETA v1** binary frame:
  - 64-byte header `<IIQIIIIQ24s` (magic `0x41544552` `"RETA"`, ver `1`, `BUSY_BIT = 1 << 63` on `seq`), followed by `w × h × 3` RGB24 bytes (`960×240` = 3 side-by-side `320×240` panels: `head`, `view`, `birdeye`).
- CLI: `python3 /kit/snap.py --retina /live/retina/retina.bin -o snap.jpg [--panel all|both|head|view|birdeye]`
- Python: `seq, w, h, c, t_ms, raw_rgb24 = snap.grab_frame(path)`.

---

## 6. Inspecting Live State & Memory
- `/live/status.json`: 1 Hz live telemetry (`task`, `tick`, `world_hz`, `servo_hz`, `active`, `valid`, `commands`).
- `/live/spec.json`: canonical 43-DOF robot spec (joint names, limits, actuator limits, body geometry).
- `/history/`: downsampled tick history + wakes.
- `/state/`: persistent `events.jsonl`, `checkpoint.json`, `archive/`, and `/state/inbox/` (Mind writes atomic `*.jsonl` event batches here; servo drains at 1 Hz).
- `/lessons/`: read-only distilled lesson library (`INDEX.md`, `FAILURES.md`, `RUNTIME_API.md`, `scripts/*.md`).
