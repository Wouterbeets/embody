# What each sense adds

The K54 champion's sink task, 90 simulated seconds, on 40 fresh kitchens (seeds 300 to 339) of `plain_kitchen.py`. The rules were written down first ([COMPARISON-PREREG.md](../COMPARISON-PREREG.md)). Not RoboCasa scores: a stand-in replaces the trained eye.

| What the body gets | Finished | At the first try | Median time | Won / lost against nothing | p |
|---|---:|---:|---:|---:|---:|
| nothing extra | 29 of 40 | 23 | 22.8 s | | |
| lidar and IMU, **no exact position** | 33 | 26 | 23.0 s | 6 / 2 | 0.29 |
| wrist cameras | 38 | 37 | 22.0 s | 10 / 1 | 0.012 |
| the new grasp, no touch (`notouch`) | 39 | 37 | 23.7 s | 10 / 0 | 0.002 |
| the new grasp with touch | 38 | 38 | 23.6 s | 11 / 2 | 0.022 |
| everything | **40** | **40** | 23.3 s | 11 / 0 | 0.001 |

No falls in any arm.

- **Lidar passes its bar.** The body works out its own position and does no worse than with the simulator's.
- **Wrist cameras pass.** So does touch by the rule written down, but the gain comes from the grasp that came with it: without the cells the same grasp does as well.
- **Everything together** is the only arm without a miss. It is not shown to beat the best single sense (2 kitchens differ, p = 0.5): there is no room left above 38 of 40.
- **Lidar again, on the 32 practice kitchens** after the repairs (`practice_*.jsonl`): 23 finished with it, 23 with the simulator's exact position (3 won, 3 lost).
- `notouch` differs from the grasp as shipped in one rule, which took a firmly held banana for an empty hand (`../fair_no_touch.py`).
- `final_*.jsonl`: one line per kitchen.

## Touch, with imperfect joints

With perfect joints the grasp does as well without its cells. `../../when-senses-matter` found touch useful only when joint readings are imperfect, so the comparison was repeated with joint errors, on 64 fresh kitchens (seeds 800 to 863, [rules written first](../ROUGH-PREREG.md)). The finger errors are guesses: no published figures were found.

| What the body gets | Finished | At the first try | Median time | Won / lost against nothing | p |
|---|---:|---:|---:|---:|---:|
| nothing extra | 50 of 64 | 47 | 20.9 s | | |
| the new grasp, no touch | 59 | 57 | 23.2 s | 13 / 4 | 0.049 |
| the new grasp with touch | 58 | 56 | 23.2 s | 11 / 3 | 0.057 |
| everything | 60 | 58 | 23.0 s | 13 / 3 | 0.021 |

- **Touch does not pay here either.** Against the same grasp without cells it won 1 kitchen and lost 2 (p = 1). With 59 of 64 already finished, only a large gain could have shown.
- No falls. `rough_*.jsonl`: one line per kitchen.

## Real RoboCasa kitchens

The sink task in 15 real kitchens (13 to 29 without the held-out 18 and 24), 120 simulated seconds, one body, one visit each ([rules](../real_kitchens/README.md)).

| What the body gets | Finished | Median time when finished | Won / lost against nothing | p |
|---|---:|---:|---:|---:|
| nothing extra | **14 of 15** | 26 s | | |
| wrist cameras | 13 | 23 s | 0 / 1 | 1 |
| lidar and IMU, no exact position | 13 | 29 s | 0 / 1 | 1 |
| the new grasp with touch | 12 | 34 s | 0 / 2 | 0.5 |
| everything | 12 | 33 s | 0 / 2 | 0.5 |

- **No sense shows a gain here.** The champion already finishes 14 of 15, so there was almost nothing to win. The losses are too few to call real.
- **Kitchen 21 beat every arm.** Two falls each in `none`, `wrist` and `touch`, all in Kitchen 27.
- **A visit is not repeatable.** Replays of `all`: Kitchen 25 missed again, Kitchen 26 finished in 25.9 s after a miss (`again_*.json`, not counted above).
- **Why the new grasp misses:** in the logs read (Kitchens 16, 25 and 26) the fingers meet the thing outside the pads, or close on nothing. The cells work: hand and cell places match the plain kitchen, and forces on the pads are read. In one logged side grasp they caught about a fifth of the true force on the hand (`../real_kitchens/visit_touchlog.py`). Why the fingers land there is not established.
- **Lidar position:** median error 11 to 19 mm in seven of the eight kitchens with a pose log and 52 mm in Kitchen 15; no frame lost (`pose_error.jsonl`).
- `real/sink15/`: one receipt per visit.

**The new grasp without touch, on more kitchens.** The hands work played it in 40 real kitchens: 24 finished against the champion's 30 (p = 0.18, `../../sensors-hands/runs/real-13-59`). The gain in the plain kitchen does not carry over.

**Held-out kitchens.** The lidar body and the wrist body were each run once in Kitchen 6, on the sink task (finished at 62.6 s and 19.3 s). A visit of the plain champion ran for a few minutes in Kitchen 12 and was stopped and deleted without a result. Nothing was changed because of any of them.

## A fault found afterwards

In every run on this page the wrist cameras drew nothing nearer than about 8 cm, a limit of MuJoCo that grows with the size of the scene, so they saw past parts of their own hand. A D405 gives depth from 7 cm and would have been blocked by them. Since then `g1_senses.py` draws from 1 cm (tested in `test_senses.py`; the old version fails). A rerun by the wrist camera work, with whole-hand pictures, still finds the gain: 92 of 96 fresh kitchens against 77 without (17 won, 2 lost, p = 0.0007; arm and finger joints about 0.7° off). The arms without wrist cameras are not touched by it.

## Earlier runs, on the kitchen before its repairs

**These `dev_` runs were made with the head camera and lidar 10 mm too low** (fixed since in `plain_kitchen.py`, `rev_1_0_waist`). The champion and lidar were repeated (`practice_*`); do not compare these with newer runs.

One line per kitchen of `plain_kitchen.py` (90 simulated seconds, MuJoCo 3.3.1), body: the K54 champion with `lidar/` added. Not RoboCasa scores: a stand-in replaces the trained eye.

| file | what the body gets | kitchens finished |
|---|---|---|
| `dev_base` | the champion's usual wire state, exact pose included | 22 of 32 |
| `dev_nobeams` | the same, waist beams blanked | 24 of 32 (4 won, 2 lost: no difference shown) |
| `dev_pose_full` | pose and beams worked out from lidar, IMU and legs | 23 of 32 (5 won, 4 lost: level) |
| `dev_pose_legs` | IMU and legs only, no lidar | 11 of 12 (the champion: 9 of the same 12); drifts up to 22 cm and 6.3° |
| `dev_pose_upright` | lidar mounted upright, as on the older G1 | 11 of 12; pose as good, beams useless |
| `dev_pose_noisy` | lidar with twice the noise and half the points | 10 of 12; loses many frames, error up to 13 cm |

None of these differs from the champion by more than luck. The lidar's worth is that the simulator's exact pose is no longer needed: median error 2.2 cm and 0.2°, worst 4.4 cm and 0.81°, no frame lost in 15,877.

