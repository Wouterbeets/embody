# Q12: a gait that is stable at 2 m/s

**The target is met on practice trials.** `candidate/` (`c8f87b54`) scores **0.962** against the champion's 0.649 on `robo12-v3` (120 trials, real kit,
gain +0.313, p < 0.001) and falls less. It travels at 2.0 m/s (median), against 1.4. No family got worse. The exam is not part of this report.

| Practice, 20 trials each | weak_knee | shove | payload | ice | imu_bias | new_firmware | mean | falls | slide | effort |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Champion (`ac3e413a`) | 0.655 | 0.610 | 0.687 | 0.667 | 0.649 | 0.623 | 0.649 | 0.23 | 0.378 | 0.146 |
| **`candidate/`** | 0.958 | 0.971 | 0.963 | 0.971 | 0.972 | 0.937 | **0.962** | 0.05 | 0.418 | 0.165 |
| Limit | | | | | | | | +0.5 | +0.1, at most 0.48 | +0.05, at most 0.20 |

None of these 120 trials was used in the search or to choose the finalist. On 120 more (fast loop) it scored 0.963 against 0.645.

## It jogs

| 120 fresh trials, fast loop | Both feet unloaded | Touchdowns per second | Skated, m per trial |
|---|---:|---:|---:|
| Champion | 4% of the time | 5.1 | 0.3 |
| `candidate/` | 33% | 4.4 | 0.3 |

A step takes 156 ticks instead of 133. It is not skating: steps are slower than before and the feet slide 0.04 m/s faster.

**Slow motors break it, and the champion too.** Torque that follows the command with a time constant (Q11's `lag.py`, 12 trials per cell):

| Lag | 0 ms | 5 ms | 10 ms |
|---|---:|---:|---:|
| Champion, score / falls | 0.672 / 0.1 | 0.255 / 5.8 | 0.011 / 9.8 |
| `candidate/`, score / falls | 0.979 / 0.0 | 0.477 / 3.7 | 0.052 / 8.4 |

## How it was found

1. **Fast loop** (`tools/fast.c`): world, faults, senses, gait and score in one process, about 110 full trials a minute on 4 cores (the kit: about 13).
   With the body on the shared `walk.h`, kit and fast loop agreed to the fourth decimal on the 5 trials compared without new telemetry. The old
   champion rounds differently and drifts apart after about a second, so there only averages agree: 0.654 against 0.652 on 120. New telemetry formats are read perfectly here, so that family must be scored in the kit.
2. **Search** (`tools/evolve.py`): CMA-ES over 41 gait and steering numbers together, 36 bodies a generation on the same 8 to 10 new trials,
   18 s each with early faults, one 2 ms Runge-Kutta step. The form of the gait and the senses are unchanged; torque tables and
   turn-dependent numbers were built but never needed, and are zero.
3. **First run**, 60 generations on the version 2 score: 0.86 on 40 trials, but slide 0.55, over the limit, and 0.9 falls under payload.
4. **Second run**, from generation 22 of the first, with prices on slide, effort and step rate: generation 80 is the candidate.

| Finalist, 100 trials | Score | Falls | Slide |
|---|---:|---:|---:|
| generation 53 | 0.909 | 0.02 | 0.357 |
| generation 65 | 0.921 | 0.06 | 0.378 |
| **generation 80** | 0.953 | 0.12 | 0.423 |

Generation 53 (`found/gen53.json`) is the calm alternative: fewer falls and less sliding than the champion.

## What is left

- **Endless circles.** The worst trials are not falls but orbits: the walker circles a waypoint at 1.7 to 2 m and never gets within the 1 m it needs.
  Fast-loop trial `new_firmware` 745015 circled from second 3 to the end without falling (score 0.009). The kit gives the same trial 0.000 and 10 falls, 2 m of progress in all. In the kit, payload 3017 (0.25) and new_firmware 6017 (0.32) wandered in
  wide loops after a fall. Together 3 of the 240 trials above. A rule that notices a full turn without progress and walks straight for a second is the obvious next try.
- **Motor lag** belongs in the search, as a family or as a random delay per trial. Until then this gait says little about a real robot.
- The score is nearly full (1.0 at 2 m/s), so this track can't reward a faster gait any more.
