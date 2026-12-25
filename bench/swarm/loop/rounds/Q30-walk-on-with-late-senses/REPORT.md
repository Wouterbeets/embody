# Q30 report: tuning the walk with late senses

**The new body scores 0.898 on 140 fresh trials, where the champion scores 0.873: +0.026 ± 0.003, and more in every family.** It is Q24's body (safer get-up) with the walking network's input scaling and motor numbers searched again with late, noisy senses and all seven families.
It fell 4 times, the champion 14. On 140 standard trials it is 0.900 against 0.871, with 2 falls against 24.

| Target | Result |
|---|---|
| +0.015 on fresh trials | **met**: +0.026 ± 0.003 over the champion, +0.020 ± 0.001 over Q24's body |
| no family worse | **met**: the smallest gain is payload, +0.016 ± 0.004 |
| falls no higher than Q24's body | **not shown**: 6 against 4 in 280 kit trials; 14 against 11 trials with a fall in 700 of the fast loop. Too close to tell apart |
| the get-up still holds | yes: 10 failures in 700 get-ups, 11 with the old walk |

| 140 fresh trials, kit's world | Plain | Push | Payload | Slippery | Weak leg | Spot | Hands | Mean | Falls | Sway | Effort |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| champion | 0.881 | 0.844 | 0.877 | 0.841 | 0.844 | 0.973 | 0.847 | 0.873 | 14 | 1.11 | 0.0202 |
| Q24's body | 0.884 | 0.837 | 0.877 | 0.860 | 0.859 | 0.974 | 0.853 | 0.878 | 1 | 1.10 | 0.0188 |
| **hand-in** | 0.904 | 0.868 | 0.894 | 0.882 | 0.879 | 0.992 | 0.869 | **0.898** | 4 | 0.88 | 0.0175 |

The fresh seeds were drawn after the body was chosen. The body has not taken an exam and is not the champion.

## What was done

1. **Fast loop.** `tools/late.c` now plays all seven families, and can start from a saved state. Against the kit on 21 trials: the same falls, the same standing times but one, scores within 0.033 on any trial and within 0.001 on average.
2. **Input scaling**, 58 numbers, 40 generations, from the champion's network. +0.006 ± 0.001 on 210 unseen trials, much less sway, but hands -0.010.
3. **Motor numbers of the last layer**, 62 numbers, two legs (22 and 46 generations). On unseen trials +0.014 ± 0.001 after the first and +0.019 ± 0.001 after the second, now better in every family.
4. **Both together**, 120 numbers: nothing after 15 generations, stopped at about 20.

**Changes from the plan.** I stopped step 2 at generation 40, because only sway was still improving, and cut the price of sway from 0.05 to 0.01 afterwards. A restart of the machine cut step 3 in two, so its second leg began from the best point of the first.

## Limits and unfinished work (the round was closed early)

- Whether the new walk costs a few falls is open. All 16 falls in the 700 trials came before 8 s, so they belong to the get-up and the handover, which this search never played.
- `tools/limits.py` (harder pushes, heavier hands, faster commands) is written but was **never run**.
- Step 3 was still climbing when it ended (+0.006 on held-out episodes in its last 45 minutes).

## Proposal for version 3 of the floor (partial: no new measurements)

- **Pay for getting up.** Start the score 1 s after the robot is laid down, with standing still as the first command. Q24's get-up stands 0.34 s sooner, which would be worth about 0.34 / 21 = 0.016. Today it is worth 0.001. This is an estimate, not a run.
- **Make room at the top.** `spot` is at 0.992 and can't tell bodies apart any more. Smaller tolerances or shorter times would.
- **Ask for more.** Today's pushes are 140 to 260 N for 0.1 s and the hands carry 1 kg each. Run `limits.py` first to see where this body breaks, and set the new ranges there. Slopes, steps and stopping when pushed aren't asked at all, and nothing here measures them.

## Next step

Take the exam with `candidate/`. Then go on with step 3, with a few whole get-ups among the search's episodes so that falls after the handover count.

**Files.** `candidate/` (hash 3dd32694604580d1). `tools/`: `late.c`, `late.py` (fast loop), `search.py`, `motors.py`, `choose.py`, `falls.py`, `final.py`. `results/`: `final.md` (both tables), `final.jsonl`, `fresh-seeds.json`, `searches.jsonl`, `falls.txt`.
