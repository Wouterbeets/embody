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
