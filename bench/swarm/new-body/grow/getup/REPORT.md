# Getting up from the floor (training seed 1)

**17:17 UTC, 24 Dec 2026: v6 is ready. Every bar is met.** Sealed: only the kit, plus `grow/getup-2/` and `grow/senses/`, were read. Nothing of the old body was seen.

| Version | Training so far | Open floor | Counters | Cabinet front | Median |
|---|---|---|---|---|---|
| Bar | | 12/12 | 8/8 | 12/12 | 1.68 s |
| v1, open floor only | 31 min, 9.8 M decisions | 11/12 | 6/8 | not run | 1.65 s |
| v2, plus counters and falls | 53 min, 16.8 M | 12/12 | 8/8 | 6/12 | 1.51 s |
| v3, plus fronts and self-contact | 63 min, 20.5 M | 12/12 | 8/8 | 5/12 | 1.51 s |
| v4, plus flat-feet reward | 73 min, 23.5 M | 12/12 | 7/8 | 7/12 | 1.51 s |
| v5, on the world's real shapes (body version 4) | 99 min, 30.2 M | 12/12 | 8/8 | 12/12 | 1.48 s |
| **v6, close counters, limp falls, speed limit** | 129 min, 37.4 M | **12/12** | **8/8** | **12/12** | **1.47 s** |

Times include the bench's 1 s of steady standing. Each bench trial is run once.

## v6 on fresh starts, judged world

The 200 starts of `getup-2/eval_world.py` (seed 90000), the ones that gave v5 185 clean and getup-2 168. Clean means up, never sank back, and still standing 3 s later.

| Start | Up | Clean | Median | Peak joint speed / rated, median and worst |
|---|---|---|---|---|
| open floor | 40/40 | 40/40 | 1.46 s | 0.89, 0.99 |
| beside counters | 40/40 | 40/40 | 1.47 s | 0.88, 0.90 |
| counter 23 to 32 cm away | 40/40 | 36/40 | 1.59 s | 0.81, 0.95 |
| cabinet front | 40/40 | 40/40 | 1.47 s | 0.88, 0.94 |
| dropped limp | 39/40 | 37/40 | 1.77 s | 0.92, 1.13 |
| **all** | 199/200 | **193/200** | | |

On my own starts (`trials/eval_ship.json`): open 80/80, counters 100/100, fronts 100/100, limp falls 79/80, limp falls beside counters 96/100. Three of those four stuck ones were looked at: one lies across a counter's corner, two lie in a slot about 55 cm wide between two counters.

## Do lidar and touch help? No, not measurably

Two runs from the same weights with the same number of samples (5.4 M each) and the same starts; one also saw 12 clearances from lidar and one touch bit per hand, with senses switched off at random. Judged on the same 200 fresh starts, with the kit's simulated lidar and finger cells (`trainer/senses/around.py` turns them into inputs).

| | Counters: up / never sank | Limp beside counters: up / never sank |
|---|---|---|
| v5 with the new speed limiter | 99 / 92 | 89 / 84 |
| trained without senses | 99 / 96 | 95 / 86 |
| trained with senses, both switched off | 99 / 99 | 96 / 92 |
| trained with senses, both on | 100 / 99 | 97 / 93 |

On against off differs by one trial in a hundred. The run trained with senses came out a little better even with them off; that is one seed each and could be luck. So v6 is that run with the sense inputs removed (identical to both off), and needs no lidar.
Limits: training used ideal clearances with random gaps, while the simulated lidar missed 24 of 57 rays that had furniture on them after half a second. Each run was short, about 20 minutes. A policy trained only on tight slots might use the senses more.

## How it was trained
PPO on 4 CPU cores, 1,024 robots, 50 decisions a second, `trainer/train.py`. Last run's settings and reward weights are in `getup.train.json`; earlier ones are in the logs' order c, d, e, f, g, blind (70 iterations), sense. Minutes count training only. Early on, a lift of up to 90% of body weight acts on the torso while it is low, and fades to zero as it succeeds. The network is mirror symmetric by construction. Checkpoint to continue from: `trainer/getup.pt`.

The runtime also fades driving torque from 83% to 94% of rated joint speed. Impacts can still push a joint past its rating: 1.13 at worst above, 1.58 in my limp falls beside counters.

## What failed, and why
- **Learning from mirrored samples** made updates explode after about 6 M decisions. Tying the weights gives the symmetry for free.
- **High exploration noise (0.8)** with 60% lift never stood in 11 minutes; 0.5 with 90% lift did.
- **Capsule limbs.** Training said 1-2% sank back; the judged world said more than half. `trainer/gap.py` runs both side by side. The world's own shapes with 48-vertex hulls cost a quarter of the speed and closed the gap.
- **My own rig fault.** Counters moved with `geom_pos` after compiling were passed through, so my own trials beside furniture before 15:45 are void. The bench was never affected. Fixed and tested in `trainer/test_boxes.py`.
- **Shaking loose.** Half a second of random push after 2 s stuck: 117 of 120 against 116. Left out.
- **The mirror trick** cannot work here, because this policy is symmetric.

## After hand-over (reported by the publishing thread, 17:41 UTC)
v6 is in body version 6. It rose without sinking back in all eight real kitchens, with no invalid ticks. On 200 starts new to both threads (`eval_world.py`, seed 700000) it was clean 190 times: open, counter and front 40/40 each, wedged 31/40, limp 39/40. One wedged and one limp start never got up.

## Next, if wanted
Starts wedged 23 to 32 cm from a counter: 36/40 clean on one set, 31/40 on the other.
