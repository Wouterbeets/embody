# L02 review: last useful look

**Verdict: valid and ready to freeze, nominee C (late look).** The result is reproducible and C beat every baseline variant I tried at the assumed error sizes. It depends on those sizes: with drift and body errors at half the assumed level, C loses.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`d6138e0c...`). 13 of 13 lab tests pass. Kit files match the calibration checksums. |
| Preregistration | Hashes of notes, module and tests match. Notes were saved at 10:14, the discovery file is dated 10:18. |
| Method names | Read only in `policy()`. World and scoring receive a policy object. |
| Leaks | The policy sees plan phase, its own belief and the nominal body. True target and errors are used only for sensing, scoring and test-only oracle switches. |
| Luck | Drawn per tick before any policy call, same for all arms. |
| Effort | Eight frames each. C's start time is the first one coded; the better scratch value (0.55) was not adopted. |
| Mechanism ran | C removes about 5 mm of error before the gate, baseline about 1 mm. In the lab's test, blank frames turn the gain into a loss. |
| Control | H (slowed equally) lost all 36 blocks and is not the nominee. |

## Adversarial tests (scratch seeds, 4 blocks of 48 reaches per regime)

| Condition | Baseline score | C's gain |
|---|---|---|
| As delivered | 0.550 | +0.178 |
| Baseline estimate 0.12 s old instead of 0.4 s | 0.621 | +0.140 |
| Baseline estimate completely fresh | 0.614 | +0.156 |
| Only the endpoint counts, no 3 cm rule | 0.554 | +0.202 |
| Half the frame-noise variance shared across nearby frames | 0.352 | +0.237 |
| Fingertip detected 6 mm off, unknown to the filter | 0.447 | +0.143 |
| Filter believes errors are half / double their real size | 0.535 / 0.538 | +0.153 / +0.170 |
| **Drift and body errors x0.8** | 0.663 | +0.101 |
| **x0.7** | 0.740 | +0.039 |
| **x0.6** | 0.808 | -0.007 |
| **x0.5** | 0.870 | **-0.051** |

- **The 3 cm rule is not what makes C win.** It sets where the timing cliff falls, as the lab says.
- **The baseline was slightly handicapped.** Its estimate is always 0.4 s old when the reach starts. Removing that delay costs C about a fifth of its gain.
- **The error sizes decide the sign.** Break-even is near 0.6 times the assumed errors, where the baseline already succeeds about 80% of the time. The world does not force C to win, but the claim needs this condition attached.

## Limits on the claim
- Say "late looks help when drift and calibration error leave an early-look reach failing often", not "late looks help".
- C and G are not separated, and C is the more fragile to latency.
- The lab ran some jobs in parallel, against the one-runner rule. Results are deterministic, so only timings are affected.

## Pass mark for confirmation (from the preregistration, unchanged)
36 fresh pairs, arm C, all required:
1. Mean paired gain at least +0.05, with the lower end of the 95% block bootstrap above 0.
2. Gain above 0 in each regime.
3. In each regime against base: approach time at most +0.25 s, path ratio at most +0.03, rejected motions at most +2% of reaches, 90th percentile gate error no higher.

Resampling the discovery blocks, C met all of these in every one of 1,500 draws. Confirmation tests new seeds only and cannot test the assumed error sizes.

Scripts: `scripts/adv_L02.py`, `scripts/extra_L02.py`, `scripts/passprob.py`. Output is in `logs/`.
