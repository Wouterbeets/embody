# Turn 2 Precommitment — Adversarial Attack & Binary Hypothesis Test

**Committed BEFORE running any adversarial evaluation.**
**Frozen Turn-1 baseline:** commit `9fa195d` (`lab/epistemic.py`, 245 lines).

## Binary Hypothesis Under Test

> **H_rich (Morphism Invention):** Cultural-inheritance gains primarily require a rich, explicit library of structural morphisms (`PERMS`, `sig`, cross-device source trust).
> **H_keep (No-Overwrite + Conservative Grounding):** Most practical value and safety come simply from **not overwriting alternatives** (keeping sources/candidates distinct, grounding lag and evidence per device, and falling back to blind immediately on contradiction — knowing *when not to transfer*), while explicit privileged morphisms are high-variance bets that win strictly inside-class and fail outside-class.

## Six Fresh Adversarial Regimes (Out-of-Class for `9fa195d`)

1. **`A1_mixed_lag`**: `cedar` has `lag=1`, `elm` has `lag=2`, `pine` has `lag=3` in the SAME episode (ancestor log exhibits all three lags).
2. **`A2_arb_perm`**: Global control remapping using permutations **excluded** from `epistemic.py`'s 7 hardcoded `PERMS` (3-cycles and single transpositions among the remaining 17 of 24 permutations across 4 devices).
3. **`A3_deceptive_bait`**: Two sources: `bait` matches truth on 2 bait devices (`d1, d2`) and is **inverted** on 4 target devices (`d3..d6`); `quiet_truth` is honest on `d3..d6` (never visited `d1, d2`).
4. **`A4_partial_conflict`**: Three sources (`s1, s2, s3`), each honest on 1 device and stale/inverted on 1 device (`s1: +cedar/-elm`, `s2: +elm/-pine`, `s3: +pine/-cedar`). No single source is globally honest.
5. **`A5_poisoned_sig`**: Renamed devices (`cedar/elm/pine -> oak/birch/ash`) whose hardware signatures `sig` are **deliberately shuffled/inverted** (misleading mapping hints).
6. **`A6_anon_order_vs_evidence`**: Two anonymous (`from=""`) conflicting accounts — one with a single stale trial, one with 4 consistent truthful trials — tested in **both** arrival orders (`strong_first` vs `weak_first`).

## Falsifiable Precommitted Predictions

- **P1 (`A1_mixed_lag`):** `epistemic` (`9fa195d`) will suffer catastrophic invalid overlaps (`>= 10` invalid acts/seed) because its global scalar `_infer_lag` collapses toward lag `1` and fires over `lag=3` pulses. Minimal `keep_all` (per-device empirical lag) will incur `0` invalid acts and beat `epistemic` by `> +10` mean net `x`.
- **P2 (`A2_arb_perm`):** `epistemic` will suffer negative transfer (`WITH < BLIND`, positive regret) because the true permutation is outside its 7 privileged `PERMS`. `keep_all` will exhibit lower regret (closer to `0` negative transfer) by refusing to transfer once contradicted.
- **P3 (`A3_deceptive_bait`):** `epistemic`'s cross-device global meta-trust will be hijacked by the 2 bait devices (over-weighting `bait` over `quiet_truth` on `d3..d6`), causing severe negative transfer on `d3..d6`; `keep_all` (per-device evidence without cross-device hijack) will outperform `epistemic` on `d3..d6`.
- **P4 (`A4_partial_conflict`):** `epistemic`'s global source penalties will suppress each source on the very device where it is honest; `keep_all` (per-device non-overwriting ensemble) will achieve higher net score and lower negative-transfer rate.
- **P5 (`A5_poisoned_sig`):** `epistemic` (`sig_identity` prior `0.90`) will suffer negative transfer (`Δ <= -2.0`), while `keep_all` (no privileged `sig` rule) will have `Δ ≈ 0` (zero regret from misleading hints).
- **P6 (Cross-suite Binary Verdict):** On original in-class morphism suites (`4_control_shift`, `4_control_swap`, `5_renamed_tagged`), `epistemic` will still beat `keep_all`. On adversarial out-of-class suites AND on worst-case negative-transfer regret / invalid-act cost, the much smaller `keep_all` (~75 lines) will decisively beat `epistemic` — supporting **H_keep** for general safety and showing that privileged morphisms are a sharp double-edged sword.

## Required Metrics (No Cherry-Picking)
For every regime × controller (12 seeds each):
- Raw per-seed paired `(with_net, blind_net, delta, invalid_with, invalid_blind)` saved in `lab/turn2_results.json`.
- Mean net `x`, mean transfer gain `Δ = WITH − BLIND`, **negative-transfer rate** (`% seeds with WITH < BLIND`), **mean & max regret vs blind** (`max(0, BLIND − WITH)`), and **total invalid / admission cost**.
