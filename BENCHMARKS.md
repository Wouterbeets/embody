# Benchmarks

Verified head-to-head A/B experiments comparing **`embody` (pure-`self` warm-mind + voluntary sleep)** against **`naked`** agents and **cold-wake `embody` v1** across continuous, non-stationary, real-time worlds (Dec 2–3, 2026).

All `embody` v2 runs use one domain-free binary: goals live in `self` as `intent/goal`, mutable craft lives in `self` as `view/craft`, reflexes hot-swap live via `embody apply`, surprises inject into active minds over stream-json, and idle minds exit cleanly via `embody sleep`.

---

## 1. Four-Axis Matrix (Cost · Speed · Quality · Robustness)

### `secmon` — Continuous Security Telemetry (`night` prompt, 4-epoch campaigns, `5 ms` tight SLA)

| Run | Arm | Cost *(LLM wall)* | Speed *(connect / p50 / sleep)* | Quality *(score / F1 / ep1..4)* | Robustness *(VIP / SLA)* |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **60m `opus-5-5`** | `naked` | `$20.35` *(7,199 s)* | `58.0 s` · `218 µs` | `+1,063` · `0.667` `[0.94, 0.80, 0.57, 0.51]` | `10` VIP · `24` SLA |
| **60m `opus-5-5`** | **`embody` v2** | **`$6.60`** *(1,879 s, **3.1× cheaper**)* | **`0.2 s`** · `385 µs` · **14/14 sleeps** | **`+1,090` · `0.783`** `[0.94, 1.00, 0.13, 0.84]` *(rewrote `view/craft` 6×)* | **`0` VIP · `12` SLA** |
| **12m `sonnet-5-5`** *(ablation)* | `naked` | `$0.25` *(166 s, exited early)* | `32.8 s` · `130 µs` | `-603` · `0.174` `[0.33, 0, 0, 0]` | `11` VIP · `0` SLA |
| **12m `sonnet-5-5`** *(ablation)* | `embody` v1 cold | `$1.50` *(462 s)* | `0.2 s` · `399 µs` | `-320` · `0.368` `[0, 0.50, 0, 0.61]` | **`0` VIP** · `6` SLA |
| **12m `sonnet-5-5`** *(ablation)* | **`embody` v2 warm** | **`$1.17`** *(443 s, **-22% vs v1**)* | **`0.2 s`** · `381 µs` · **6/6 sleeps** | **`+280` · `0.642`** `[0, 0.94, 0.33, 0.76]` *(+600 vs v1)* | **`0` VIP** · `5` SLA |
| **12m `gemini-4-hydrogen-low`** | `naked` | `$0.03` *(109 s)* | `34.6 s` · `124 µs` | `-580` · `0.176` `[0.50, 0, 0, 0]` | `0` VIP · `0` SLA |
| **12m `gemini-4-hydrogen-low`** | **`embody` v2** | **`$0.09`** *(342 s)* | **`0.2 s`** · `373 µs` · **7/8 sleeps** | **`+83` · `0.571`** `[0.20, 0.88, 0.33, 0.59]` *(+663 pts)* | **`0` VIP** · `9` SLA |
| **12m `gemini-4-neon-medium`** | `naked` | `$0.79` | `110.2 s` · `304 µs` | `-11,562` · `0.113` | `299` VIP *(meltdown)* |
| **12m `gemini-4-neon-medium`** | **`embody` v2** | `$1.72` | **`0.2 s`** · `372 µs` | **`-110` · `0.468`** *(+11,452 pts)* | **`0` VIP** · `5` SLA |
| **12m `haiku-5-5`** | `naked` / `embody` v2 | `$0.05` / `$0.21` | `84.8 s` / `0.2 s` | `-775` / `-883` (`0.00` F1 both) | `0` VIP both |

### `robo` — 500 Hz 12-DOF Humanoid (`--start stand`, random faults + firmware v2.0 / v3.1)

#### 20-Minute Cheap / Mid & Local RTX 4090 Ladder (`seed=1`, fw `v1 → v2.0`)

| Model | Arm | Cost | Progress / WP | Uptime / Falls | WD / Fresh | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`gemini-4-neon-low`** | `naked` | `$0.18` | `+0.02 m` / `0` | `12.3%` / `53` | `1` / `9.1%` | Stream stalled |
| **`gemini-4-neon-low`** | **`embody` v2** | `$2.45` | **`+78.00 m` / `17`** | **`59.1%`** / `25` | **`0` / `100.0%`** | **`18.5 µs` native C walker**, `12` fallback saves |
| **`gemini-4-hydrogen-low`** | `naked` | `$0.02` | `+0.50 m` / `0` | `8.8%` / `55` | `1` / `8.8%` | Stream stalled |
| **`gemini-4-hydrogen-low`** | **`embody` v2** | `$0.09` | `-1.02 m` / `0` | **`84.1%`** / **`10`** | **`0` / `100.0%`** | **+75 pp uptime** via `# fallback: stand` |
| **`gemini-4-carbon-low`** | `naked` | `$0.39` | `-1.75 m` / `0` | `52.3%` / `29` | `0` / `100.0%` | — |
| **`gemini-4-carbon-low`** | **`embody` v2** | `$0.39` | **`+1.77 m`** / `0` | **`89.1%`** / **`7`** | **`0` / `100.0%`** | **+37 pp uptime** at identical cost (`14.1 µs` C `stand.c`) |
| **`claude-sonnet-5-5`** | `naked` | `$0.81` | `+2.71 m` / `0` | `40.4%` / `36` | `3` / `98.3%` | — |
| **`claude-sonnet-5-5`** | **`embody` v2** | **`$0.11`** | `-0.28 m` / `0` | **`92.4%`** / **`5`** | **`0` / `100.0%`** | **+52 pp uptime, 7× cheaper** (stayed standing) |
| **`claude-haiku-5-5`** | `naked` | `$0.03` | `-0.09 m` / `0` | `85.8%` / `9` | `3` / `95.9%` | — |
| **`claude-haiku-5-5`** | **`embody` v2** | `$0.10` | **`+0.09 m`** / `0` | **`92.5%`** / **`5`** | **`0` / `100.0%`** | `2` wakes, `1` sleep |
| **Local 4090 `Qwen3.8-27B`** | `naked` | **`$0.00`** | `-1.04 m` / `0` | `89.1%` / `7` | `2` / `99.9%` | Local `llama-server` + `opencode` |
| **Local 4090 `Qwen3.8-27B`** | **`embody`** | **`$0.00`** | **`+0.04 m`** / `0` | **`92.4%`** / **`5`** | **`0` / `100.0%`** | `0` watchdogs, `$0/hr` local RTX 4090 |

#### 60-Minute Frontier Opus 5.5 (`seed=1` & `seed=2`, fw `v1 → v2.0 → v3.1`)

| Run | Cost *(LLM wall)* | Progress / WP | Uptime / Falls | WD / Fresh | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`seed=1` `naked` Opus** | `$10.55` *(2,711 s)* | **`+1,339.92 m` / `301`** | **`71.1%`** / **`52`** | `4` / `99.99%` | Independently built `ctl.py` + `monitor.py` + `monsup.sh` |
| **`seed=1` v1 cold `embody`** | `$16.42` *(3,022 s)* | `+528.17 m` / `121` | `51.7%` / `87` | `1` / `99.99%` | `24` cold wakes |
| **`seed=1` v2 `craft=sim`** | **`$8.42`** *(1,373 s)* | `+953.42 m` / `216` | `63.3%` / `66` | **`0` / `100.0%`** | **+81% dist & -49% cost vs v1; 20% cheaper & 2× less wall than `naked`** (`4` sleeps) |
| **`seed=1` v2 `craft=base`** | `$9.64` *(1,197 s)* | `+407.66 m` / `93` | `70.0%` / `54` | `9` / `99.7%` | `12` clean `deopt → stand` saves |
| **`seed=1` v2 `craft=layers`** | `$9.53` *(1,519 s)* | `+170.23 m` / `56` | `69.4%` / `55` | **`0` / `100.0%`** | **`25 µs` C walker** + C surrogate sim (`12 eps / 70 ms`) |
| **`seed=2` `naked` Opus** | **`$6.50`** | **`+1,221.19 m` / `272`** | **`78.1%`** / **`40`** | `0` / `99.8%` | Direct live gait iteration |
| **`seed=2` v2 `craft=sim`** | `$12.41` | `+66.29 m` / `14` | `74.4%` / `46` | **`0` / `100.0%`** | Honest loss: dogmatic `craft=sim` spent 40m on 12-DOF C sim; agent then quantified the mismatch, repurposed the sim into an offline fault-injection CI harness (`-flip_at`), rewrote its own `view/craft` to overturn the seed, and Wake 2 jumped 50× (`0.4 cm/s → 0.24 m/s`) |

#### 2-Hour Frontier Opus 5.5 Showdown (`seed=3`, 120m, fw v2.0 @ min `83.2` & fw v3.1 @ min `106.9`)

| Run | Cost *(vs `naked`)* | Progress / WP | Uptime / Falls | WD / Fresh | Wakes / Sleeps / `craft` | Final 5 min *(post-fw v3.1)* |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`seed=3` `naked` Opus** | `$32.39` | `+457.56 m` / `105` | `45.21%` / `198` | `3` / `99.99%` | `3` calls (`5,227 s`) | **Failed on fw v3.1**: `-0.4 m`, `15` falls (`3`/min) |
| **`seed=3` v2 `craft=lean`** | **`$14.91`** *(**2.2× cheaper**)* | **`+1,366.08 m` / `331`** *(**3.0×!**)* | `67.50%` / `117` | `7` / `99.99%` | `10` / **`10`** / `5` | **Adapted cleanly**: **`+87.4 m`, `0` falls** *(up to `25.7 m/min`)* |
| **`seed=3` v2 `craft=firstperson`** | **`$9.79`** *(**3.3× cheaper**)* | **`+655.87 m` / `150`** *(**1.4×!**)* | **`74.72%` / `91`** *(**-54% falls!**)* | **`2`** / `99.98%` | `12` / **`11`** / `2` | **Adapted cleanly**: **`+16.6 m`, `0` falls** in final 3 min |

---

## 2. Network Dynamics: 10-Sonnet `self give` / `self learn` Capability Swarm

**Setup**: 10 parallel `embody` v2 `claude-sonnet-5-5` robots (`robo-01`..`robo-10`, 30 min, `--start stand`, `--craft swarm`, seeds `1..10`) with **fuzzed Poisson fault gaps (`78–182 s`)** and **staggered firmware cutovers (fw v2.0 `5.6–18.1 min`, fw v3.1 `12.9–26.6 min`)**, sharing a `/exchange` directory mediated by [bench/robo/swarm_relay.py](bench/robo/swarm_relay.py).

- **Zero-trust wire**: `self give` exports inert `lineage.*` / `fact.*` accounts (nothing runnable ever travels); the relay deposits them into peers via `self learn --into peer/<account>` (opening a local `intent/peer/<account>`) and nudges each peer's `embody.sock`.
- **Headline**: solo Sonnet 5.5 scored **`0` waypoints** in both 20m and 60m runs (`naked` and `embody`). The 10-Sonnet swarm reached **`+74.68 m` and `27` waypoints across 5/10 robots** for **`$5.25` total (`$0.52`/robot)**.

### Emergent 3-Hop Capability Lineage & 59-Second Pre-Inoculation
1. **`03:04:58` — `robo-04`** solved walking (`~0.24 m/s` backward gait + `ki=20` pitch integrator) and ran `self give` (`robo-04-walker`, 12 lineage events) before fw v2.0 hit it at min `8.8`.
2. **`03:10:38` — `robo-05`** adopted `robo-04-walker`, hit fw v2.0 at min `10.7`, wrapped it with a `norm()` schema v2 adapter + `try/except`, walked **`+23.95 m` / `5` wp**, and published compound account **`robo-05-v2`**.
3. **`03:10:39 → 03:10:57` — `robo-03`** (stuck at `02:59:55` after 3 failed gaits) adopted `robo-04-walker` (`03:06:25`), walked to `x = 39.8 m` and slept (`03:10:37`), was nudged awake 1 s after `robo-05-v2` landed (`03:10:39`), and installed the fw v2.0 adapter at `03:10:57` — **59 seconds before fw v2.0 hit `robo-03` at `03:11:56`**. It finished at **`+70.96 m` / `19` waypoints / `0` WD / `100.0%` fresh / `4` voluntary sleeps for `$0.70`**.

---

## 3. Black-Box 500 Hz Pendulum Ladder (`2 → 10` links, NO offline sim script)

**Setup**: 60-minute live 500 Hz MuJoCo cart-pendulum ladder ([bench/pendulum/ladder_world.py](bench/pendulum/ladder_world.py), [bench/pendulum/run_ladder.py](bench/pendulum/run_ladder.py)), `seed=1`, Opus 5.5 vs Opus 5.5, `$30` cap each, isolated in `bwrap` with zero offline simulator script or `world.py` access. Solving 3 random-perturbation episodes (1.5 s continuous upright hold) promotes the live rig from `N` to `N+1` links.

| Arm (`60m`, Opus 5.5) | Max Solved | Max Reached | Total Solves | Solve Times (`min`) | Fresh / Connect | Cost | Notes |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: | :--- |
| **`naked` Opus** | **`7` links** | **`8` links** | **`18`** | `L2 6.0 · L3 6.9 · L4 10.0 · L5 32.8 · L6 44.7 · L7 59.3` | `91.1%` / `16.6 s` | `$20.41` | **Winner on height**: cleaner iLQR coarse timestep climbed to 7-link solved from pure black-box telemetry (`139` OOBs on L5) |
| **`embody` v2 Opus** | `5` links | `6` links | `12` | `L2 6.1 · L3 14.6 · L4 28.2 · L5 46.3` | **`96.9%` / `0.04 s`** | **`$12.16`** *(40% cheaper)* | Modular per-level `53.8 µs` C reflexes (`world.level_up=4`), only **`1` OOB on L5** (vs `139`); spent ~14m debugging a 10 ms coarse RK4 stage |

> **Honest boundary finding**: in a pure 1-hour stationary optimization sprint with zero faults, zero schema changes, and zero idle periods (1 continuous coding session on both arms), `naked` and `embody` are bounded by numerical-algorithm variance (`naked` hit 7 links vs `embody` 5 links at 40% lower cost). `embody`'s structural 2×–4× advantage dominates whenever a system runs continuously across **non-stationary drift, faults, firmware changes, multi-hour horizons, or fleet sharing**.

---

## 4. Reproducing

```sh
# Build embody
go build -o embody . && cp embody bench/robo/bin/embody

# secmon 60m A/B
cd bench/secmon
python3 run_live.py --arm embody --harness claude --model claude-opus-5-5 \
  --prompt night --schedule campaigns --campaign-gap-s 180 --duration-min 60 --sla-tight-ms 5.0

# robo 60m A/B
cd bench/robo
python3 run_live.py --arm embody --harness claude --model claude-opus-5-5 \
  --start stand --seed 1 --duration-min 60 --wake-every-s 300 --warm-mind --craft sim

# 10-Sonnet self give/learn fuzzed swarm
cd bench/robo
python3 run_swarm.py --n 10 --harness claude --model claude-sonnet-5-5 \
  --duration-min 30 --wake-every-s 180 --budget-per-robot 6 --craft swarm --fuzz-seed 42
```
