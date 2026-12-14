# Dual-Stack Evo Slot (`# owns: tune` + Warm LLM Repair)

A refittable `self` + `embody` lesson for pairing **continuous bottom-up evolutionary tuning** (`# owns: tune`, `$0/tick`) with **rare top-down LLM structural repair** (`wake_mind` only on schema breaks, dead routes, or control-law rewrites) — with **`+0` kernel LOC**.

## Why This Pattern Wins

Single-layer architectures fail in opposite halves of real worlds:
- **`llm_only`** handles structural incidents well, but wastes wakes and misses continuous drift/shocks (or over-tunes from a single lagged snapshot).
- **`evo_only`** tracks continuous drift and physical perturbations at `$0`, but collapses permanently when a breaking schema change or dead route hits.
- **`dual_stack`** lets the `# owns: tune` resident absorb continuous drift every tick while reserving LLM wakes exclusively for structural repairs.

## Measured Results (Real `embody` + Real `claude-sonnet-5` on Bedrock)

### 1. Lagged Multi-Pool Service ([`bench/evo_slot/`](../../bench/evo_slot/README.md), 3 held-out seeds, 538,849 requests)
| Arm | Normal | Drift | Shock | Route Fault | **Overall** | Misses | LLM Wakes / Spend |
|---|---:|---:|---:|---:|---:|---:|---|
| `llm_only` | 1.000 | 0.863 | 0.474 | 0.774 | **0.762** | 128,266 | 9 / $0.163 |
| `evo_only` | 0.988 | 0.992 | 0.791 | 0.648 | **0.842** | 85,257 | 0 / $0.000 |
| **`dual_stack`** | **0.988** | **0.992** | **0.791** | **0.814** | **0.887** | **60,735 (-53%)** | **4 (-56%) / $0.106** |

### 2. 500 Hz 12-DOF MuJoCo Humanoid ([`bench/robo_evo/`](../../bench/robo_evo/README.md), 2 held-out seeds, 180,000 real-time ticks, no inference pause)
Continuous faults (weak knee, IMU bias, 1.4x payload, ice + shove) for 0–30s, then breaking Firmware v2.0 nested JSON schema at 30s:

| Arm | First 30s (Continuous) | Last 30s (FW v2.0) | **Overall Uptime** | **Total Falls** | Mean `max_x` | Reply `p95 / p99` | Wakes / Spend |
|---|---:|---:|---:|---:|---:|---:|---|
| `llm_only` | 69.96% | 61.95% | **65.96%** | 28 | 44.3 m | 0.18 / 0.28 ms | 2 / $0.071 |
| `evo_only` | **97.50%** | 32.98% *(dead)* | **65.24%** | 29 | 48.2 m | 0.27 / 0.41 ms | 0 / $0.000 |
| **`dual_stack`** | **95.47%** | **84.50%** | **89.99%** | **8 (-71%)** | **82.6 m** | **0.29 / 0.44 ms** | **2 / $0.072** |

## Hard-Won Invariants (Refit Checklist)
1. **Use `# owns: tune` upstream of `# after: tune` — `+0` kernel LOC.** Keep tuning state in a resident JSONL/SHM process, not in the kernel.
2. **Never use binary `last_bet.kept` as an optimizer objective.** Echo `(applied_version, sample_count, numeric_score)` back from the world/consumer so credit attribution is exact under lag.
3. **Lease + clamp + nominal fallback in the consumer.** Reject expired, wrong-version, or non-finite frames locally and fall back to safe nominal parameters.
4. **Enable `free` for high-rate motor traffic.** At 500 Hz, per-act event persistence dropped 27–30% of replies; enabling Embody's `free` guard dropped missing replies to ~0.05% (`p99 = 0.44 ms`).
5. **Never bet only on clock time (`t > @0+250`).** A time-only bet earns 100% keeps while failing the real task; bet on real progress guards or use a body-specific gate.
6. **Keep structural design with the mind.** Let the LLM own morphology, signs, phase order, schema adapters, and safety bounds; hand bounded scalar search to the resident slot.

## Build & Verify Lesson JSON
```sh
python3 lessons/dual_stack_evo/build_lesson.py
```
