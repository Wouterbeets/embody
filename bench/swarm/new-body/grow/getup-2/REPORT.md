# getup, second attempt (seed 2)

Sealed: only the kit's notes, rig and blank body were read. Times are UTC, 2026-12-24.

- 11:51 start. 11:55 first training run (PPO on CPU, 1,024 robots, about 5,000 practice steps a second with learning included).
- 12:09 run `a` stopped after 4.7 M steps: nothing stood. Lowering the exploration noise from 0.65 to 0.35 action units and going on from its weights (run `b`) got standing started.
- 12:31 run `b` at 10.4 M steps, bench: getup 8/12, median 2.81 s, best 1.62 s. Counters not tested yet. Training goes on.
- 12:49 run `c` (from `b`, larger learning steps: KL target 0.022 instead of 0.012) at 15.2 M steps, bench: getup 11/12, counter 8/8, median 1.60 s. Fresh trials outside the bench, 24 of each kind: up in 24/24 open, 24/24 counter, 24/24 wedged, 21/24 from random falls. But 3 s later only 16, 18, 19 and 19 still stood without a fall, so its standing is weak. These weights are in the folder.
- 13:00 run `c` at 18.4 M steps: getup 12/12, counter 8/8, but median 2.25 s. Replaying the same starts side by side showed why: in the judged world the hands hit the hips, and the training model lets them pass through (`gap.py`).
- 13:02 run `d` (from `c`): limbs now collide with trunk and legs (`selfcol.py`), small knocks while standing, speed penalty per joint. Dip, then recovery.
- **13:12 weights, benched 14:32 (the machine was paused from 13:13 to 14:32): getup 12/12, counter 8/8, median 1.66 s. The bar is met.** 22.3 M practice steps, 73 minutes of training on 4 cores including the runs before it. In the folder as `getup.npz`, with `bench.json`.

Fresh trials outside the bench (`eval_world.py`, 24 of each kind, `fresh-d1.json`). "Kept" means it stood up and did not fall in the next 3 s.

| start | up | kept | median s | slowest s |
|---|---|---|---|---|
| on the back, open floor | 24/24 | 23/24 | 1.60 | 3.65 |
| beside counters | 24/24 | 24/24 | 1.56 | 2.91 |
| wedged, counter 23 to 32 cm off | 24/24 | 23/24 | 1.59 | 8.83 |
| dropped limp from random poses | 22/24 | 20/24 | 4.75 | 9.97 |

Weak points: falls in odd poses are slow and usually need the mirror trick (17 of 24). Joints briefly exceed their rated speed (1.0 to 1.2 times at the median trial, 1.6 at worst); the ratings are from memory, not from the kit, so check them before trusting this in the kitchen.

Rig faults to report: the kit has no `sensors/SENSORS.md`, though HARDWARE.md points to it, and the state in `g1_world` carries no `senses`.

## Version 2: a cabinet at the feet

- 14:35 to 14:59 run `blind` (6 M steps from `d`): more awkward falls, furniture as close as 26 cm, less help. Bench 12/12, 8/8, median 1.60 s; random falls 24/24 in a median 2.99 s, from 22/24 in 4.75 s.
- 14:54 the publishing thread reported that real kitchens lay the robot with its soles at a cabinet front, and that version 1 often sank back there. New bench kind `front`: version 1 scored 6/12 (its count), run `blind` 4/12.
- 15:00 run `front` (from `blind`): 60% of supine starts now have such a front (`starts_front.py`, 0.69 to 0.92 m), and sinking back after first rising costs 5 reward units. No helping force any more.
- **15:12 at 31.8 M steps: getup 12/12, counter 8/8, front 12/12, median 1.58 s.** Now in `getup.npz`; version 1 is in `v1/`.

Fresh trials, 40 of each kind, new seeds (`fresh-v2.json`). "Clean" means up without ever sinking back, and no fall in the next 3 s.

| start | up | kept | clean | median s | slowest s |
|---|---|---|---|---|---|
| open floor | 40/40 | 38/40 | 34/40 | 1.58 | 7.66 |
| beside counters | 40/40 | 39/40 | 38/40 | 1.58 | 6.27 |
| wedged, 23 to 32 cm | 40/40 | 34/40 | 29/40 | 1.59 | 5.47 |
| cabinet at the feet, 0.70 to 0.90 m | 40/40 | 40/40 | 39/40 | 1.58 | 2.73 |
| random limp drops | 39/40 | 38/40 | 28/40 | 3.47 | 7.89 |

Bench numbers flatter it: on fresh starts about 1 in 7 open-floor rises and 1 in 4 wedged ones still sink back once.

- 15:20 the publishing thread ran version 2 in eight kitchens: standing at the end in 8/8, one sink-back (kitchen 27: it drifted backwards at up to 0.65 m/s after pushing off the cabinet), 0 invalid ticks.

## Does lidar help when furniture pins the robot?

**Not settled.** It helped in the first pair of runs and the gain was gone in the next version; see the recheck below. Two runs from the same weights, same settings and 5 M steps each (`runs/lidar2`, `runs/blind2`): one also gets a ring of 12 distances to the nearest obstacle, 10 times a second, and works blind in 30% of its training starts. Judged on the same 120 fresh wedged starts (counter 23 to 32 cm off), which the ring saw 0.1 to 0.2 s late.

| | up | kept | clean | p90 s |
|---|---|---|---|---|
| trained and run without the ring | 120/120 | 107/120 | 94/120 | 2.77 |
| trained with the ring, ring on | 120/120 | 115/120 | 110/120 | 1.67 |
| trained with the ring, ring off | 120/120 | 108/120 | 99/120 | 1.76 |

On the same starts the ring version won 22 and lost 6 against the blind one (sign test p = 0.004); on against off, 15 to 4 (p = 0.02).

Limits: one training run per arm, and the ring is computed from the true box faces, without noise or occlusion by the robot's own body. It is not yet real lidar points. Hand touch was not tested: the rig has no touch sense and the kit no format for it.

### Recheck (80 wedged and 80 counter starts, new seeds, `rc-*.json`), clean rises

| | wedged | counter |
|---|---|---|
| `lidar2`, ring on | 75/80 | 75/80 |
| `blind2`, no ring | 65/80 | 76/80 |
| version 3, ring on | 53/80 | 72/80 |
| version 3, ring off | 55/80 | 76/80 |
| first attempt (seed 1), no ring | 51/80 | 76/80 |

`lidar2` keeps its lead on wedged starts (185/200 against 159/200 over both seed sets), and it gains nothing beside ordinary counters. After 10 M more steps the network no longer uses the ring to any effect. With one training run per arm, that is a promising sign, not a result. For a robot wedged between furniture, `lidar2` is still the best network here, but it scores 11/12 on `front`.

## Version 3, the last one

- 15:27 to 16:15 run `shove` (10 M steps from `lidar2`): half of the rises get a shove of up to 0.8 m/s just as the robot stands, mostly backwards, for the kitchen 27 failure. Training stopped there, as the publishing thread asked.
- Bench: getup 12/12, counter 8/8, front 12/12. 49 M practice steps over all runs. Weights in `getup.npz` (111 inputs; without `state["around"]` it runs blind). Version 2 is in `v2/`.
- Same 200 fresh starts as version 2, run blind: 181 clean, from 168. Open floor 40/40, front 40/40, counter 38/40, limp drops 35/40, wedged 28/40.
- The first attempt (`grow/getup/`, seed 1) has 185 on those starts, counted by the publishing thread, and the body uses it. On another 160 beside furniture the two are level: 127 for the first attempt, 131 for version 3.
- Not run in the kitchens, so whether the shoves cure kitchen 27 is unknown.

## What failed

- Exploration noise 0.65: nothing stood after 4.7 M steps. 0.35 fixed it.
- Training without self-contact: 12/12 but slow, because the hands hit the hips in the judged world.
- More training on awkward falls and close furniture did nothing for cabinet fronts (6/12 before, 4/12 after). Only training on that exact start did.
- Training on shoves cost wedged starts: 55/80, from 65 to 75.

## Next

Repeat the lidar pair with three seeds each, with rays from real lidar points. Wedged starts are the weak spot of both attempts.
