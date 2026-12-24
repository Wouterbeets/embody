# Q06 report: tuning the walking network on four CPU cores

**Target met in practice.** Thirty minutes of search over 62 numbers gained +0.027 on the 40 standard trials (target +0.015) and +0.024 on 60 fresh
ones. Every family improved, 97 of the 100 trials went up, and effort fell by 9 percent. Nothing was frozen and no exam was spent.
**Hand-in: [candidate/](candidate/)**, the champion with a new `loco_policy.bin` and `loco_policy.json` and no other change in behaviour.

| Family | Standard, 8 each: champion | tuned | gain | Fresh, 12 each: champion | tuned | gain |
|---|---:|---:|---:|---:|---:|---:|
| plain | 0.917 | 0.936 | +0.020 | 0.919 | 0.933 | +0.014 |
| push | 0.875 | 0.898 | +0.022 | 0.890 | 0.902 | +0.012 |
| payload | 0.902 | 0.914 | +0.013 | 0.919 | 0.937 | +0.018 |
| slippery | 0.838 | 0.892 | +0.053 | 0.865 | 0.922 | +0.057 |
| weak_leg | 0.881 | 0.909 | +0.027 | 0.904 | 0.921 | +0.017 |
| **mean** | 0.883 | 0.910 | **+0.027** (se 0.003) | 0.899 | 0.923 | **+0.024** (se 0.003) |
| effort | 0.0171 | 0.0156 | | 0.0165 | 0.0150 | |
| falls | 3 | 3 | | 13 | 13 | |

Falls can't change: all 16 come before 7 s, while the get-up network is in charge, and that network was left alone.
Both sets ran in the kit's own world (`tools/four_way.py`). Fresh means seeds 920000 to 920011, which no search or selection had played.

## With Q05's reflexes: fewer falls, no better score

The same weights inside Q05's controller are in [merged/](merged/). All four bodies played the same trials on one machine:

| Body | Standard 40 | Fresh 60 | Falls in 100 | First stand, fresh |
|---|---:|---:|---:|---:|
| champion | 0.883 | 0.899 | 16 | 1.13 s |
| Q05 | 0.885 | 0.901 | 2 | 1.49 s |
| **tuned** | **0.910** | **0.923** | 16 | 1.13 s |
| tuned + Q05 | 0.907 | 0.915 | 2 | 1.52 s |

- **Merged over Q05:** +0.023 and +0.014. **Merged over tuned:** -0.002 and -0.008 (se 0.003 and 0.008), so no gain was shown.
- **The risk is payload.** On fresh trials the merged body lost 0.023 there against the champion (the limit is 0.02). Most of it is one trial, 920004, where it first
  stood after 12.5 s instead of 3.5 s. Q05's own body also got up late there (8.7 s) and on 3005 (8.0 s instead of 2.6 s).
- **Q05's gain did not repeat on this machine:** +0.002 on both sets, against its reported +0.012 and +0.013. Its fall reduction did repeat.
  See the next section for why.

## Standard trials don't repeat across machines

The champion's recorded 40 standard trials and this machine's differ in 34 of 40 scores. Most differ slightly, but slippery 4004 scored 0.578 there and
0.852 here. That one trial is worth 0.007 of the mean, over half of Q05's gain. A likely cause is `-march=native -ffast-math`, which rounds
differently per processor before contact amplifies it; this was not tested. Compare only bodies that ran on the same machine.

## What the search changed

- **Where:** last-layer bias and scale, and kp and kd, the same for left and right. No other weight moved.
- **Arms out:** the largest offset by far, 0.19 rad of shoulder roll. The champion's hands touch its thighs while walking, which probably explains it.
- **Stiffer legs with smaller commands:** knee kp x1.31, hip pitch kp x1.15 and kd x1.29, and knee, hip-yaw and ankle-roll action scale x0.88.
- **Effect:** less sway. At commands above 0.6 m/s the turn-rate wobble fell from 0.22 to 0.16 rad/s (plain and weak-leg trials). Fast walking is still the weakest command, at 0.81.

## Learning curve

Gain on 300 short held-out episodes, and on 120 full unseen ones (seeds 900100 to 900123):

| Generation | 8 | 10 | 16 | 20 | 24 | 30 | 32 | 40 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Minutes | 7 | | 13 | | 19 | | 25 | 30 |
| Short | +0.018 | | +0.024 | | +0.030 | | +0.034 | +0.037 |
| Full | | +0.016 | | +0.022 | | **+0.028** | | +0.028 |

Generation 30 was handed in, the best of five points as planned; 40 ties with it. The short score includes a small reward for less effort.
Speed: about 790 short or 270 full episodes a minute on 4 cores, against about 55 for the kit's loop. The search played 25,600.

**Differences from the plan.** Common random numbers were shared inside each mirrored pair, not across a whole generation. Episodes were 7 s, not 8 s.
Searches 2 and 3 (input scaling, low-rank) were not run, because the first idea met the target.

## Next

1. Examine `candidate/` alone. If falls matter more than score, first fix the late stand under load in Q05's early handover, then merge.
2. Search on from this network: input scaling, then low-rank. `tools/es.py inputs OUT --start ../candidate` does it, and is untested.
3. Tune the get-up network the same way. All the falls are there.
4. Check it in the kitchen: wider arms may touch counters, and these gains were tuned on Menagerie's G1.

**Files.** [tools/fastg1.c](tools/fastg1.c) and [tools/fast.py](tools/fast.py): the fast loop (`fast.py check` compares it with the kit).
[tools/es.py](tools/es.py): the search. [tools/select_best.py](tools/select_best.py): selection. [results/](results/): every trial behind the tables, and the search path.
