# L12 confirmation: small neural predictors

**Confirmed. Arm E (outcomes plus shared forecast) beat the rule by +0.054 on 36 fresh seed blocks, and every pass mark was met. The gain under a spurious background did not repeat.** This confirms the comparison at 1,200 training episodes, on new seeds of the same synthetic world, and nothing more.

Score = progress / 100 if still upright at the end, else 0. 12 blocks of 200 unseen episodes per regime. Brackets are 95% intervals.

## Discovery against confirmation

| Regime | Discovery gain | Confirmation gain | Confirmation W / L / T | Confirmation score, rule to E |
|---|---|---|---|---|
| Seen perturbations | +0.044 [0.032, 0.057] | +0.046 [0.029, 0.065] | 12 / 0 / 0 | 0.713 to 0.759 |
| Held-out load | +0.077 [0.030, 0.125] | +0.124 [0.068, 0.177] | 10 / 2 / 0 | 0.502 to 0.626 |
| Spurious background | +0.056 [0.034, 0.078] | **-0.007 [-0.039, 0.026]** | 6 / 6 / 0 | 0.572 to 0.565 |
| **Mean, equal weights** | +0.059 [0.041, 0.077] | **+0.054 [0.032, 0.076]** | **28 / 8 / 0** | |

## Pass mark, as preregistered

Guard rows show the change per episode against the rule.

| Requirement | Seen | Held-out load | Spurious background | Result |
|---|---|---|---|---|
| Mean gain at least +0.02 | | | | +0.054: met |
| No regime below -0.02 | +0.046 | +0.124 | -0.007 | met |
| Fall rate at most 2 points up | -6.8 | -28.4 | -6.8 | met |
| At most 0.25 extra stumbles | +0.036 | +0.068 | +0.084 | met |
| At least 24 of 36 block wins | | | | 28: met |

E stumbles more than the rule in every regime (0.04 to 0.09 per episode, against almost none). That is within the limit but is a real regression, as in discovery.

## Limits
From the review:
- **The spurious-background gain looked like luck** (+0.002 on the reviewer's fresh seeds). This confirmation agrees: E and the rule are level there. Do not claim protection against misleading cues.
- **E learns more than the rule from the same 1,200 training episodes. It does not beat a thoroughly tuned rule.** A rule searched about 22 times longer (about 26,000 episodes) roughly matches E: E's lead over four such rules was -0.004 to +0.019. E was not given extra data in that test.
- **E and D are equal in practice** (+0.004, standard error 0.002). Confirming E is not evidence for the shared forecast.
- About 40% of the gain came from the learner's more developed starting point when only the rule was improved. With equal development, E kept +0.040.
- The gain falls to a third or less when bracing absorbs no bumps or bumps are 30% smaller.

Say: "with few training episodes, predicting the outcome of each action transfers to heavier loads better than a rule searched with the same episodes."

## How it was run
- Study, preregistration, tests and discovery hashes matched the preregistration and review before the freeze. I read the study code before running it.
- One freeze (2026-12-23 11:39:20 UTC) nominated E, the reviewed arm. It was saved here before confirmation started.
- One confirmation in a separate clean kit copy, 11:39:32 to 11:41:36 UTC. 36 of 36 pairs, no interruption, retry or exclusion. Kit files matched the calibration checksums before and after. `board.py status` reports RECEIVED, which means complete, not accepted.
- `judge.py` was written, and checked on discovery data, before the freeze. Score intervals are 20,000 bootstrap draws over whole seed blocks within each regime. Full output: `judge-output.txt`.
- Python 3.13.18, Linux. I did not rerun the lab tests or discovery; the reviewer did both.
- `freeze.json` and `confirmation.json` contain the nonce. Don't pass them to lab threads.

| File | sha256 |
|---|---|
| studies/L12.py | `8229571092041371d8e436a50b9cd511fcaacadf042c4519c4684697f01cd06e` |
| discovery.json | `776a99735b9291c4c8b5f3d2cc051243993d58197a4c3cd7df4325ded8a1d71c` |
| freeze.json | `40416d602c5a022ebdec03bb6f7059c8434ed80545d5839404bd5461f7374554` |
| confirmation.json | `26ed8d96d7c147e91a5e7204f227ac5490bb39b0e0efc73dcd90427f1d6e0cd7` |
| judge.py | `16e24a6e9e4b92090ca530f3182f75417f68ae7871453f83b02639a782f1fe45` |
