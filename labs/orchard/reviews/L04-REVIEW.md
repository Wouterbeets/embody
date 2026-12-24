# L04 review: hand servo

**Verdict: valid and ready to freeze, with a narrow claim.** Nominee F (outlier gate). F helps a hand whose camera error is unknown. A baseline that has learned its camera over earlier reaches does as well. Confirmation has roughly a 60% chance, because one guard sits close to its limit.

## Does learning the camera error over many reaches erase the gain?
Yes, almost entirely. The lab redraws the camera error on every 3-second reach, so nothing can be learned. I kept one camera for each block of 24 reaches and gave the baseline a memory: it fits one camera error from past reaches only, using F's gate and no true values (24 fresh blocks per regime).

| Mean over regimes | F minus baseline | Learned camera minus baseline | F minus learned camera |
|---|---|---|---|
| New camera every reach (lab's world) | +0.076 | -0.015 | +0.091 |
| Same camera for 24 reaches | +0.088 | +0.086 | **+0.002** |
| Same camera, joint offsets and fingertip bend | +0.078 | +0.095 | **-0.017** |

- With a large camera error, F leads for the first 4 reaches (0.695 against 0.609). The learned camera is level or ahead from about reach 5.
- With only the camera fixed, using both adds +0.011 over the learned camera. With the body fixed too, it does not help (-0.011).
- My calibration was not tuned, so a better one might do more.

**Claim this supports:** "Until the camera is calibrated, or just after it is knocked, trust the gated gap between seen hand and seen target." It does not support "sight of the hand beats joint estimates" for a robot that remembers.

## Other findings
- **The camera gain is close to arithmetic**, as the lab says. Without that regime F averages about +0.017.
- **The gate depends on the other hand being far away.** With it about 6 cm from the working palm, F still gains +0.063 on average, but the gate adds only about +0.016 over no gate. Under occlusion F then loses slightly (-0.015) and breaks the guard on moves away from the target (+0.041).
- **The close guard.** Under occlusion, F's rise in moves away from the target was +0.019 in discovery against a limit of +0.02. On 120 fresh blocks it was +0.021, so I fixed a rule and ran 480 more: **+0.015 [+0.012, +0.019]**. The true rise is probably just inside the limit.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`ef6867b1...`). 12 of 12 lab tests pass. Report effects match the JSON. |
| Preregistration | Hashes match. Saved 10:33:46, results 10:35:50, which fits a run of about 2 minutes. File times alone cannot prove order. |
| Method names | Read only by `make_policy`. |
| Leaks | None found. Policies get encoders, late pictures and a noisy touch bit. |
| Baseline | Five settings in each tuning round, like the arms. It received F's target gate, which raised it from 0.519 to 0.555. |
| Late tuning | One change helped F and hurt C, on scratch seeds, before preregistration. Disclosed. My fresh blocks give the same F gain (+0.076). |
| Mechanism ran | Yes. A correction borrowed from another reach scores below the baseline (lab control). |
| Controls | A and E cannot be nominated, and neither ranked first. |

## Pass mark for confirmation
All required, F against the baseline over 36 fresh pairs:
- mean difference at least +0.03, and no regime below -0.02;
- in every regime: lost episodes at most 2 points up; moves away from the target, as a share of moves, at most +0.02; no-motion episodes at most 1 point up; mean error in wrong-hand episodes at most 2 mm up.

The gain itself is safe. The occlusion guard alone passes 65% of redrawn 12-block draws from the 480 blocks. If it fails, the result is a rejection under the lab's own rule. It must not be redrawn.

Scripts: `scripts/adv_L04.py`, `scripts/guard_L04.py`. Output: `logs/adv_L04_memory.txt`, `logs/adv_L04_near.txt`, `logs/adv_L04_power.txt`, `logs/guard_L04.txt`.
