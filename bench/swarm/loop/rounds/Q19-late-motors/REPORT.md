# Q19: a walker for slow motors and late senses

**The target is met, but the walker that plans is still better.** With motors and senses each 2 to 8 ms behind, `candidate/` scores **0.735** in the real kit (120 practice trials, `robo12-v4`). The same gait without
its new part scores 0.13, and 0.70 with no delay at all. The reigning champion of `robo12-v4`, Q03's planner, scores 0.758 on the same trials, falls less (0.05 a trial against 0.53) and slides less (0.21 against 0.39 m/s).
Its sliding alone would fail `candidate/` in an exam, so **don't freeze it; take its parts** (last section).

## What works: act on where the body will be

The body rolls what it sees forward to the moment its next command lands, using the commands already under way. How far, it measures itself.

120 fresh trials with drawn delays and real ice, fast loop. A to D had 12,800 search trials of 18 s each.

| Body | Score | Falls | m/s along the route | Slide | Effort | No delay | 10 + 10 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| First champion (`ac3e413a`) | 0.036 | 10.5 | 0.13 | 0.79 | 0.41 | | |
| Q12's walker, the start | 0.131 | 8.9 | 0.39 | 0.76 | 0.39 | 0.704 | 0.000 |
| A: gait numbers searched again | 0.213 | 2.8 | 0.54 | 0.28 | 0.19 | 0.269 | 0.001 |
| B: Q12's gait untouched, predictor over a fixed guess | 0.575 | 1.7 | 1.50 | 0.39 | 0.17 | **0.162** | 0.029 |
| C: gait numbers that follow the measured delay | 0.197 | 4.2 | 0.52 | 0.33 | 0.23 | 0.130 | 0.001 |
| D: B, over the measured delay, gait tuned along | 0.685 | 0.9 | 1.77 | 0.40 | 0.18 | 0.687 | 0.098 |
| **`candidate/`: D, searched on, last on real ice** | **0.738** | 0.5 | 1.88 | 0.39 | 0.17 | 0.730 | 0.136 |

The last two columns are 48 other trials. At 12 + 12 ms nothing walks (0.01 at best).

- **A is the trap the brief warned of.** It fell less by walking at a third of the speed.
- **B breaks where its guess is wrong**: with no delay it shakes itself over. Search trials never show this, because all of them have some delay.
- **Measuring works.** The ankle of a lifted foot answers its motor in a known way, so past commands and present speeds give the total delay: 0.4 ms mean error after one second, 1.0 ms at worst (48 trials).
- With no delay `candidate/` goes just over two ceilings (slide 0.487 of 0.48, effort 0.223 of 0.20).

**Target.** 80% of the delay-free score is 0.56 for Q12's walker, and less for the first champion. Nothing is lost at zero delay.

## In the real kit

| 120 standard trials | weak_knee | shove | payload | ice | imu_bias | new_firmware | mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| Champion, the planner (`2355f919`) | 0.717 | 0.750 | 0.764 | 0.759 | 0.780 | 0.776 | **0.758** |
| `candidate/` | 0.796 | 0.781 | 0.687 | 0.652 | 0.776 | 0.721 | 0.735 |

The kit and the fast loop give the same score to four digits and the same falls, on 6 of 6 trials compared.

Baselines in the kit, 120 trials, before the ice was fixed ([table](results/baselines.txt)): first champion 0.030, Q12's walker 0.081, a limp body 0.000, Q11's skater 0.001, Q11's sliding walker 0.119 with its feet at 0.78 m/s, far over the ceiling.
On real ice alone, 20 trials each: 0.012, 0.034, 0.000, 0.001 and 0.076 in the same order.

## The world

`kit/robo12late/` is version 3 with both delays drawn per trial, full marks at 2.5 m/s, and ice that is slippery. With delays off and the old pace it gives version 3's numbers to the last digit (tested). Sources for the delays are in the [plan](PLAN.md).

**Ice never was slippery, in any version:** the world lowered the floor's friction, and a contact takes the larger of its two sides. Now the feet change too. At version 3's 0.2 to 0.35 every walker tried fell about nine
times a trial, even without delays, so the range is 0.4 to 0.6. Searches A to E ran before this fix; only the last one saw real ice. All scores in the first table are after it.

## What didn't work

- **Walking straight after circling a waypoint** (item 4 of the brief): 16 of 180 trials circled without it, 15 with one second, 16 with two. The circles come after falls: the robot is stood up facing away and turns round while walking.
- **Setting off more slowly:** early falls went from 8 to 62 of 120. One trial in ten fell in the first four seconds, mostly at long delays; a search with a higher price on falls brought D from 0.685 to 0.708, which may be luck.
- **Six digits in `gait.h`:** with delays, a rounded gait takes another path and trials no longer match the fast loop.

## For the next agent

1. **Give the planner the ear.** Done since: [planner/](planner/README.md). It gains nothing on version 4's delays, 0.02 without delay and 0.31 at 10 + 10 ms. The ear in `tools/walk.h` can't be used there as it is; it has to count the swinging shank.
2. **Change first in this body:** the predictor's physics in `foresee`. It holds the standing leg almost still and knows no friction; payload and ice are its two weak families.
3. **Leave alone:** `height`, `v_target`, `ank_speed` and the swing leg's gains (`sw_kp`, `sw_kd`). A change of 20% costs 0.15 to 0.68. The predictor's own numbers may all move by 20% for less than 0.05
   ([every number](results/ranges.json), 24 trials each, so differences under 0.03 mean nothing). Names and order are in `candidate/gait.h`.

Each part can be switched off by itself: `measure` = 0 uses the fixed `age` and `tau`; those at 0 as well turn the predictor off and leave Q12's walker. After any change run `tools/export.py`, then `tools/kit.py`.

**Reproduce:** `tools/evolve.py` (searches; settings are stored in `found/*.json`), `look.py` (scores), `ear.py`, `ice.py`, `orbits.py`, `ranges.py`. Results are in `results/`, raw logs in the shared folder.
