# Q05 plan, written before scoring anything

**Question.** Can code around the frozen get-up and walking networks cut falls on slippery floors and gain 0.01 over all families?

**Where the points are.** Champion on the 40 standard practice trials: 0.875 overall, 0.80 slippery, 0.92 plain. Even plain loses 0.08
without falling, so first split each family's loss into falls, command changes and steady tracking error.

| Idea | Why it might work | Dropped when |
|---|---|---|
| A. Change how it steps when feet slide: gait clock rate, hips lower (`dh`) | shorter steps need less grip; speed stays | no setting gains on 24 slippery sweep trials |
| B. Brake only while slip is rising | the constant brake paid for avoided falls with speed | same |
| C. React to tilt: step toward the fall, or give the body to the get-up network early | falls take a few tenths of a second, a one-second slip average is late | falls don't drop |
| D. Hand over from getting up to walking earlier or later | each fall costs the get-up time as well | time per fall doesn't drop |
| E. Correct the command by a fixed measured table, no feedback | the integral failed through feedback; a constant bias needs none | gain under 0.003 off the slippery floor |

**Method.** Sweeps use seeds 10000 and up, one idea at a time. Choices are checked on other sweep seeds before the standard 40
trials, which are only for the final comparison. Every knob at zero must reproduce the champion exactly.

**Target.** +0.01 mean on the 40 trials, fewer falls, no family more than 0.01 worse.
