# Q17 report: a harder G1 floor, and a merged controller for it

**The harder floor turns the ranking upside down.** The two bodies that led version 1 come last among the walkers, because their fast waist loop needs senses without delay. The present champion of version 1's first exam (`q06`, Q06's network) leads version 2.
**A merge built on its network beats it by 0.025 ± 0.007** on 119 trials drawn after the merge was finished: 0.866 against 0.841, ahead in 107 of 119, 6 falls against 18.

## The ranking, 119 shared trials, 17 per family

| Body | Version 1 (120 trials) | Version 2 | Plain | Push | Payload | Slippery | Weak leg | Spot | Hands | Falls | Sway, rad/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `q06`, tuned network | 0.909 | **0.835** | 0.843 | 0.815 | 0.844 | 0.788 | 0.843 | 0.965 | 0.747 | 20 | 1.12 |
| Q05, reflexes | 0.003 below first | **0.833** | 0.842 | 0.818 | 0.859 | 0.766 | 0.849 | 0.953 | 0.744 | 7 | 1.21 |
| first champion | 0.875 | **0.820** | 0.841 | 0.809 | 0.852 | 0.747 | 0.837 | 0.919 | 0.737 | 19 | 1.23 |
| statue: gets up, never walks | | **0.305** | 0.317 | 0.326 | 0.420 | 0.366 | 0.359 | 0.000 | 0.347 | 16 | 0.41 |
| Q10 `candidate-patched` | 0.926 | **0.249** | 0.116 | 0.186 | 0.093 | 0.176 | 0.119 | 0.849 | 0.201 | 28 | 3.07 |
| Q10 `candidate` | 0.933 | **0.231** | 0.165 | 0.193 | 0.212 | 0.170 | 0.192 | 0.494 | 0.193 | 10 | 2.83 |
| limp | | **0.000** | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**It is the delay, not the noise.** Plain walking, two trials per setting: all noise and no delay costs the Q10 bodies 0.01 to 0.03. A delay of 8 ms without noise takes them from 0.96 to 0.29 and 0.15, and `q06` only from 0.95 to 0.94.
The statue's 0.305 is below the plan's alarm at 0.35, but not by much.

## The merge, 119 fresh trials

| Body | Mean | Plain | Push | Payload | Slippery | Weak leg | Spot | Hands | Falls | Sway |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **merged** (`candidate/`) | **0.866** | 0.876 | 0.836 | 0.861 | 0.841 | 0.827 | 0.980 | 0.840 | 6 | 1.10 |
| `q06` | 0.841 | 0.851 | 0.817 | 0.833 | 0.821 | 0.846 | 0.971 | 0.747 | 18 | 1.07 |

- **Its weak spot is one trial.** Weak leg is 0.018 lower only because of seed 688026, at 20 ms delay: the merged body stood up after 9.8 s, fell twice more and scored 0.05, where `q06` stood after 3.6 s and scored 0.82. In the other 16 weak-leg trials it is
  ahead. I left the body as it was, since fixing it would have used up the fresh trials.
- **Waist damping that allows for the delay.** The body measures the delay itself, from when its first torques show up in its readings. It then counts the waist torque that is on its way as already felt. Taking the waist out cost 0.017 ± 0.008 on 35 paired trials.
  At gain 40 a delay misjudged by 6 ms cost 0.3 to 0.5. **At gain 14, the one handed in, the score is the same**; at the neighbouring gain 12 a 10 ms error cost about 0.01 (9 trials each).
- **Held arms.** The network remembers its own last arm command. Writing the real arm targets there instead gave +0.059 ± 0.013 on 5 `hands` trials.
- **Ankle torque** from the speed error, and **gentler commands on ice** once a foot has slid. Ankles: +0.008 ± 0.015 on 35. The ice rule: +0.025 on 12 icy trials, -0.002 ± 0.002 on 20 dry ones. Neither is proven alone.
- **Kept although it didn't pass the plan's rule:** adding half the speed error to the command (+0.002 ± 0.003 on 35), and Q10's early handover (+0.004 ± 0.010). They came with the merged code; a simpler body could drop them.
- **Tried and dropped, three in a row, which ended the search:** predicting the network's joint and tilt inputs forward (0.000 ± 0.003), learning the wobble per part of the stride (no change), an own controller for exact spots (-0.02 to -0.05 against simply following the planner).

## How many trials an exam needs

For +0.01 with 80 percent power, from the paired spread:

| Pair | Spread of one paired trial | Trials |
|---|---:|---:|
| `q06`, Q05 | 0.029 | 65 |
| `q06`, first champion | 0.036 | 104 |
| Q05, first champion | 0.042 | 136 |
| merged, `q06`, without the one bad trial | 0.035 | 95 |
| merged, `q06`, all | 0.078 | 473 |

So 140 trials (20 per family, set in the track) see +0.01 between bodies that fail alike. One rare failure in a hundred trials is enough to need nearly 500; the replay on 300 trials helps there.

## The track file

`kit/g1floor2/track.json`: 7 families, 20 trials each, replay 300, minimum gain 0.01. Sway is a guard (at most 0.1 worse) and has a fixed ceiling of 1.25 rad/s, just above the first champion's 1.23. To use it, copy `kit/g1floor2/` into the shared kit.
Suggested champion 0: `q06`. The merged body is `candidate/`, hash 5a081edf9a38977d. I have not started the track.

Version 1's file is unchanged and still gives its old score in the tests (8 tests, `tests/`).

## Limits

- **The delay and noise sizes are not measurements of a real G1.** I searched twice and found none published. They sit at or below the ranges G1 controllers are trained with (sources in [PLAN.md](PLAN.md)). The delay is constant within a trial; a real one jitters, and that is untested.
- The pelvis position and velocity are late but otherwise exact. A real G1 has to estimate them.
- `spot` is nearly solved: plain walkers get 0.92 to 0.98 by following the planner, so it separates bodies little.
- The sweep numbers come from practice trials used for choosing, so they flatter the choices. Only the two 119-trial tables are clean.

**Next:** getting up with late senses, the cause of the one bad trial. Then a delay that jitters, before the waist loop goes anywhere near a robot.

Full tables: [results/rank.md](results/rank.md), [results/final.md](results/final.md).
