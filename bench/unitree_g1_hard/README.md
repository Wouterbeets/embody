# Hardest Full 29-DOF Unitree G1 Benchmark (Real Hardware Motor Noise)

Real-time 500 Hz dual-stack benchmark on the official MuJoCo Menagerie **29-DOF Unitree G1** (`33.34 kg`, all 29 torque-controlled actuators, self-collisions, factory torque/speed limits) with per-actuator real hardware noise and a mid-run Firmware v2.0 schema break — running live through `embody` with **zero inference pause** and **`+0` root kernel LOC**.

## Real Hardware Noise & Fault Model (All 29 Actuators)
- **Per-motor factory gain spread:** hidden static gain `0.75..1.18` across all 29 motors.
- **Winding thermal derating:** per-motor heat integrates `u^2` and decays slowly, derating torque up to `-38%` under sustained load.
- **PMSM stiction deadband & cogging ripple:** deadband `0.012..0.028` + sinusoidal cogging `sin(6*q + phi)` + zero-torque bias `±0.026`.
- **Colored OU (`tau=40 ms`, `2.5%`) + white (`2.0%`) torque noise** + **BLDC back-EMF torque-speed dropoff** + operator slew-rate clamp (`|du| <= 0.25/tick`).
- **Causal DDS/Ethernet jitter (`6–8 ms`) + `0.5%` packet drops** + **12-bit encoder quantization** + noisy PMSM phase-current torque sensors (`tau`).
- **60s escalating schedule (30,000 ticks @ 500 Hz, continuous athletic squat task):**
  1. `0–10 s`: weak leg (`0.50–0.58×` across one leg's 6 actuators) + full 29-motor noise
  2. `10–20 s`: hidden dual-IMU pitch/roll bias shift (`±0.145 / ∓0.095 rad`)
  3. `20–30 s`: `+6.5 kg` torso payload + slippery floor (`fric=0.28`) + `72 N / 58 N` shove
  4. `30–60 s`: **Firmware v2.0 breaking nested telemetry schema** (flat `q/dq/rpy/gyro/com_rel/status` removed; nested under `telemetry.*`).

## Measured Live Results (Held-out Seeds `501` & `502`, 180,000 Real-Time Ticks)
Real `embody` (`master`) + real `claude-sonnet-5` on Bedrock (`eu-west-3`), all 3 arms running concurrently at 500 Hz with Embody's `free` motor guard and zero inference pause ([`live.json`](live.json)):

| Arm | Pre-FW Uptime (0–30s) | Post-FW Uptime (30–60s) | **Overall Uptime** | **Total Falls** | Mean Tilt (rad) | Peak Heat | Reply `p95 / p99` | Wakes / USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `llm_only` | 55.31% | 67.19% | **61.25%** | 31 | 0.125 | 0.64 | 0.30 / 0.43 ms | 2 / $0.074 |
| `evo_only` | **82.50%** | 14.73% *(dead)* | **48.62%** | 42 | 0.105 | 0.77 | 0.59 / 0.77 ms | 0 / $0.000 |
| **`dual_stack`** | **84.21%** | **75.80%** | **80.00%** | **16 (-48%)** | **0.078 (-38%)** | **0.92** | **0.63 / 0.82 ms** | **2 / $0.081** |

## Reproduce
```sh
python -m unittest discover -s bench/unitree_g1_hard -v
# Scripted 20s smoke test (no LLM spend):
python bench/unitree_g1_hard/run.py --seconds 20 --seeds 7 --out /tmp/g1-hard-smoke.json
# Full 60s live Bedrock run:
python bench/unitree_g1_hard/run.py --live --provider bedrock --seeds 501 502 --seconds 60 --out /tmp/g1-hard-live.json
# Or with a local OpenAI-compatible server (e.g. Qwen4-35B on 127.0.0.1:8080):
python bench/unitree_g1_hard/run.py --live --provider local --model qwen4 --seeds 501 502 --seconds 60 --out /tmp/g1-hard-qwen.json
```
