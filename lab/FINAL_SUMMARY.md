# Inheritance Lab — Compact Final Synthesis (Turns 1–3)

**Branch / worktree:** `embody/inheritance-lab` (`/home/wouter/embody-inheritance-lab`)
**Frozen commit chain:**
- `9fa195d`: Turn 1 — 16-regime matrix (`lab/results.json`, `lab/REPORT.md`, `lab/bwrap_verify.json`)
- `c15f77d`: Turn 2 precommitment (`lab/PRECOMMIT_TURN2.md`)
- `e930b56`: Turn 2 — 19-suite adversarial & binary test (`lab/turn2_results.json`, `lab/TURN2_REPORT.md`, `lab/keep_all.py`)
- `c926b0e`: Turn 3 precommitment (`lab/PRECOMMIT_TURN3.md`)
- Turn 3: Matched single-variable removal + `A7_sybil_flood` (`lab/turn3_ablation.json`, `lab/ablation_turn3.py`)

**Substrates (unmodified):** `~/self-primitives/self.py` (98 lines) + `embody.py` (89 lines). **Total inference cost:** $0 (all 6,304 episodes run locally on frozen Opus controllers + algorithmic ablations).

---

## 1. Causal Attribution: Decomposing the `keep_all` Package (Turn 3, 2,880 paired episodes)

In Turn 2, `keep_all` reduced Turn-1 regret by ~75% vs last-write-wins Opus controllers (`1.90 → 0.48`) and achieved `0` invalid acts across all 19 suites — a **package effect** across 4 bundled factors. Removing **one variable at a time** from the identical `keep_all` codebase isolates each factor's exact causal role:

| Variant | Adversarial (`7×12`) Net / `Δ` / `meanR` / `maxR` / `inv` | Turn-1 (`12×12`) Net / `Δ` / `meanR` / `maxR` / `inv` | `A7_sybil_flood` (`1×12`) Net / `Δ` / `meanR` | Exact Causal Role |
|---|---|---|---|---|
| **`full`** (`keep_all`) | 40.54 / +6.35 / 0.13 / 3 / **0** | 33.70 / +3.37 / 0.48 / 6 / **0** | 30.00 / +2.00 / 0.83 | Baseline package |
| **`-no_overwrite`** *(last witness wins)* | 38.62 (**−1.92**) / +4.43 / **0.30** / **7** / 0 | 33.33 (−0.37) / +3.00 / **0.65** / 6 / 0 | 27.00 (**−3.00**) / **−1.00** / **1.33** | Causes −4.4 to −6.8 drops on every multi-source conflict (`A3`, `A6`, `2_multi_bad_last`, `A7`) |
| **`-per_dev_lag`** *(global lag)* | 38.23 (**−2.31**) / +6.20 / 0.15 / 3 / **336** | **34.23 (+0.53)** / +4.10 / 0.45 / 6 / 0 | 30.00 / +2.33 / 0.75 | **100% of mixed-lag invalid acts** (`0 → 336` on `A1_mixed_lag`); small +0.53 lift on uniform-lag worlds (clean bias–variance trade-off) |
| **`-brake`** *(soft 0.25× penalty)* | 40.57 (+0.03) / +6.38 / 0.20 / 4 / 0 | 33.68 (−0.02) / +3.35 / **0.66** / **12** | 30.00 / +2.00 / 0.83 | Protects worst-case tail regret (`maxR` doubles `6 → 12`; `4_control_swap` regret doubles `1.0 → 2.0`) |
| **`-ev_weight`** *(equal 1.0 weight)* | 39.80 (−0.74) / +5.61 / **0.32** / **7** / 0 | 33.70 (+0.00) / +3.37 / 0.48 / 6 / 0 | 30.00 / +2.00 / 0.83 | Solely drives `A6_anon_strong_first` (`36.0 → 33.4`, `R 0.0 → 0.7`); zero effect when accounts have equal length |
| **`+dedup`** *(unique hypothesis)* | 40.54 (+0.00) / +6.35 / 0.13 / 3 / **0** | 33.70 (+0.00) / +3.37 / 0.48 / 6 / **0** | **33.00 (+3.00)** / **+5.00** / 0.83 | Neutralizes repeated-rumor Sybil flood (`30.0 → 33.0`, winning 10/12 seeds) with zero regression anywhere |

### Precommitment Audit (Turn 3, `c926b0e`)
- **F1 (`-no_overwrite`):** **Confirmed directionally, smaller regret delta than predicted** (`meanR +0.17` vs predicted `>= +0.8` because blind's `MAX_LAG=3` tax buffers `WITH − BLIND`, though raw `WITH` fell −4.4 to −6.8 on all multi-source conflict suites).
- **F2 (`-per_dev_lag`):** **Confirmed** (`336` invalid acts on `A1_mixed_lag`, plus an honest `+0.53` uniform-lag pooling trade-off on Turn 1).
- **F3 (`-brake`):** **Confirmed** (`maxR` doubled `6 → 12`, `4_control_swap` regret doubled `1.0 → 2.0`).
- **F4 (`-ev_weight`):** **Confirmed** (isolated cleanly to `A6_anon_strong_first`: `36.0 → 33.4`).
- **F5 (`A7_sybil_flood` breaks `full`):** **Partially falsified.** Five identical inverted echoes outvoted 1 truthful elder on **12/12 seeds** at `t=0` (locking `full` at exactly `30` on every seed, −3.0 below `+dedup`), yet `full` stayed `+2.0` vs blind (not `<= -1.0`) because `hard_brake` killed all 5 echoes simultaneously at `t=2` and restored the surviving `elder`.
- **F6 (`+dedup`):** **Confirmed on net (`+3.0`, `30.0 → 33.0`, 10/12 seeds improved), falsified on `meanR`** (`meanR` stayed `0.83` because 2 seeds where alphabetical tie-breaking still picked the rumor on all 3 devices carried the entire regret).

---

## 2. Three Takeaways for Cultural Inheritance on `self.py` + `embody.py`

1. **Verbatim source-in-prompt transmits epistemic boundaries prose drops:** Even when Opus `source` and `prose` tied `34/34` on the original benchmark, stress testing exposed three hidden fractures in `prose` (`2_spoof_via_account: −5.2`, `6_gen3_compound: 50%` generational amnesia, `5_renamed_lag1: 0.0`) that verbatim-source Opus avoided by lifting `via != 'account'` and recursive `account.received` directly from `self.py`.
2. **Each piece of defensive inheritance has a distinct job — none alone is the whole story:**
   - *Don't overwrite* prevents multi-source & generational amnesia.
   - *Deduplicate identical hypotheses* (`+dedup`) blocks repeated-rumor / Sybil echo chambers.
   - *Per-device empirical lag* prevents mixed-lag overlap catastrophes (`0` vs `336` invalid acts).
   - *Hard contradiction brake* bounds worst-case tail regret (`maxR 6` vs `12`).
   - *Evidence weighting* resolves anonymous order-vs-evidence conflicts.
3. **Rich structural morphisms (`epistemic.py`) are high-reward strictly inside-class (`+1.87` net on Turn 1) and fragile outside-class** (global lag broke on `A1_mixed_lag`, privileged `sig` caused `50%` negative transfer on post-hoc `A5b_disjoint_sig`). Keep the non-overwriting + dedup + per-device-grounded + hard-brake core as the default cognitive substrate, and treat structural morphisms as falsifiable per-device bets rather than global overrides.
