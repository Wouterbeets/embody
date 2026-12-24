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

`real/`: visits in real RoboCasa kitchens. A planned comparison of 15 of them is running ([rules](../real_kitchens/README.md)).

## Earlier runs, on the kitchen before its repairs

**These `dev_` runs were made with the head camera and lidar 10 mm too low** (fixed since in `plain_kitchen.py`, `rev_1_0_waist`). They are being repeated; do not compare them with newer runs.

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

The planned comparison of every sense, alone and together, is in `../COMPARISON-PREREG.md`.
