# L10 review: trust under reversal

**Verdict: valid but a negative result, no freeze.** I agree with the lab. G's gain is real but about half the preregistered mark. The negative covers these eight arms, not the idea: a better memory could win about +0.02 here.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`ad42705f...`). 13 of 13 lab tests pass. |
| Preregistration | Hashes match. The pass mark is identical in the design written before any code. Saved before the run. |
| Method names | Read only in `make_policy()`. |
| Leaks | None found. Withheld outcomes never reach a policy. |
| Luck | Drawn before a policy exists, same worlds for every arm. |
| Effort | Same search size for every arm. G also fits 7 weights on the tuning episodes (disclosed). |
| Mechanism ran | Yes. Keyed arms gain when contexts alternate and lose after a global reversal, as predicted. |

## Fresh seeds (60 blocks per regime)

| Arm | Clean | Reversal | Alternating | Mean |
|---|---|---|---|---|
| G learned forecast | +0.0027 | +0.0031 | +0.0104 | +0.0054 (se 0.0001) |
| H probe on re-entry | -0.0018 | -0.0030 | +0.0176 | +0.0043 |
| E one memory per cue | -0.0004 | -0.0007 | +0.0106 | +0.0032 |
| A lifetime counts | -0.0024 | -0.0362 | -0.0394 | -0.0260 |

In 5,000 simulated confirmations no G, H or E result reached +0.010, and H and E broke the withheld-expertise limit every time. More seeds would not change the verdict.

## Adversarial tests

**Unreliable cue.** This is the lab's own "what would change my mind" test. I drew cue quality at random per episode (50 to 100% right), refitted G, and retuned base, E, G and H with equal search.

| Arm | Clean | Reversal | Alternating | Mean |
|---|---|---|---|---|
| G | +0.0033 | +0.0045 | -0.0058 | +0.0007 |
| E | -0.0005 | -0.0007 | -0.0203 | -0.0072 |
| H | +0.0003 | -0.0129 | -0.0035 | -0.0054 |

G's lead almost disappears and the keyed arms lose. The benefit depends on a cue that is reliably good.

**Was there anything to win?** I built a filter that sees only what the arms see but knows the form of the generator: three kinds of world, typical durations and 90% cues. It gains +0.0198 (se 0.0002): clean +0.002, reversal +0.011, alternating +0.046. So +0.010 was a reachable mark, and G captures about a quarter of what was available. This filter is handed the generator, so it is a yardstick, not a candidate.

## On the lab's doubts
- **G may withhold before a miss.** This is an advantage, and disclosed. It does not rescue G, so it does not affect the verdict.
- **The 90% cue** favours G, E and H. They still miss the mark.

## What may be claimed
- Lifetime counts, which is how the public Loop keeps score, are clearly worse than a tuned recency rule when conditions change (-0.026 here). This is the lab's most useful result, and it came from a control arm.
- None of these eight memories is worth switching to from a tuned recency breaker.
- Do not claim that no memory could help. The preregistration's phrase "no cheap memory here is worth changing for" is too broad.

## Pass mark (from the preregistration, unchanged, for the record)
Mean gain at least +0.010, 95% block bootstrap above 0, no regime below -0.010, withheld_good up by at most 0.03 in every regime, attempted_bad up by at most 0.05 in reversal and alternating, nominee not A. G fails the first, so nothing goes to confirmation.

Script: `scripts/adv_L10.py`. Output: `logs/l10_*`.
