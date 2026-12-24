# L03 review: sensor time

**Verdict: valid and ready to freeze, with a narrower claim.** Nominee G (bounded fused clock). A stronger baseline erases more than half of G's gain, but not all of it. About +0.03 needs the better clock.

## Does a baseline that protects its camera-bias estimate erase the gain?
No. I built the strongest such baseline I could, chose its setting on separate scratch blocks, then ran 40 fresh blocks per regime.

| Policy | Score | Minus the lab's baseline |
|---|---|---|
| Lab's baseline | 0.706 | |
| Lab's rival: no bias learning while the hand moves | 0.737 | +0.030 |
| Mine: trusts the seen palm less the faster the hand moves | 0.746 | +0.040 |
| Baseline handed the true camera bias (ceiling for this route) | 0.752 | +0.045 |
| **G** | **0.774** | **+0.068** |
| Baseline handed the true capture times | 0.776 | +0.069 |

- G beats my baseline by **+0.028**: +0.031 fixed delay, +0.030 jitter, +0.023 drift, with every interval above 0.
- Even with the true bias given to both, G's clock adds +0.032. The rest of the gain is therefore timing: placing the target correctly while the waist sways.
- About 60% of the headline gain (0.040 of 0.068) needs no better clock. **Quote both numbers.**
- Careful bias learning added to G gives +0.073, little more than G alone.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`02cc4070...`). 12 of 12 lab tests pass. Report effects match the JSON. |
| Preregistration | Hashes match. Saved 10:22:21, results 10:27:08, which fits the stated 4 min 33 s run. File times alone cannot prove order. |
| Method names | Select the policy only. World and scoring never receive them. |
| Leaks | None found. Messages carry no capture time, and changing later frames does not change earlier actions. |
| Baseline | Uses the true mean delay and ignores the misleading camera stamp. Its bias learning is weak, as shown above. |
| Effort | G searches up to 13 stored poses per frame, against one lookup. Disclosed. |
| Mechanism ran | G's mean clock error is about 10 ms against 15 ms. Random-sign corrections lose (lab reference). |

## Limits on the claim
- The room for improvement was tuned to about 8 points, using baseline and perfect-clock scores only. The size is a property of this world.
- The lab found G no better than its rival when the waist is still. The claim is for a swaying body.
- Encoders are noise-free and motion between samples is linear, which favours matching clocks.

## Pass mark for confirmation
All required, G against the lab's baseline over 36 fresh pairs:
- mean difference at least +0.03, and at least +0.02 with jitter;
- no regime below -0.02;
- in every regime, wrong closes at most 1 point above the baseline and non-attempts at most 2 points above.

On 100 fresh scratch blocks per regime G gained +0.071. Redrawing 12-block confirmations from them, over 99.9% passed. A pass confirms G against the lab's baseline, not against mine.

Script: `scripts/adv_L03.py`. Output: `logs/adv_L03_tune.txt`, `logs/adv_L03_test.txt`, `logs/adv_L03_power.txt`.
