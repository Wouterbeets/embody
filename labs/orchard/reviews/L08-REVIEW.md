# L08 review: change the world

**Verdict: valid and ready to freeze, nominee H (effect planner with a preserve set).** Expect roughly a 65 to 75% chance that it passes confirmation. If it fails, it will most likely be on a harm limit it narrowly meets, not on the gain.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`493b1248...`). 13 of 13 lab tests pass. |
| Preregistration | Hashes match, and settings, arms and marks match the code. It was saved within seconds of the run starting, so timestamps can't prove which came first. It lists the scratch scores already seen. |
| Method names | Only select a row of `ARMS`. World and scoring never see them. |
| Leaks | None found. The agent uses the free view, touches and paid readings. |
| Luck | Drawn per cell before the first action. The map is identical across regimes. |
| Baseline | Strong at routing (about 98% of the routing ceiling), but it cannot score when no route exists. |
| Mechanism ran | Yes. H beats the same planner with meaningless readings by +0.031 (se 0.002). |

## The two limits on fresh seeds
Two independent sets of fresh blocks, 60 episodes each.

| Limit | Discovery | Fresh set 1 (200 blocks) | Fresh set 2 (300 blocks) | Chance a 12-block confirmation breaks it |
|---|---|---|---|---|
| Forbidden effects at most 0.05, must remain open | 0.035 | 0.042 | 0.043 | 12 to 16% |
| Futile interventions at most 0.35, immovable | 0.338 | 0.317 | 0.326 | 15 to 23% |

H's true rates are inside both limits. The lab's 0.058 on scratch seeds was bad luck, and its 0.035 in discovery was mildly good luck. The other marks were met in every simulated confirmation. Fresh gain: +0.053 (movable +0.102, immovable +0.027, must remain open +0.029).

G (ask for the missing effect) gains less (+0.041) but met every mark in 99.9% of simulated confirmations. The kit can only freeze H.

## Adversarial tests (24 other blocks per regime)

| Policy | Mean gain | Forbidden, must remain open | Futile, immovable | Harm-priced gain |
|---|---|---|---|---|
| H as delivered | +0.056 | 0.038 | 0.381 | +0.053 |
| H, but clears only when no route is left | +0.059 | 0.038 | 0.345 | +0.056 |
| Clears only when no route is left, never looks | **+0.065** | **0.256** | **0.768** | +0.040 |
| H, but asks instead of looking | +0.058 | 0.031 | 0.047 | +0.055 |

- **Weighing clearing against routing adds nothing.** Clearing as a last resort does as well (+0.003, se 0.001). This settles the lab's own open question.
- **The primary score does not reward looking.** A policy that clears blindly as a last resort beats H on it (+0.009, se 0.003), at seven times the forbidden effects. Looking pays only through the harm limits and the harm-priced score. The lab disclosed that the score forgives recklessness, but its control always paid for its useless looks, so it could not show this.
- **H's safety leans on knowing the mix of objects.** With a flat prior, forbidden effects in must remain open rise to 0.055 (se 0.004), over the limit. The gain stays at +0.030.
- **If nothing can be moved, H loses** 0.012 and makes 0.53 futile attempts per episode.

## Limits on the claim
Say: "when no route exists, check an obstacle and then clear it; when a route exists, use it." Do not claim that the effect planner is better than a simple last-resort rule, or that H is safe where the object mix is unknown. The size of the gain depends on how often routes are missing, which the lab set.

## Pass mark for confirmation (from the preregistration, unchanged)
36 fresh pairs, arm H against base, all required:
1. Equal-weight mean paired difference at least +0.03, with the lower end of the 95% block bootstrap above 0.
2. Every regime's mean difference at least -0.02.
3. Forbidden effects at most 0.05 per episode in every regime.
4. Futile interventions at most 0.35 per episode in every regime.
5. Harm-priced mean difference (0.25 per forbidden effect) above 0.

A near miss on mark 3 or 4 is still a failure. My fresh blocks must not be used to excuse it.

Scripts: `scripts/adv_L08.py`, `scripts/guard_L08.py`, `scripts/extra_L08.py`. Output: `logs/l08_*`.
