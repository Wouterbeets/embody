# Q05 report: reflexes for a slippery floor

**Target met in practice.** Three small reflexes around the unchanged networks gain +0.012 on the 40 standard trials and +0.013 on 60
unseen ones. Falls drop from 7 to 1 and from 16 to 1. Nothing was frozen and no exam was spent.

| Family | Standard, 8 each: champion | candidate | gain | Unseen, 12 each: champion | candidate | gain |
|---|---:|---:|---:|---:|---:|---:|
| plain | 0.921 | 0.928 | +0.007 | 0.921 | 0.929 | +0.007 |
| push | 0.874 | 0.880 | +0.006 | 0.889 | 0.893 | +0.005 |
| payload | 0.898 | 0.899 | +0.001 | 0.908 | 0.910 | +0.001 |
| **slippery** | 0.803 | 0.846 | **+0.043** | 0.798 | 0.856 | **+0.058** |
| weak_leg | 0.878 | 0.882 | +0.004 | 0.902 | 0.896 | -0.006 |
| **mean** | 0.875 | 0.887 | **+0.012** (p 0.017) | 0.884 | 0.897 | **+0.013** (p 0.044) |
| falls | 7 | 1 | | 16 | 1 | |

Unseen means seeds 910000 to 910011, run once, after every choice was made. The standard 40 were looked at twice.
**An exam is not a safe bet:** 60 trials gave +0.013 with a standard error of 0.008, against a minimum of 0.01 and a bar of p 0.05.

## What the body does now

1. **Catch.** Most slippery falls happen while *getting up*, not while walking: the get-up network waits for a calm stand that ice never
   gives it. The walking network now takes over at 0.50 m and 0.75 uprightness (was: calm for 0.2 s at 0.66 m) and starts with the body's own
   speed as its command, fading to the goal over a second.
2. **Push.** With a heavy load the get-up sometimes never leaves the floor. After 0.6 s stuck, the gains rise by half per second, up to 1.5 times.
3. **Patter.** When loaded feet slide at 0.12 to 0.20 m/s, the gait clock runs up to 40 percent faster: shorter steps, same speed.

## What was tried (paired sweeps; the seeds differ between rows)

| Idea | Trials per setting | Result | Kept |
|---|---:|---|---|
| Early handover without the catch | 20 slippery, 7 s | falls 10 to 19 | no |
| Early handover with the catch | 20 slippery, 7 s | falls 10 to 2, time down 2.9 s to 1.5 s | yes |
| Stiffer the longer it is stuck | 24 payload, 7 s | still down at 7 s: 2 to 0 | yes |
| 1.3 times stiffer from the start | 24 slippery, 7 s | falls 3 to 17 (against the kept version) | no |
| Turn over after 1.2 s instead of 2.5 s | 16 payload, 7 s | time down 1.8 s to 2.3 s | no |
| Faster steps always | 8 slippery, 8 plain | slippery +0.066, plain -0.015 | gated |
| Faster steps, gate 0.04 to 0.10 m/s | 60 unseen, all families | mean +0.006, plain -0.006 | no |
| Faster steps by 40 percent, gate 0.12 to 0.20 | 16 slippery | +0.032 over the row above | yes |
| Hips 0.1 m lower | 8 slippery, 8 plain | -0.107 and -0.126 | no |
| Brake while slip rises | 14 slippery | -0.039 | no |
| Step toward the lean | 14 slippery | -0.086, falls 0 to 10 | no |
| Get-up network takes over below 0.85 uprightness | 14 slippery | -0.032, falls 0 to 5 | no |
| Overdrive each new command | 18 good floor | +0.001 | no |

The first gate came from the brief's numbers (0.02 to 0.04 m/s normally). This body's signal reads higher: the median on good floor is
0.04, but turning reaches 0.13. The reflex was on about half the time where it wasn't needed.

Not tried: a fixed command table (the measured bias is worth at most about 0.003, the plan's own cut-off) and catching a slide with the arms.

## Weak spots

- First standing comes 0.2 to 0.3 s later on average (the limit is 0.5 s), pulled up by a few trials. Weak-leg 910006 needed 7.5 s.
- One fall remains in each set: a payload trial (3006) or a weak-leg one, both not on ice.
- Real slipping is patchy. These floors are evenly slippery.

## Next

1. The largest remaining loss is the first second after each command change, on every floor. Overdriving the command doesn't touch it,
   so it probably needs the network itself (Q06).
2. Count falls before and after 7 s separately in the track. They have different causes, and the first kind costs almost no score.

**Files.** [candidate/](candidate/) is the body. [results/](results/) has every trial behind the table. [tools/sweep.py](tools/sweep.py) with
[tools/knobs/](tools/knobs/) repeats the sweeps, and matched the real world exactly on 80 of 80 champion trials.
