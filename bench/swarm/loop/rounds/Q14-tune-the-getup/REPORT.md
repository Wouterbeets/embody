# Q14 report: tuning the get-up, then the walk

**The score target is met, the fall target is not shown on the 100 kit trials.** Against Q06's body the candidate gains **+0.010** there (0.914 to 0.924), with every family better in both
sets. Falls on those trials were 6 against 3. They were unusually calm for Q06's body, so 500 more runs were played in the fast loop: **falls 87 to 19**.
Nothing was frozen and no exam was spent. **Hand-in: [candidate/](candidate/).**

| Kit's own world | Standard, 8 each: Q06 | Q14 | gain | Fresh, 12 each: Q06 | Q14 | gain |
|---|---:|---:|---:|---:|---:|---:|
| plain | 0.936 | 0.942 | +0.006 | 0.933 | 0.939 | +0.007 |
| push | 0.898 | 0.909 | +0.011 | 0.891 | 0.902 | +0.011 |
| payload | 0.914 | 0.923 | +0.009 | 0.922 | 0.947 | +0.026 |
| slippery | 0.892 | 0.900 | +0.008 | 0.923 | 0.931 | +0.008 |
| weak_leg | 0.909 | 0.918 | +0.009 | 0.916 | 0.922 | +0.006 |
| **mean** | 0.910 | 0.918 | **+0.008** (se 0.002) | 0.917 | 0.928 | **+0.011** (se 0.003) |
| falls | 3 | 2 | | 0 | 4 | |
| first stand | 1.36 s | 1.23 s | | 1.46 s | 1.11 s | |

Over the kitchen champion (reign 0): +0.035 and +0.033. Fresh means seeds 930000 to 930011, played once, after every choice.

| Fast loop, 500 full runs (100 per family) | Q06 | Q14 |
|---|---:|---:|
| score | 0.911 | 0.925 (+0.0135, se 0.002) |
| falls: plain, push, payload, slippery, weak leg | 1, 1, 6, 76, 3 | 2, 1, 6, 9, 1 |
| runs with a fall | 45 | 17 |
| first stand later than 5 s, or never | 7 | 1 |

This second table (seeds 940000 to 940099) was added after seeing the first, to settle the falls. All of the drop is on ice.

## What changed, one idea at a time

| Idea | Tested on | Result | Kept |
|---|---|---|---|
| Get-up network: 62 gains and offsets, 45 min | 500 get-ups | falls 81 to 18, time down 1.43 to 1.08 s, under load 2.21 to 1.35 s | yes |
| Q05's early catch, on the tuned get-up | 300 get-ups | worse in every family, falls 8 to 12 | no |
| The same, only while the feet slide | 300 get-ups | the feet always slide while rising, so the gate never closes | no |
| Stiffer when stuck | 300 get-ups | falls 8 to 13 | no |
| **Hand over 0.3 s after first standing**, calm or not | 400 get-ups | falls 23 to 14, no load penalty | yes |
| Second get-up search, a fall priced three times higher | 200 get-ups | no gain in 40 generations | no |
| Walking network: input scaling, 32 min | 150 full runs | +0.0105 (se 0.002), every family up, slippery +0.027 | yes |
| Walking network: low-rank last layer, 20 min | 300 short runs | +0.002 (se 0.001), flat | no |

- **Why it still fell after tuning.** In 23 of 26 get-ups with a fall, the body stood at about 1.1 s and tipped over while the get-up network waited for a calm stand.
- **What the search moved.** Knees 0.08 rad more bent, upper arms turned 0.10 rad and held 0.07 rad further out, a stiffer waist, 29 percent more hip-roll damping.

## Weak spots

- Heavy loads fall as often as before (6 in 100), only faster to their feet.
- Differences from the plan: the second get-up search used seeds from 300,000, just outside the planned range. The low-rank search was cut off at about 20 of 30 minutes.
- Senses are instant on this floor. With late senses nothing here has been tested, and the tuned gains are stiffer at the waist.
- The first set of 100 trials alone would not support any claim about falls.

## Next

1. Repeat the get-up search with late, noisy senses, starting from this candidate, handover time included.
2. Go on with input scaling: it was still climbing when it stopped.
3. Heavy loads: look at what tips them over after they stand.

**Files.** [tools/fastg1.c](tools/fastg1.c) and [tools/fast.py](tools/fast.py): Q06's fast loop with get-up episodes and handover rules; [tools/check_candidate.py](tools/check_candidate.py) compares it with the
kit. [tools/es_getup.py](tools/es_getup.py) and [tools/es_walk.py](tools/es_walk.py): the searches. [tools/select_getup.py](tools/select_getup.py), [tools/select_walk.py](tools/select_walk.py), [tools/handover.py](tools/handover.py),
[tools/many_falls.py](tools/many_falls.py): the comparisons. [results/](results/): kit trials and search paths.
