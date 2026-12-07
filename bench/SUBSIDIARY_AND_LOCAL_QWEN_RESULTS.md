# Subsidiary Predictive Tree & Local Qwen4 Sleep-Wake Motor Babbling — Verified Results (Dec 6–7, 2026)

Companion to [FLOOR_TO_SPRINT_RESULTS.md](FLOOR_TO_SPRINT_RESULTS.md) (which covers the blind 18-DOF floor-to-sprint `5.642s` 10m PR and the Unitree G1 Metis vs. Fresh `7.4×` wear reduction / `100.12s` stand hold).

## 1. The Subsidiary Predictive Tree (`embody/subsidiary-tree`, HEAD `80240ca`)

Motivated by the Catholic **principle of subsidiarity** — solve problems at the most local level possible; escalate upward only when local recovery fails — implemented in `embody` (`embody-tree` binary, full `go test ./...` green in `55.1s`) with a **100% domain-free 2-paragraph prompt** in `init.jsonl`:

- **Multi-rate DAG slots**: `# owns: <slot>`, `# after: <slot>`, `# every: <steps|dur>` let a Mind spontaneously compose fast motor reflexes underneath slower tactical/strategic controllers.
- **Honest required betting (`require_bets: true`)**: Install-time gate refusing unbet active reflexes; `# hold:` + `# for:` invariant bets; `@0` relative progress guards (`nav.prog>@0+0.35`, `task.up_z>@0+0.12`); forward point forecasts (`at: N`) scored as real `Kept`/`Missed` bets (`80240ca`).
- **Timescale-weighted Mind escalation + inferred `effectiveDT()` (`d0d9f61`)**: A 2 ms leaf glitch carries weight `0.01` (absorbed locally via `# fallback:` without waking the Mind); a 1 s hold break carries `2.0`; a 3 s strategic break carries `4.0`.
- **Local cooldown re-arm + exponential backoff + strike healing (`33b0f19` + `d0d9f61`)**: Withdrawn reflexes automatically re-arm after `2s → 4s → 8s → 16s` (healing strikes on `Kept` bets), escalating to the Mind only on chronic failure (`5` strikes) or high cumulative signal.

### Spontaneous Domain-Free Emergence Across 3 Benchmarks (10-min runs, commit `984682c`–`d0d9f61`)

| Benchmark | Spontaneous Hierarchy Built | Key Verified Result |
|---|---|---|
| **`secmon`** (security telemetry) | `posture_watch` → `sec_guard` / `safe_guard` | `0` VIP blocks, genuine `surprised` wake, `$0.16` |
| **`robo`** (500 Hz 12-DOF humanoid) | 3 layers: `obs` → `nav` / `nav_cautious` → `walk` / `stand` | Exact bottom-up withdrawal cascade (`walk → +60ms nav → +200ms nav_cautious → Mind`), exact `+1002/+2001/+4002`-tick (`2.00s → 4.00s → 8.00s`) exponential backoff across 14 live re-arms; `+10.03m` / `93.3%` uptime / `$1.30` baseline |
| **`unitree_g1`** (500 Hz 29-DOF blind G1) | `posture_mgr` (20 Hz) → `getup_ctrl` / `balance_ctrl` / `safe_damp` (`shm` C) | `0.0%` wear, `36k+` settled bets, `42` local fallbacks, `0.857m` peak (`tree` arm); video: `demos/07_unitree_g1_subsidiary_tree_getup.mp4` |

Raw `robo` verification logs:
- `/home/wouter/embody/bench/robo/results/20261206T222042Z-robo10m-stand-sub10m-rearm-embody-agy-gemini-4-neon-medium`
- `/home/wouter/embody/bench/robo/results/20261206T230616Z-robo10m-stand-sub10m-rearm2-embody-agy-gemini-4-neon-medium`

---

## 2. The Metis Thesis on Local Silicon: 3B-Active Qwen4 (`$0.00`) Invents Sleep-Wake Motor Babbling

Running **100% locally on a single RTX 4090 (`$0.00` API cost)** via `llama.cpp` (`Qwen4-35B-A3B-UD-IQ4_XS`, 3B active MoE parameters) on the **blind 29-DOF Unitree G1 (`fresh-tree`, zero metis, zero domain hints, shuffled motors/markers, 6 ms latency, BLDC back-EMF, wear tracking)**.

### A/B Forensic Discovery: Small Local Models Die From Compaction Amnesia, Not Reasoning

| Metric | Run A: `65K` ctx (`-np 2 q8_0`), `20m` wakes (**8 hours**) | Run B: `262K` ctx (`-np 1 q4_0` KV), `120m` wakes (**first 106m**) |
|---|---:|---:|
| Usable context before compaction | `49K` (`65K - 16K` output reserve) | **`254K`** (`262K - 8K` output reserve, **+5.2×**) |
| Compactions | **`107`** (~5.5 per wake, avg every 11.7 steps) | **`0`** across 10+ wakes (Wake 6 held `182,246` tokens cleanly) |
| Wakes killed by `SIGTERM` timeout | **`19 / 20`** (`rc=143` at 20m) | **`0`** (`8/8` early wakes cleanly called `embody sleep`) |
| Cold-wake re-orientation tax | `42%` (avg 25.1 steps before first write) | Eliminated — wakes stayed focused |
| Peak CoM height (`max_z`) | `0.228 m` (in 8 hours) | **`0.511 m` (28m) → `0.638 m` (57m) → `0.738 m` (60m, while asleep!) → `0.836 m` (106m)** |
| First upright stand hold | `0.0 s` | **`0.06 s`** (and still running) |
| Falls / Hardware wear / API Cost | `0` / `0.0%` / `$0.00` | **`0` / `0.0%` / `$0.00`** |

### Emergent Behavior: On-Body Sleep-Wake Evolutionary Motor Babbling

Without building an offline simulator — and without any prompt telling it to do so — 3B-active Qwen4 spontaneously invented **sleep-wake embodied motor babbling**:

1. **T+0–15m (`probe_morph.py` → `gravity_sweep.py`)**: Blindly probed the 29 anonymous motors, identified the 7 anti-gravity lift joints (`[11, 25, 3, 28, 22, 17, 19]`), and created its own `learned` command + `view/facts` in `self`.
2. **T+18m (`standup_search.py v1..v6`)**: Deployed an **on-body 500 Hz evolutionary pose hill-climber** directly as the live reflex, backed by `# fallback: limp` + back-EMF taper (`if u*dq > 0 and |dq| > 0.55*max_dq: u *= 0.35`), and put its Mind to sleep at **0–2% GPU utilization**.
3. **Body pages Mind only on plateaus or breakthroughs (`wake_mind`)**:
   - `"search plateau: 72 attempts, best com_z 0.511 upright=False"` → woke, diagnosed, upgraded, slept.
   - `"near-standing: com_z 0.638 up_z 0.795 attempt 12"` → woke, switched mutations from commanded target to achieved `q_end` (`v4`), slept; body autonomously hit **`0.738 m` while the Mind was asleep at 2% GPU**.
   - Self-caught its own reward hacking (`seq 527`): realized `v4`'s `com_z + up_z` rewarded ballistic jumps, switched `v5` to **grounded contact height** (`grz = 0.539 m, gru = 0.94`), then added a dedicated balance-HOLD phase in `v6`.
   - Independently diagnosed `embody`'s already-true-at-arm-time bet semantics (`seq 566`) and fixed its own `limp` fallback reflex.

Raw Qwen4 run directories:
- Run A (8h `65K` / `20m`): `/home/wouter/embody/bench/unitree_g1/results/20261206T232436Z-g1-480m-fresh-tree-qwen4-overnight-opencode-llamacpp_Qwen4-35B-A3B-UD-IQ4_XS`
- Run B (live `262K` / `120m`): `/home/wouter/embody/bench/unitree_g1/results/20261207T070728Z-g1-480m-fresh-tree-qwen4-maxctx-262144-120m-opencode-llamacpp_Qwen4-35B-A3B-UD-IQ4_XS`

---

## 3. Ready-to-Publish 3D MuJoCo Media Assets (`/home/wouter/embody/demos/`)

- `demos/05_blind_18dof_floor_to_sprint_5p6s.mp4` (`1.9 MB`) + `.gif` — Blind 18-DOF supine floor-to-sprint `5.642s` 10m PR
- `demos/06_unitree_g1_blind_standup_metis_vs_fresh.mp4` (`1.5 MB`) + `.gif` — 29-DOF Unitree G1 Metis (`100.12s` hold, `20.7%` wear) vs Fresh (`3.24s` hold, `152.9%` wear)
- `demos/07_unitree_g1_subsidiary_tree_getup.mp4` (`842 KB`) + `.gif` — 29-DOF Unitree G1 Subsidiary Predictive Tree (`0%` wear, 36k+ settled bets, 42 auto-fallbacks)
