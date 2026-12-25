# walk-c, round 2: moving arms, and shoves while walking

Finished 02:01 UTC, 2026-12-25. Starts from round 1's weights. **Better than round 1 and walk-a in four of the five tests, and level with round 1 in the fifth.** The full bench from the floor is 37/37, with a mean walk error of 0.009.

## Fresh trials, same ones for all three (seeds 5000 on, never used to pick a version)

| 100 trials each | round 2 | round 1 | walk-a |
|---|---|---|---|
| 600 N shove standing, arms its own | **100** | 99 | 89 |
| 600 N shove walking, arms its own | **84** | 60 | 71 |
| 600 N shove standing, arms moved for it | **81** | 48 | 28 |
| 600 N shove walking, arms moved for it | **59** | 35 | 25 |
| Follows a command within 0.15, arms moved for it | **100** | 36 | 77 |

Paired sign tests, round 2 against each: all p < 0.03, except standing against round 1 with its own arms (p = 1). `results/compare.py` prints them.

**Read the moving-arms rows with care.** The stand-in reach uses the same ranges and speed round 2 was trained on. walk-a was trained on its own mix, so part of that gap may be the match. Waist moves to 0.6 rad yaw and 0.4 forward, shoulders from 2.0 rad forward to 0.8 back, elbows -0.6 to 1.5.

## What changed

- **Arms owned by someone else.** `Walk.tick(state, vel, arms)` takes the same 11 targets as walk-a (waist 3, left shoulder 3 + elbow, right). The network's inputs did not change; only the critic was told who owned the arms.
- **Shoves from behind.** Round 1's falls while walking came mostly from there: 20 of 45 survived within 67 degrees of straight ahead, against 46 of 55 from other sides. Nearly half the walking shoves in training now come from behind.

## Tried without success

At run time, on 60 walking shoves: braking to a stop when shoved held 39, against 38 without. Following the shove and easing back held 26 to 28. Both dropped.

## Limits

- 41 of 100 hard shoves while walking with moving arms still fell it.
- It creeps about 5 cm in 20 s at rest (round 1: 3 cm).
- No weight in the hands, no hand contact force, no furniture, no crouch, and no sensor or motor delay in training or tests.
- One training seed. 138 more minutes and 29.7 M more decisions; 332 minutes and 64.7 M in all.
