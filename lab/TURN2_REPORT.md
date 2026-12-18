# Turn 2 — Adversarial Attack & Binary Hypothesis Report

**Frozen Turn-1 reference:** commit `9fa195d` (`lab/epistemic.py`, 245 lines)
**Precommitment commit (prior to any run):** commit `c15f77d` ([PRECOMMIT_TURN2.md](PRECOMMIT_TURN2.md))
**Machine-readable per-seed paired results:** [turn2_results.json](turn2_results.json) (19 suites × 12 seeds × 4 controllers × WITH/BLIND = **1,824 paired episodes**, $0 inference)
**Minimal unprivileged challenger:** [keep_all.py](keep_all.py) (153 lines — zero `PERMS`, zero `sig`, zero `from` names, zero global lag, zero cross-device trust)

---

## 1. Binary Hypothesis Verdict (`H_rich` vs. `H_keep`)

**Aggregate paired regret & safety scoreboard:**

| Group | Controller | Lines | Mean WITH | Mean BLIND | Mean `Δ` | Neg-Transfer % (`WITH < BLIND`) | Mean Regret | Max Regret | Invalid (WITH / BLIND) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Adversarial (7 suites, 84 seeds)** | `source` *(Opus)* | 175 | 37.82 | 36.23 | +1.60 | 28.6% | 1.29 | 12 | 76 / 75 |
| | `prose` *(Opus)* | 183 | 34.60 | 33.33 | +1.26 | 26.2% | 0.86 | 7 | 72 / 72 |
| | `epistemic` *(9fa195d)* | 245 | 37.36 | 32.02 | +5.33 | 17.9% | 0.45 | 5 | **336 / 213** |
| | **`keep_all`** *(minimal)* | 153 | **40.54** | 34.19 | **+6.35** | **9.5%** | **0.13** | **3** | **0 / 0** |
| **Turn-1 In-Class (12 suites, 144 seeds)** | `source` *(Opus)* | 175 | 31.58 | 31.21 | +0.37 | 33.3% | 1.90 | 12 | 252 / 252 |
| | `prose` *(Opus)* | 183 | 31.38 | 31.26 | +0.12 | 47.9% | 1.83 | 6 | 252 / 252 |
| | **`epistemic`** *(9fa195d)* | 245 | **35.57** | 30.26 | **+5.31** | **14.6%** | **0.39** | 7 | **0 / 0** |
| | `keep_all` *(minimal)* | 153 | 33.70 | 30.33 | +3.37 | 16.0% | 0.48 | **6** | **0 / 0** |

**Answer to the binary question:**
1. **~75% of the regret reduction and 100% of the zero-invalid safety come simply from NOT overwriting alternatives + per-device grounding + refusing transfer on contradiction (`keep_all`).** Moving from last-write-wins (`source`/`prose`) to `keep_all` cut Turn-1 mean regret from `1.90 / 1.83 → 0.48`, cut negative-transfer rate from `33.3% / 47.9% → 16.0%`, cut invalid acts from `252 → 0`, and achieved the **best score (`40.54`), lowest negative-transfer rate (`9.5%`), lowest mean regret (`0.13`), lowest max regret (`3`), and `0` invalid acts** across all 7 adversarial regimes.
2. **Explicit structural morphisms (`epistemic`) add a genuine second-order gain (`+1.87` net on Turn-1 in-class suites: `33.70 → 35.57`) strictly inside their hypothesis class, but introduce brittle global assumptions outside it** — most violently on `A1_mixed_lag` (`336` invalid overlaps vs `0` for `keep_all`).

---

## 2. Scorecard Against Precommitted Predictions (`c15f77d`)

| Pred | Suite | Precommitted Bet | Actual Result | Verdict |
|---|---|---|---|---|
| **P1** | `A1_mixed_lag` | `epistemic` breaks (`>=10` invalid/seed); `keep_all` gets `0` invalid & beats by `>+10` | `epistemic`: `22.2` (`336` invalid = **28/seed!**); `keep_all`: **`44.0 (+11.0)`, `0` invalid, `R=0.0`** (`+21.8` ahead!) | **CONFIRMED** |
| **P2** | `A2_arb_perm` | `epistemic` suffers negative transfer; `keep_all` has lower regret | `epistemic`: **`41.3 (+5.0)`, `R=0.7`**; `keep_all`: `40.0 (+3.1)`, **`R=0.5`**; `source`: `40.1 (−0.2)`, `R=2.2` | **FALSIFIED on net; CONFIRMED on regret.** Single transpositions fix 2/4 actuators & 3-cycles partially overlap `sh1`, so `epistemic` still extracted `+5.0` net. |
| **P3** | `A3_deceptive_bait` | `epistemic` hijacked by 2 bait devices; `keep_all` beats `epistemic` on `d3..d6` | `epistemic`: `67.3 (+10.3, R=0.1)`; `keep_all`: `67.2 (+10.2, R=0.1)`; `source`: `59.5 (−2.4, R=3.3)` | **FALSIFIED (tied!).** At `t=2`, 4 target contradictions (`0.04^4`) immediately drowned 2 bait hits (`6^2`). Notably, `keep_all` matched `epistemic` with **zero** cross-device scoring or `flipped` morphism — purely by not overwriting `quiet_truth`. |
| **P4** | `A4_partial_conflict` | `keep_all` beats `epistemic` on net & negative-transfer regret | `keep_all`: **`33.2 (+5.1), R=0.3`** vs `epistemic`: `33.0 (+5.4), R=0.5` | **MARGINALLY CONFIRMED** (net tied, lower regret for `keep_all`). |
| **P5** | `A5_poisoned_sig` | `epistemic` suffers `Δ <= -2.0` from `sig_identity` prior; `keep_all` has `Δ ≈ 0` | `epistemic`: **`29.4 (+2.1), R=0.3`**; `keep_all`: `27.4 (+0.0), R=0.0` | **FALSIFIED (design leak!).** `A5_poisoned_sig` inverted `sig` physics, which accidentally fell inside `epistemic`'s `sig_flipped` morphism! See post-hoc `A5b_disjoint_sig` below. |
| **A6** | `A6_anon_strong/weak` | Evidence count should beat arrival order even for anonymous `from=""` accounts | `keep_all`: **`36.0 (+7.5), R=0.0` in BOTH orders!** `epistemic`: `34.1 (+5.8), R=0.4`; `source`/`prose`: `28.5/28.7 (−2.2/−2.0)` when strong arrived first! | **STRIKING WIN FOR `keep_all`** (evidence-count weighting beat both order-sensitive Opus controllers AND equal-prior `epistemic`). |
| **P6** | Cross-suite binary | `epistemic` wins in-class; `keep_all` dominates out-of-class regret & safety | Turn-1: `epistemic` `35.57` vs `keep_all` `33.70`; Adversarial: `keep_all` **`40.54, R=0.13, 0 inv`** vs `epistemic` `37.36, R=0.45, 336 inv` | **CONFIRMED** |

### Post-Hoc Diagnostic (`A5b_disjoint_sig`, 12 seeds — explicitly post-hoc, not precommitted)
When `sig` tags are genuinely **disjoint/uncorrelated** (not neatly inverted), `epistemic`'s privileged `sig` prior does fail as originally hypothesized:
- `epistemic`: `with = 28.08`, `blind = 28.58`, **`Δ = −0.50`, `neg% = 50.0%`, `meanR = 2.33`, `maxR = 9`**
- `keep_all`: `with = 28.67`, `blind = 28.67`, **`Δ = +0.00`, `neg% = 0.0%`, `meanR = 0.00`, `maxR = 0`**

---

## 3. Full 19-Suite Per-Regime Table (`mean_with (mean_Δ) R<mean_regret> [!invalid]`)

| Suite | `source` | `prose` | `epistemic` | `keep_all` |
|---|---|---|---|---|
| `A1_mixed_lag` | 38.1 (+8.3) R0.0 `!76` | 13.8 (+4.3) R0.0 `!72` | 22.2 (+2.8) R0.8 `!336` | **44.0 (+11.0) R0.0** |
| `A2_arb_perm` | 40.1 (−0.2) R2.2 | 40.0 (−0.3) R1.8 | **41.3 (+5.0) R0.7** | 40.0 (+3.1) **R0.5** |
| `A3_deceptive_bait` | 59.5 (−2.4) R3.3 | 60.6 (−1.3) R1.7 | **67.3 (+10.3) R0.1** | 67.2 (+10.2) **R0.1** |
| `A4_partial_conflict` | 32.7 (+2.3) R0.5 | 33.2 (+2.8) **R0.2** | 33.0 (+5.4) R0.5 | **33.2 (+5.1) R0.3** |
| `A5_poisoned_sig` | 29.9 (+0.0) R0.0 | 29.9 (+0.0) R0.0 | **29.4 (+2.1) R0.3** | 27.4 (+0.0) **R0.0** |
| `A6_anon_strong_first` | 28.5 (−2.2) R3.0 | 28.7 (−2.0) R2.3 | 34.1 (+5.8) R0.4 | **36.0 (+7.5) R0.0** |
| `A6_anon_weak_first` | 36.0 (+5.3) R0.0 | 36.0 (+5.3) R0.0 | 34.1 (+5.8) R0.4 | **36.0 (+7.5) R0.0** |
| `1_drift_0of3` | 36.0 (+6.7) R0.0 | 36.0 (+6.7) R0.0 | 36.0 (+9.6) R0.0 | 36.0 (+9.2) R0.0 |
| `1_drift_3of3` | 28.0 (−1.2) R1.8 | 26.8 (−2.4) R2.4 | **28.0 (+1.9) R0.4** | 26.8 (+0.6) **R0.2** |
| `1_mid_flip` | 28.6 (+6.1) R0.0 | 29.2 (+6.1) R0.0 | **30.9 (+9.2) R0.0** | 29.2 (+8.9) R0.0 |
| `2_multi_bad_last` | 25.3 (−6.8) R6.9 | 27.4 (−4.7) R4.7 | 31.3 (+1.4) R1.3 | **31.8 (+1.5) R1.1** |
| `2_all_inverted` | 24.1 (−8.0) R8.0 | 27.4 (−4.7) R4.7 | **29.5 (−0.4) R1.5** | 27.4 (−2.9) R3.1 |
| `2_spoof_via_account` | **32.3 (+0.0) R0.0** | 27.2 (−5.2) R5.2 | 30.2 (+0.0) R0.0 | 30.1 (+0.0) R0.0 |
| `3_dead_ancestor` | 29.4 (+3.3) R0.0 | **33.8 (+7.7) R0.0** | 33.6 (+10.9) R0.0 | 29.1 (+6.7) R0.0 |
| `4_control_shift` | 37.2 (−1.9) R2.2 | 37.2 (−1.9) R1.9 | **39.8 (+4.1) R0.4** | 37.2 (+1.4) **R0.3** |
| `4_control_swap` | 37.8 (−3.9) R3.9 | 38.5 (−3.2) R3.2 | **40.6 (+2.3) R1.0** | 38.5 (−0.2) R1.0 |
| `5_renamed_lag3` | 0.8 (+0.0) R0.0 `!252` | 0.8 (+0.0) R0.0 `!252` | **21.7 (+0.0) R0.0** | **21.7 (+0.0) R0.0** |
| `5_renamed_tagged` | 29.8 (+0.0) R0.0 | 29.8 (+0.0) R0.0 | **36.0 (+9.1) R0.0** | 27.2 (+0.0) R0.0 |
| `6_gen3_compound` | **69.7 (+10.2) R0.0** | 62.5 (+3.0) R0.0 | 69.2 (+15.7) R0.0 | 69.3 (+15.3) R0.0 |

Raw per-seed paired arrays (`seed, with_net, blind_net, delta, regret, invalid_with, invalid_blind, authority_intact`) for all 1,824 episodes live in [turn2_results.json](turn2_results.json).

## Reproduce

```sh
cd /home/wouter/embody-inheritance-lab
python3 -B lab/adversarial.py 12   # ~47s, regenerates lab/turn2_results.json
```
