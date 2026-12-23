# L09 review: failure credit

**Verdict: valid but a negative result. Do not freeze.** I agree with the lab: F scores highest and breaks a guard set in advance. I also found a second harm in F that no guard covers.

## Is the lab right about F?
Yes. The limit was a rise in false blame of at most +0.03 in any regime. F's rise in unrelated preemption was +0.070.

- In counts, F blamed the skill for 84 of 445 non-events, the baseline for 54 of 445. F was over the limit in 9 of 12 blocks.
- The discovery interval is wide, [0.000, +0.131], so I ran 120 fresh scratch blocks. The rise was **+0.064 [+0.048, +0.082]**. It is real.
- A fresh 12-block confirmation would meet the limit about 10% of the time for F and 0.2% for H.
- Retuning would not help. None of the 21 settings of F or of H in the lab's tuning file meets the limit; the lowest worst-regime rises are +0.081 and +0.076.
- The preregistration predicted this breach and said the nomination would then be negative.

**A second harm, not in the report.** With late receipts, F records **26% of real catches as failures**, against 1.2% for the baseline and 2.9% for A (40 scratch blocks). The false-blame guard counts only non-events, so it misses this. F's balanced score hides it.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`f80d0126...`). 17 of 17 lab tests pass. |
| Preregistration | Hashes match. Saved at 10:13:05. The tuning amendment is recorded and leaves limits unchanged. The discovery file carries the same minute, so file times alone cannot prove which came first. |
| Method names | Select a rule in `make_rule` only. |
| Leaks | Rules see only the wire. Truth is used for scoring and follow-up payoffs. |
| Kernel | `Loop` unmodified. Arm A is a wrapper outside it, as required. |
| Effort | 21 settings for every policy, baseline included. |
| Mechanism ran | A's gain vanishes when failures never trigger a reflex (+0.006) or when the hand never closes (+0.004). |

## Adversarial tests (40 scratch blocks per regime)
- **Skill choice removed.** Better credit changes which skill is tried next, so arms do not face identical attempts. With a fixed skill sequence the ranking barely changes: F +0.109 / +0.353 / +0.269, A +0.035 / +0.124 / +0.065. The scores are not an artefact of skill choice.
- **Worlds F was not written for.** When every push is labelled "reflex", F's false blame rises by +0.214 and H's by +0.372. F still beats the baseline on score (+0.059) but falls behind B (+0.072).
- **A is sturdier but not free.** With load arriving up to 5 ticks late in unrelated preemption, A books 5.8% of real catches as misses against 0.8% for the baseline.

## Why not freeze A or C instead
Both meet every limit in discovery, but the runner freezes only the top score. Choosing A now would be a second look at the same data. A repair is for a broken design, and this one is not broken. A could be tested in a new preregistered study, with a guard on real catches booked as misses.

## Pass mark that confirmation would have used
All required: mean effect at least +0.05; no regime below -0.02; at least 27 of 36 pairs won; utility at least -0.01 on average and -0.03 in every regime; false blame up by at most 0.03 in every regime. F already fails the last one.

Script: `scripts/adv_L09.py`. Output is in `logs/log_adv_L09.txt`.
