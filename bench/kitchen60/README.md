# `bench/kitchen60` — Fresh-Body Distillation, 11/11 Consecutive RoboCasa Kitchens & Held-Out Kitchen 54

**Live 1080p highlight reel & full interactive writeup:** https://embody.beets.cloud/g1

This benchmark is the direct sequel to [`bench/kitchen42`](../kitchen42). Instead of continuing to patch the sprawling 42-file body accumulated across four generations, we wiped the body back to a blank `motor.py`, distilled all 42 legacy scripts into 43 concise prose lesson cards ([`lessons/`](lessons/)), and gave four parallel Claude Opus 5.6 engineers a fresh blank body behind the same 95-line `embody.py` substrate.

## Headline Results

- **12 / 12 kitchens cleared 8/8** (**96 / 96** honest **500-consecutive-valid-tick holds** at 500 Hz, every task starting supine on the kitchen floor):
  - **11 / 11 consecutive kitchens overnight** (`K01`–`K11`, 11 h 24 m total wall clock, starting from a blank `motor.py`).
  - **Kitchen 10 (`K10`):** **8/8 completely unassisted** in **6m38s** (`398.8 s`), **0 falls**, **0 invalid ticks**, **0 mind wakes**.
  - **Unseen Held-Out Kitchen 54 (`layout=54, style=54, seed=777`):** withheld from both the vision training set (`HELD = {6, 12, 18, 24, 30, 36, 42, 48, 54, 60}`) and the engineers' prompts:
    - **Visit 1:** cleared **6/8 cold in 2m58s** (`177.7 s`, **0 falls**, **0 invalid ticks**) before an over-pushed left cabinet hinge inverted inward to `+2.73 rad`, blocking the run; engineers landed navigation/anchor fixes before reboot.
    - **Visit 2 (rebooted with Visit 1 fixes):** cleared **8/8 all held in 22m51s** (`1383.6 s`, 2 falls, 2 live hot-patches `r001`–`r002`, auto-stopped cleanly).
- **Compact clean rewrite:** **16 Python modules** + **2 C shared libraries** (`eye_net.c`, `loco_net.c`) + **5.8 MB** total neural weights (`eye_net.bin` 4.05 MB, `loco_policy.bin` 869 KB, `getup_policy.bin` 869 KB), replacing 42 legacy scripts.
- **Zero human demonstrations or teleoperation data.** Every line of control code, C inference, and policy training was authored autonomously by the agent pool.
- **Unchanged kernel:** `embody.py` remained byte-identical at **95 lines** throughout.
- **Compute:** 1 local RTX 4090 (local `mujoco_warp` GPU dojo + EGL RoboCasa sim) + **€1.08** total GCP Spot CPU spend (`gcp_broker.py`, €100 cap).

## What the Body Actually Sees (Honest Sensor & Sim Scope)

- **Neural detector (`eye_net.bin`, 4.05 MB):** pure **`320×240` monocular RGB** from the single head camera at ~10 Hz (zero range rays, zero depth map, zero stereo, zero wrist cameras).
- **Obstacle & counter-edge layer:** **`spatial.clearance_8`** — **8 horizontal waist range rays** at 10 Hz (`obstacles.py`, `vision.py`, `tasks.py`, `pickplace.py`).
- **Proprioception & sim-supplied state:** 43-DOF joint positions/velocities, foot contact forces, IMU/pelvis pose from MuJoCo/RoboCasa, and RoboCasa's binary task-done flag (used to trigger the 500-consecutive-valid-tick hold gate).
- **Sim-only caveat:** This entire benchmark runs in MuJoCo / RoboCasa simulation with idealized rigid contacts and no real-hardware transfer yet. Closing the sim-to-real gap (state estimation without sim pelvis pose, real sensor latency/noise, hardware safety) is separate future work.

## Overnight Progression: Fresh60 (`K01`–`K11`)

Every kitchen requires all 8 RoboCasa tasks (`OpenDrawer`, `CloseDrawer`, `TurnOnSinkFaucet`, `StartCoffeeMachine`, `OpenMicrowave`, `TurnOnMicrowave`, `OpenCabinet`, `PickPlaceCounterToSink`) to hold valid for **500 consecutive physics ticks (1.0 s)** starting from a supine floor spawn.

| Kitchen | Layout / Style | Held | Unassisted | Elapsed | Falls | Invalid Ticks | Waves | Revision | Settlement |
|---:|:---:|---:|---:|---:|---:|---:|---:|:---:|:---|
| **K01** | 1 / 1 | **8/8** | 0/8 | `119m01s` (`7141.2 s`) | 18 | 55 | 3 | `r009` | `all_held` (bootstrap from blank `motor.py`) |
| **K02** | 2 / 2 | **8/8** | 2/8 | `93m01s` (`5581.0 s`) | 2 | 43 | 3 | `r006` | `all_held` |
| **K03** | 3 / 3 | **8/8** | 3/8 | `44m45s` (`2685.2 s`) | 0 | 0 | 1 | `r003` | `all_held` |
| **K04** | 4 / 4 | **8/8** | 6/8 | `124m44s` (`7484.7 s`) | 1 | 26 | 3 | `r010` | `world_ended` (all 8 held at `7026.2 s`) |
| **K05** | 5 / 5 | **8/8** | 6/8 | `47m50s` (`2870.3 s`) | 0 | 0 | 1 | `r000` | `all_held` |
| **K06** | 6 / 6 | **8/8** | 7/8 | `43m47s` (`2627.7 s`) | 0 | 0 | 1 | `r003` | `all_held` |
| **K07** | 7 / 7 | **8/8** | 1/8 | `33m57s` (`2037.1 s`) | 0 | 13 | 1 | `r004` | `all_held` |
| **K08** | 8 / 8 | **8/8** | 2/8 | `34m37s` (`2077.8 s`) | 7 | 16 | 1 | `r004` | `all_held` |
| **K09** | 9 / 9 | **8/8** | 0/8 | `40m06s` (`2406.2 s`) | 4 | 61 | 1 | `r005` | `all_held` |
| **K10** | 10 / 10 | **8/8** | **8/8** | **`6m38s`** (`398.8 s`) | **0** | **0** | **0** | `r000` | **`all_held` (zero-intervention clear)** |
| **K11** | 11 / 11 | **8/8** | — | `93m08s` (`5588.1 s`) | 5 | 96 | — | `r009` | Live 8/8 held in `k11_holds.json` before `systemd-oomd` ended driver at `5673.3 s` |

Raw receipts: [`runs/1-fresh60-k01-k11/ledger.jsonl`](runs/1-fresh60-k01-k11/ledger.jsonl), [`k11_holds.json`](runs/1-fresh60-k01-k11/k11_holds.json), [`k11_world_live.json`](runs/1-fresh60-k01-k11/k11_world_live.json).

## Unseen Held-Out Test: Kitchen 54 (`layout=54, style=54, seed=777`)

We then dropped the Fresh60 champion (`main@71defbc`) into held-out **Kitchen 54** with layout/style IDs withheld from the prompt and an **arrival-awake** 4-Opus rolling pool (simulating a robot arriving in a customer's new kitchen and hot-patching edge cases on the fly):

| Visit | Held | Cold 6/8 Split | Total Elapsed | Falls | Invalid Ticks | Revision | Receipt |
|:---:|---:|---:|---:|---:|---:|:---:|:---|
| **Visit 1** | **6/8** | `2m58s` (`177.7 s`) | `1027.3 s` (stopped on inverted hinge) | **0** | **0** | `r001` | [`run1_receipt.json`](runs/2-unknown-k54/run1_receipt.json) |
| **Visit 2** | **8/8** | `2m48s` (`168.0 s`, with Visit 1 fixes) | **`22m51s`** (`1383.6 s`) | 2 | 0 | `r002` | [`run2_receipt.json`](runs/2-unknown-k54/run2_receipt.json) |

During `unknown_k54`, we also fixed the OOM root cause from `K11` by bounding `sim_broker.py` to `MAX_WORKERS=2` with a `6 GiB` `MemAvailable` guard — zero OOMs occurred.

## Repository Layout

```text
bench/kitchen60/
├── README.md                          # This file
├── lessons/                           # 43 distilled script-by-script lesson cards (no legacy code/weights)
│   ├── INDEX.md
│   ├── FAILURES.md
│   ├── RUNTIME_API.md
│   └── scripts/*.md
├── harness/
│   ├── fresh60/                       # 4-Opus rolling pool driver, brokers (sim/dojo/gcp), labtools, blank baseline kit
│   └── unknown_k54/                   # Arrival-awake unseen kitchen driver + memory-guarded sim_broker
└── runs/
    ├── 1-fresh60-k01-k11/             # K01–K11 champion body (16 .py + 2 C + 5.8 MB weights), ledger, K11 holds, git log
    └── 2-unknown-k54/                 # Post-K54 champion body, Visit 1 & Visit 2 receipts, git log
```

> **Note on `gcp_broker.py`:** Account and project identifiers have been replaced with `GCP_ACCOUNT` and `GCP_PROJECT` environment variables before publication.
