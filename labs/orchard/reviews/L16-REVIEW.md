# L16 review: combining lineages

**Verdict: valid and ready to freeze, with a much narrower claim.** Nominee: D, the learned selector. D reliably beats picking the better parent, which is what the preregistration tests. It is not the best use of the same practice budget: a fixed "grip 40% harder" rule beat it in all three regimes on my fresh bodies. I would not shortlist D for the real simulator on this evidence.

## Pass mark (preregistered)
All of: mean gain at least +0.020 and at least 24 of 36 pairs won; gain above 0 in every regime; worst specialty no more than 0.01 below base in any regime; drops no more than 2 points above base in any regime. D meets all four on discovery (+0.049, +0.030, +0.033; mean +0.038; 36 of 36).

## D against simpler rivals
240 fresh bodies per regime, change against base; brackets are 95% bootstraps over bodies.

| Policy | Compatible | Hidden dependency | Shifting |
|---|---|---|---|
| **D** | +0.042 [.035, .049] | +0.024 [.020, .028] | +0.029 [.024, .034] |
| Test both parents and the merge, no context | +0.039 | +0.020 | +0.023 |
| D with readings from another test case | +0.024 | +0.004 | +0.009 |
| Better parent, grip x1.4, no testing | **+0.065** [.061, .070] | **+0.030** [.024, .035] | **+0.051** [.045, .056] |
| Generalist, 4 settings, same training effort | **+0.102** | +0.027 | **+0.069** |

- **Most of D is "test the merge".** Its lead over that rule is +0.003, +0.004 and +0.006, with intervals at or just above zero. The readings do matter to D's choices, since feeding it the wrong ones costs about 0.02.
- **The grip rule exposes a gap in the world.** Neither parent practises fast and heavy together, so both grip too lightly for a third of the test. The rule cuts drops by about 12 points; D cuts them by 1 to 2. But it lowers the worst specialty by 0.037 in hidden dependency, so it would fail that guard. I took the 1.4 from the lab's own report and did not tune it. Practice cannot reveal the gain: testing the firmer grip first gives +0.041, +0.018 and +0.032, level with D.
- **The generalist** wins clearly in two regimes and ties in the third, but drops 2 to 4 points more loads. The lab's fourth registered disproof is therefore met: if you can still choose how to train, train one body on both tasks.

**What is left for D:** if you already hold two finished specialists and can only practise their own tasks, testing the merge before using it is a small, safe gain. Choosing by situation adds almost nothing.

## Do clean merges backfire?
Yes, in noisy worlds, but less often than the lab's 6 of 10. "Clean" means the parents changed no setting in common; "backfire" means more than 0.01 below the better parent. I raised 700 bodies per world, with twice the lab's test cases, and crossed noise with grip-lag.

| World | Clean merges that backfire | One shared setting | Mean effect of a clean merge |
|---|---|---|---|
| High noise, high lag (hidden dependency) | **46 of 95 (48%)** | 140 of 534 (26%) | -0.010 [-.027, .006] |
| High noise, low lag | **47 of 71 (66%)** | 215 of 488 (44%) | -0.038 [-.059, -.018] |
| Low noise, high lag | 13 of 142 (9%) | 49 of 447 (11%) | +0.078 [.062, .094] |
| Low noise, low lag (compatible) | 14 of 164 (9%) | 62 of 413 (15%) | +0.079 [.063, .093] |

- Sensor noise is the cause. The grip-lag path that gives "hidden dependency" its name is not: at high noise, more lag meant fewer backfires.
- In the lab's own regime, clean merges backfire more often than overlapping ones, but the average loss is not established.
- The suggested pattern, one parent limiting force while the other grips harder, holds at high noise: 27 of 41 backfired, against 19 of 54 for other clean pairs.
- At low noise, clean merges are the better kind.

## Checks

| Check | Result |
|---|---|
| Discovery rerun, four shards merged | byte-identical, sha256 `9720b894...` |
| Lab tests | 10 of 10 pass |
| Files against preregistered checksums | match; the zip and the folder hold the same code |
| Method names | read once, to pick the builder |
| Leaks | none found: policies see practice scores and noisy warm-up readings; drift stays hidden in practice |
| Practice | exactly 96 episodes in every arm, enforced by the code |
| Baseline | follows the kit's card, but is capped at 0.004 to 0.006 above its score by the choice of two parents |

That cap is the main weakness: every arm that may alter settings has room the baseline lacks. The lab discloses it.

## Claim to freeze
"Given two finished specialists, a selector that may also use their merge beats choosing the better parent, without more dropped loads." Nothing about context, or about merging being better than further training.

Scripts and logs: `scripts/l16_adversarial.py` (parts 1 and 2).
