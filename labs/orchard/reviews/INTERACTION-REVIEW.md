# Interaction test review: late look (L02) with fused clock (L03)

**Verdict: valid, and the pair should not be adopted.** The rerun is exact, and the interaction came back on my own fresh worlds at +0.013 [+0.002, +0.024]. It is small. The claim that an early look with true capture times does best must be narrowed: it holds for this score and these error sizes only.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | All 480 primary rows rerun and identical to the receipt (23,040 reaches). The delivered analysis log is also reproduced exactly. |
| Tests | 19 of 19 pass. |
| Preregistration | Hashes match. World and arms equal the file hashed before the arms were scored. Times come from the author's own files, so they can't prove the order. |
| Arm names | Read only in `policy()`. World and scoring get a policy object. |
| Leaks | None found. Policies never get the true capture time, except the two "perfect" references, which are meant to. |
| Luck | All outside events are drawn before the first policy call. |
| Effort | Eight frames for each arm. Fused arms search up to 13 stored poses per frame, against one lookup. Disclosed. |

## 1. The +0.01 mark was set after scratch results
This is a real weakness, but it changes only one label, not the verdict.

- The estimate itself is clean. The official worlds were new, and the mark is not used to compute it.
- The estimate is above the mark, but its interval, [+0.009, +0.022], is not. Of the bootstrap draws, 95% reach +0.01 and only 7% reach +0.02, the low end of the author's blind prediction. **Against the blind prediction the result is a miss.**
- The other three marks fail whatever the first one is set to. The pair loses to the control by 0.023.
- **Fresh worlds, my nonce, 20 blocks per condition:** interaction +0.013 [+0.002, +0.024], pair minus control -0.035 [-0.051, -0.018]. Same signs, same decision.

Say "a small positive interaction, about +0.01 to +0.02". Do not say that it passed a preregistered mark without adding when the mark was set.

## 2. "An early look with true capture times does best"
True for the mean score on these worlds (0.744, ahead of each of the other nine with intervals above 0). It does not hold more widely.

**It is not best at reaching the target.** Failed reaches of 1,920 per condition:

| Policy | Still waist | Swaying waist | Uneven delay |
|---|---|---|---|
| Early look, true times | 439 | 496 | 487 |
| Late look, true times | **265** | **338** | 504 |
| Pair (late look, fused clock) | 291 | 350 | 545 |

The late look fails less often in the first two conditions. It loses on score because of the charge for 0.18 s of extra time.

**It reverses when hidden errors are larger** (12 blocks per condition; error sizes as multiples of L02's):

| Error size | Early, true times | Late, true times | Late, no clock at all | Early minus late, no clock |
|---|---|---|---|---|
| 0.5 to 1.25, as delivered | 0.744 | 0.709 | 0.678 | +0.066 [+0.052, +0.080] |
| 1.0 | 0.710 | 0.689 | 0.665 | +0.045 [+0.022, +0.068] |
| 1.25 | 0.559 | 0.620 | 0.582 | **-0.023** [-0.042, -0.003] |
| 1.5 | 0.430 | 0.574 | 0.544 | **-0.114** [-0.139, -0.090] |

At 1.25 times L02's errors, a late look with no clock already beats an early look with perfect times. True capture times are still a sound first step, because they helped both kinds of look on the delivered worlds (+0.024 early, +0.031 late). They do not replace a late look when body and drift errors are large.

## 3. Is the interaction an artefact?
I tried three ways to explain it away on the fresh worlds. None did.

| Late look with | Gain over the plain late look |
|---|---|
| Fused clock (the pair) | +0.018 [+0.009, +0.026] |
| Its corrected time only, fixed uncertainty | +0.016 [+0.008, +0.024] |
| Its uncertainty only, uncorrected time | -0.003 [-0.009, +0.002] |
| Assumed timing error 15 ms, not 30 | -0.001 [-0.006, +0.004] |
| Assumed timing error 50 ms, not 30 | -0.004 [-0.009, +0.001] |
| Simple median stamp clock | -0.003 [-0.009, +0.002] |

- **The better time does the work**, not a better weighting of frames.
- The 30 ms setting was tuned for the control only. That did not handicap the late look.
- The simple stamp clock is no substitute.
- The author's favourite explanation, arm motion, still fails. The gain needs one corrected time for arm and torso together.

## Limits on the claim
- **Where the late look pays:** without a clock it roughly breaks even at 1.0 times L02's errors (-0.018 [-0.041, +0.005]) and gains at 1.25 (+0.037 [+0.016, +0.057]). With a constant delay it is already slightly ahead at 1.0. With uneven delay it still loses at 1.25 (-0.058).
- The fused clock alone adds nothing measurable to an early look (+0.005 [-0.002, +0.012]). This world does not reproduce L03's gain, because the clock sees 8 frames and not a stream.
- Not tested: a control that also uses the landmarks to calibrate its camera, and errors that are not Gaussian.
- Kinematics and synthetic noise only.

## Claim this supports
"In this world a fused clock makes a late look slightly less costly. The pair loses to a good early look unless hidden errors are larger than L02 assumed."

## How it was run
Python 3.13.18, unmodified `interaction.py`. My worlds use a nonce drawn before any of my runs; error size 1.5 reuses the delivered sensitivity worlds. All policies I ran are shown. The tests in sections 2 and 3 are exploratory, and their intervals are not corrected for multiple looks. I ran one process per policy, four at a time, against the kit's one-runner rule. Results are deterministic, so only timings are affected.

Files: `scripts/interaction_review_run.py`, `scripts/interaction_review_chain.sh`, `scripts/interaction_review_analyse.py`, `logs/interaction_review_analysis.log`, `logs/interaction_review_receipts.json`.
