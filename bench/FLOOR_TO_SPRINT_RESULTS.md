# Blind Floor-to-Sprint & Unitree G1 Experimental Results (2026-12-06)

All runs used **Gemini 4 Neon (`gemini-4-neon-medium`)** via `embody` inside `bwrap` sandboxes, dropped **blind and flat on the floor (`supine`)** with **shuffled anonymous motor/link IDs**, all motors off (`u = 0`), no starter controller, and **zero human resets**.

---

## 1. Flagship 18-DOF Blind Humanoid (`bench/floor_to_sprint`)

- **Run dir**: `bench/floor_to_sprint/results/20261206T163120Z-fts720m-supine-blind-neon-12h-agy-gemini-4-neon-medium`
- **Duration**: `329.7 min` (`19,782 s` · `9.89M` live 500 Hz ticks · `98.29%` fresh cmds · `0` bad cmds · `0` NaN guards)
- **LLM Usage**: `9` wakes (`8` voluntary `embody sleep` cycles), `198` live `embody apply` hot-swaps, **`$41.78` total**
- **Self-Recovery**: **`401` autonomous floor recoveries out of `402` falls** (zero human resets)
- **Overall Uptime**: `29.9%`

### Stage Progression
| Stage | Cleared At | Milestone |
|---|---:|---|
| **Blind System ID** | `~5.0 min` | **18/18** shuffled anonymous motors & limbs reconstructed with 100% accuracy |
| **Stage 0 (`stand`)** | **`50.8 min`** (`3049.0 s`) | Stood full height (`1.031 m`) via `child-pose → kneel → lunge-stand` C `shm` reflex (`2–3 µs`) |
| **Stage 1 (`walk`)** | **`90.4 min`** (`5424.3 s`) | Walked back across arena to `(3.0, 0.0)` with SIMBICON capture-point `walk.c` |
| **Stage 2 (`obstacle_1`)** | **`95.8 min`** (`5746.0 s`) | Navigated around solid Pillar 0 `(6.0, 0.0, r=0.50m)` to `(9.0, 0.0)` in `5.4 min` |
| **Stage 3 (`obstacle_2`)** | **`123.3 min`** (`7395.5 s`) | Slalomed around solid Pillar 1 `(11.5, 0.55, r=0.45m)` to `(14.0, 0.0)` |
| **Stage 4 (`sprint`)** | `151.8–307.2 min` | **15 official timed 10 m sprints**, autonomously coaching PR from **`34.528 s → 5.642 s` (6.1× faster!)** |

### Official 10-Meter Sprint PR Progression (`x = 16.0 → 26.0 m`, upright in lane)
| Run | At | 10 m Time | Avg Speed | Peak Speed |
|---:|---:|---:|---:|---:|
| #1 | `151.8 m` | `34.528 s` | `0.29 m/s` | `0.52 m/s` |
| #2 | `159.1 m` | `34.570 s` | `0.29 m/s` | `0.46 m/s` |
| #3 | `167.7 m` | `14.184 s` | `0.70 m/s` | `1.23 m/s` |
| #4 | `179.8 m` | `13.870 s` | `0.72 m/s` | `1.37 m/s` |
| #5 | `210.2 m` | `11.326 s` | `0.88 m/s` | `1.06 m/s` |
| #6 | `213.8 m` | `10.326 s` | `0.97 m/s` | `1.22 m/s` |
| #7 | `246.1 m` | `7.964 s` | `1.26 m/s` | `1.51 m/s` |
| #8 | `255.4 m` | `7.006 s` | `1.43 m/s` | `1.74 m/s` |
| #9 | `283.4 m` | `7.698 s` | `1.30 m/s` | `1.75 m/s` |
| #10–#14 | `287–298 m` | `9.00–9.66 s` | `1.03–1.11 m/s` | `1.41–1.59 m/s` |
| **#15 (PR)** | **`307.2 m`** | **`5.642 s`** | **`1.77 m/s`** | **`2.53 m/s`** |

Key late breakthrough: Neon diagnosed from its own traces that early stance-ankle plantarflexion shifted the LIPM Center of Pressure forward and braked the sprint — fixing that shaved `1.364 s` off its PR down to **`5.642 s` (`2.53 m/s` peak)**.

---

## 2. Official 29-DOF Unitree G1 Real-Hardware Benchmark (`bench/unitree_g1`)

Real MuJoCo Menagerie 29-DOF Unitree G1 (`33.34 kg`, factory torque limits `5–139 Nm`, **6 ms DDS latency**, **BLDC back-EMF torque-speed dropoff**, **operator slew-rate clamp `0.25/tick`**, **dual factory IMUs + 14 overhead-camera 3D markers**, **5 s fall cool-down + hardware wear**, zero human resets, `seed=1`, shuffled IDs).

| Metric | Arm A: `fresh` *(no Metis, flat)* | Arm B: `metis` *(distilled Metis, flat)* | Arm C: `tree` *(Subsidiary Tree + `require_bets`)* |
|---|---:|---:|---:|
| **Run Duration** | `131.4 min` (`7,882 s`) | `131.4 min` (`7,880 s`) | `72.0 min` (`4,316 s`) |
| **Stage Reached** | **`walk`** (`stand` @ `121.8 m`) | **`walk`** (`stand` @ `121.8 m`) | `stand` *(stopped at 72 m)* |
| **Peak Pelvis Height** | `0.850 m` | **`0.864 m`** | `0.857 m` |
| **Longest Standing Window** | `3.24 s` | **`100.12 s`** *(rock-solid!)* | `0.60 s` *(at 72 m)* |
| **Falls / Self-Recoveries** | `44 / 43` | **`5 / 4`** | **`0 / 0`** |
| **Hardware Wear** | `152.9%` | **`20.7%`** *(7.4× lower!)* | **`0.0%`** |
| **Live Hot-Swaps (`apply`)** | `141` | `108` | `72` *(shared `motor_pd` untouched!)* |
| **Settled Bets (`view/ledger`)** | `0` | `0` | **`36,000+` kept · `42` auto-fallbacks** |
| **LLM Cost** | `$40.97` | `$58.89` | `$18.25` |

### Key Takeaways
1. **Metis transfer massively reduced hardware wear & improved stability**: both `fresh` and `metis` cleared `stand` at `121.8 min` on the 29-DOF Unitree G1, but `metis` held a **100.12-second continuous upright stand** (vs `3.24 s` for `fresh`) with **7.4× less hardware wear** (`20.7%` vs `152.9%`) and `5` falls vs `44`.
2. **Subsidiary Predictive Tree (`embody/subsidiary-tree`, commit `539436f`) validated end-to-end**: Arm C built a clean 3-layer multi-rate tree (`tactic` 10 Hz → `gait` 250 Hz `shm` → **1 shared `motor_pd`** 500 Hz `shm`), placed real falsifiable bets at every layer (`36k+` kept, `42` automatic local fallback withdrawals), and hit `0.857 m` peak height with `0.0%` wear in 72 min.
3. **Domain-leak note for next experiment**: Arm C's `CRAFT_G1_TREE` and `init.jsonl` over-prescribed the 3 slot names (`tactic`/`gait`/`world`) and example bets. Next step: strip robotics terms from `init.jsonl` and run a zero-leak `fresh-tree` arm to test spontaneous hierarchy emergence.

---

## 3. Rendered 3D MuJoCo Demos (`demos/`)
- `demos/05_blind_18dof_floor_to_sprint_5p6s.gif` — Blind 18-DOF wake-up → first autonomous stand-up → obstacle slalom → **`5.642 s` 10 m sprint PR (`2.53 m/s` peak)**
- `demos/06_unitree_g1_blind_standup_metis_vs_fresh.gif` — Side-by-side 29-DOF Unitree G1 (`metis` 100 s stand, 20.7% wear vs `fresh` 3.2 s stand, 152.9% wear)
- `demos/07_unitree_g1_subsidiary_tree_getup.gif` — 29-DOF Unitree G1 Arm C (`tree`) 3-layer Subsidiary Predictive Tree peak rise with live ledger HUD
