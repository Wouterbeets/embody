# L12 review: small neural predictors

**Verdict: valid and ready to freeze, nominee E (outcomes plus shared forecast).** About an 88% chance of passing confirmation. Read the result as "E learns more from 1,200 training episodes than this rule does", not as "a learned predictor beats a well-tuned rule". A rule given a long search matches E.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun as four shards and merged, byte-identical (`776a9973...`). 13 of 13 lab tests pass. |
| Preregistration | Hashes match, settings match the code, saved before the run. It discloses the hand development and the world changes. |
| Method names | Only select a policy builder. World and scoring never see them. |
| Leaks | No hidden state reaches a policy. The background cue hints at bumps in the next 3 ticks, by design and for every arm. |
| Luck and splits | Drawn before the first action. Training, tuning and test episodes are separate. |
| Effort | 1,200 training episodes per arm. Hand development was unequal (tested below). |
| Mechanism ran | Yes. Swapping or shuffling the actions destroys the gain. |

## Fresh seeds
72 fresh fits, each scored in all three regimes on 200 unseen episodes.

| | Seen | Held-out load | Spurious background | Mean |
|---|---|---|---|---|
| E minus rule, discovery | +0.044 | +0.077 | +0.056 | +0.059 |
| E minus rule, fresh | +0.045 | +0.126 | **+0.002** (se 0.008) | +0.057 (se 0.005) |
| D minus rule, fresh | +0.042 | +0.118 | +0.000 | +0.054 |

- **The spurious-background gain is not real.** Discovery was lucky there. With an uninformative cue, E and the rule are level.
- **E and D are equal** for practical purposes (+0.004, se 0.002). A freeze of E is not evidence for the shared forecast.
- **Chance of passing: 88%** over 10,000 simulated confirmations. Nearly all the risk is mark 2, because the spurious regime can fall below -0.02 by chance (12%). The guards never failed.

## Does more tuning effort for the rule close the gap?

Partly with modest effort, and fully with a long search. 48 other fresh fits, all trained on the training world only:

| Comparison | Mean | Seen | Held-out | Spurious |
|---|---|---|---|---|
| E against the delivered rule | +0.057 (se 0.008) | +0.049 | +0.124 | -0.002 |
| E against a rule with a developed starting point | +0.034 (se 0.007) | +0.028 | +0.059 | +0.013 |
| Both given a developed starting point | +0.040 (se 0.007) | +0.029 | +0.064 | +0.028 |
| E against four long-search rules | -0.004 to +0.019 | -0.007 to +0.011 | -0.040 to +0.030 | -0.004 to +0.047 |

- *Developed starting point:* the average of 24 ordinary fits on scratch seeds, then the normal 1,200 episodes with a narrower search. It costs the same for both sides.
- *Long search:* one search of about 26,000 episodes, 22 times the budget, with the same nine numbers. All four runs are shown, not the best one.
- **Unequal development explains about 40% of the gain** when only the rule is improved. When both sides get the same treatment, E keeps +0.040, so the lab's comparison is fair enough to stand.
- **The rule's form is not the limit. Its noisy small-budget search is.** The lab reported that ten times the budget did not close the gap, but on only 6 blocks. I did not give E 22 times the data. The lab's figures suggest that it would improve too.
- Adding load-by-lean and cue-by-vibration terms, which the lab said could change its mind, did not help the rule. It did worse on held-out load.

## Other plants (12 fits each, both sides refitted, neither redeveloped)

| Plant | Seen | Held-out | Spurious | Mean |
|---|---|---|---|---|
| Bracing absorbs no bumps | +0.019 | +0.017 | +0.019 | +0.019 (se 0.008) |
| Bumps 30% smaller | -0.030 | +0.120 | -0.054 | +0.012 (se 0.018) |

The gain shrinks to a third or less, and with smaller bumps E loses in two regimes. The lab's change to the world, letting BRACE absorb bumps, does favour the learners.

## Limits on the claim
- Say: "with few training episodes, predicting the outcome of each action transfers to heavier loads better than a rule searched with the same episodes."
- Do not claim protection against misleading cues, a benefit from the shared forecast, or superiority over a thoroughly tuned rule.
- E stumbles more: about 0.05 to 0.10 per episode against almost none for the rule.

## Pass mark for confirmation (from the preregistration, unchanged)
36 fresh pairs, arm E against base, all required:
1. Equal-weight mean effect at least +0.02.
2. No regime mean below -0.02.
3. Fall rate at most 2 points above base in any regime.
4. At most 0.25 extra stumbles per episode in any regime.
5. At least 24 of 36 block wins.

A pass would confirm the comparison at 1,200 episodes only.

Scripts: `scripts/adv_L12.py`, `scripts/equal_L12.py`. Output: `logs/l12_*`.
