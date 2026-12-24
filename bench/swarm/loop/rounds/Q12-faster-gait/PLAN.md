# Plan: a gait that is stable at 2 m/s

Written before any candidate was scored. Starting point: the champion (reign 1, `ac3e413a8a66fcec`), 0.652 on 120 practice trials with 0.23 falls per trial.

**Idea.** The champion's 48 gait numbers were tuned for one speed and one simulator loop too slow to search in. Put the world, the
gait, the steering and the score in one compiled process, then search with evolution strategies on whole trials: the score itself,
all fault families, common random numbers.

**Steps, one at a time**

| | Step | Why it might work | Drop it if |
|---|---|---|---|
| A | Port world and body to C; compare with the kit on 20 practice trials | without it no search is affordable | trials differ by more than rounding explains |
| B | Evolve the 48 gait numbers and the steering numbers together | speed and turning compete, so they must move together | no gain on fresh seeds after about 100 generations |
| C | Add numbers that are zero today: torque over the stride phase, lean and foot yaw in turns, gait numbers that change with turning | the ridge may be a limit of the form, not of the numbers | no gain over B on fresh seeds |
| D | A small policy on top of the gait, trained in the fast loop | last resort when the form is the limit | falls return in `payload` or `weak_knee` |

**Seeds.** Search on 200000 and up, a new batch each generation. Choose between finalists on 700000 and up. The 120 standard trials are
only for the final comparison with the real kit.

**Target.** +0.10 over the champion on those 120, falls at most 0.3 per trial above it, no family worse.
