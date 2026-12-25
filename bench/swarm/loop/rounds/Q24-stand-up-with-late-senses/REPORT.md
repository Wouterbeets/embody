# Q24 report: getting up with late senses

**A get-up tuned with late, noisy senses fails about four times less often, but the track's score doesn't move.** On 1,000 fresh get-ups the hand-in fails 15 times where the champion (Q17's body) fails 59 times, and it stands 0.34 s sooner. On 140 fresh full trials it never fell, the champion fell 11 times,
and the score is 0.880 against 0.879 (+0.001 ± 0.002). The track starts scoring at 6 to 8 s, when nearly every body is up again.

| Target | Result |
|---|---|
| at most 1 failed get-up in 400 | **missed**: 15 in 1,000, or 6 in 400 |
| no family worse | met within the error: the lowest is hands, -0.005 ± 0.007 |
| +0.01 on the track | **missed**: +0.001 |

A get-up fails when the robot isn't standing at 6 s, or falls again before 8 s.

| 1,000 fresh get-ups | Failed | Plain | Push | Payload | Slippery | Weak leg | 4 to 8 ms late | 9 to 12 | 13 to 16 | 17 to 20 | Not standing, of 8 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| champion | 59 | 0 | 0 | 10 | 39 | 10 | 18 | 17 | 15 | 9 | 1.42 s |
| **hand-in** | **15** | 1 | 1 | 4 | 6 | 3 | 3 | 3 | 5 | 4 | 1.08 s |

| 140 fresh full trials, kit's world | Plain | Push | Payload | Slippery | Weak leg | Spot | Hands | Mean | Falls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| champion | 0.861 | 0.856 | 0.870 | 0.856 | 0.894 | 0.977 | 0.844 | 0.879 | 11 |
| **hand-in** | 0.861 | 0.853 | 0.873 | 0.864 | 0.891 | 0.980 | 0.839 | 0.880 | 0 |

## Step by step

1. **Where it fails.** 400 get-ups with each of four bodies. The delay itself hardly matters: the champion fails about as often at 5 ms as at 18 ms. Ice does: 16 of its 25 failures. Q14's get-up network, tuned with instant senses, was faster but failed as often (23) with the early handover,
   and far more often (85) with the first champion's slow one.
2. **Searching with late senses.** Two searches of 45 minutes over Q14's 62 numbers, starting from its result. The first helped most. On 600 unseen get-ups: champion 22 failures, Q14's network 27, first search 10, second search 7 (the last two are within luck of each other).
   **The handover:** walking now takes over 0.08 s after the body first stands. Waiting 0.15 s gave 22 failures in 540, 0.08 s gave 11, no wait 16.
3. **Relax and start again** after 3 or 4 s without success: no change (16 of 400 with and without). With the tuned network almost nothing is still down by then. Dropped.
4. **A delay that jitters** does no harm. 70 trials each, up to 6 ms either way around the trial's mean, changing every 2 to 6 readings: champion +0.002 ± 0.002, `q06` +0.004 ± 0.003, hand-in 0.000 ± 0.003. The waist loop needs no repair.
   My first version of the switch made the delay shorter on average and flattered everyone. It now keeps the mean.
5. **The merge.** A first merge also took Q14's tuned walking network. On 140 fresh trials it lost 0.013 ± 0.003 with loaded hands and gained nothing overall, so by the plan's rule it was dropped. The hand-in keeps the champion's walking. It was then compared on new trials, the ones above.

## Limits

- The 1,000 get-ups were played by the fast loop, not the kit. It agrees with the kit until rounding errors grow, and gives the same falls and standing times on 9 of 10 check trials, but it leaves out `spot` and `hands`. The 140 trials are the kit's own world.
- The first table of get-ups by delay was made on another run of the machine than the later ones; bodies are only compared within a table.

## Next

- **An exam would reject this body**, since it needs +0.01. I would still build the next candidate on it: it removes rare failures, and those are what made exams so noisy.
- If getting up should count on the track, score the time spent down, or start commands sooner.
- The remaining failures are spread over all families. More of the same search looked flat. Score lies in walking: Q14's input scaling, searched again with late senses and with loaded hands in the draw.

**Files.** `candidate/` (hash ef3a0566bc0edec8). `tools/late.c` and `late.py`: the second floor and this controller in C, about 6 times faster than the kit. `tools/run.py --jitter`: the switch. `tools/search.py`, `tools/choose.py`: search and comparison. Tables in `results/`.
