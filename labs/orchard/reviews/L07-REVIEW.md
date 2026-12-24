# L07 review: saved stumble

**Verdict: valid and ready to freeze, nominee C (soft spatial risk).** The effect is real and reproducible but small, about +0.02 on a 0 to 1 scale. It roughly halves when no equal-length route exists.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`0db857f2...`). 13 of 13 lab tests pass. |
| Preregistration | Hashes of notes and study match. Saved at 10:19:31, the discovery file is dated 10:20. It lists the scratch results already seen. |
| Method names | Read only in `evaluate()` to pick the policy class. |
| Leaks | Policies get the floor plan, their own steps and noisy contact reports. No objects, kinds, regime or future draws. |
| Luck | Drawn before a policy exists, indexed by trip, attempt and cell. |
| Effort | 15 or 16 settings each for the baseline and B to H. All arms share the same failure rule. |
| Mechanism ran | Filing saves under random cells removes most of the gain. |
| Guards | C meets all of them in every regime. |

## A bias the lab did not report
Objects are placed on "nominal routes", and those routes use **the baseline's own tie-break**. When two routes are equally long, objects land on the one the baseline takes. That could have handed C its gain, so I tested it.

## Adversarial tests (scratch seeds, 14 blocks per regime; last row 24)

| World | C's gain | Placebo's gain |
|---|---|---|
| As delivered | +0.018 [0.015, 0.020] | +0.004 |
| Objects on any equally short route | +0.017 [0.015, 0.020] | +0.006 |
| Objects on any free cell | +0.010 [0.007, 0.012] | +0.002 |
| Every trip has one shortest route, alternatives cost at least 2 steps | +0.007 [0.004, 0.009] | +0.002 |
| Same, repeated on 24 other blocks | +0.009 [0.007, 0.011] | +0.001 |

- **The placement bias does not explain the result.**
- **The lab's biggest doubt is half right.** Without equal-length routes C still beats its placebo, by +0.008 [0.006, 0.010], but both gains fall below the lab's own +0.010 mark. With blockers later removed, C and the placebo are level there (+0.001).
- **A stronger baseline does not catch up.** A baseline that remembers failures permanently as a tie-breaker gains only +0.002. One that breaks ties at random also gains +0.002. Saves carry information that failures do not.
- C with penalties too small to do more than break near-ties matches full C (+0.017 against +0.018).

## Limits on the claim
- Say "remember a save when choosing between routes of similar length". It is not support for real detours.
- That saves predict failures is assumed by the world: hard objects often cause failures, soft ones rarely.
- C, H and F are close and not ranked by this data.

## Pass mark for confirmation (from the preregistration, unchanged)
36 fresh pairs, arm C, all required:
1. Mean paired difference at least +0.010, regimes weighted equally, with the lower end of the 95% block bootstrap above 0.
2. Mean difference in each regime at least 0.
3. In each regime, per trip against base: failures no higher, repeat hits no higher, trips given up at most +0.005, false detour at most +0.25.

Resampling the discovery blocks, C met all of these in every one of 1,500 draws. Confirmation uses the delivered world, so it cannot speak to tight floor plans.

Scripts: `scripts/adv_L07.py`, `scripts/extra_L07.py`, `scripts/passprob.py`. Output is in `logs/`.
