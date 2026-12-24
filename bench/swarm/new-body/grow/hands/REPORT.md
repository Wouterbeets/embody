# hands: planted legs, arms that arrive, hands that feel

Times are UTC on 24 Dec 2026. numpy only at runtime, no training: everything is geometry, force balance and feedback. Opus 5.6, one machine with 4 cores. The old body's code was not opened; the new notes from its event log were read at 14:45, after the lifting code was frozen.

| Clock | Milestone |
|---|---|
| 11:51 | Start |
| 13:08 | Bars met on tuning placements; touch still made the mug handle worse. Work stood still until 14:31 (outage, not effort) |
| 14:37 | Touch cured, code frozen |
| 14:51 | Lifting bar met on fresh placements: 50 of 50 |
| 15:15 | Senses priced at 2 cm, 4 cm and with a tug: 600 lifts |
| 15:37 | Two reach faults found and fixed |
| 15:46 | Both bars confirmed with the final code on a second fresh set |

## Bars

| Bar | Result with the final code, placements never used for tuning |
|---|---|
| 30 random points over a counter within 1 cm, no fall | **30, 29 and 30 of 30** in three runs (89 of 90); median 0.3 mm. No falls. The one miss: 18.8 mm |
| Five shapes, 2 cm of error, 10 tries each | **50 of 50 lifted and held**, 48 on the first try. No falls |

The strict reading of the reach bar (all 30) holds in two of the three fresh runs, and in all six tuning runs (180 of 180, worst 1.8 mm).
Mean tick 0.5 to 0.7 ms with four jobs on four cores; 1 in 100 ticks takes 1.6 ms.

**Reach area.** I chose it: 5 to 25 cm behind the front edge, 10 cm across the middle to 30 cm outward, 8 to 30 cm above the top.
In a wider one (to 30 cm deep, 35 cm out, 40 cm up) 88 of 90 fresh points and 173 of 180 tuning points were reached; every miss there is a far, high, outer corner, out of arm's length from planted feet.
Above 20 cm the hand comes side-on, below that palm down.

## What each sense is worth

Same skill, same placements (seeds 100 to 109, ten per shape), senses switched off by leaving them out of the state. Lifts kept:

| Error of the told place | Senses | Cube | Can | Thin bar | Mug handle | Sponge box | Total | First try |
|---|---|---|---|---|---|---|---|---|
| **2 cm** | touch + wrist | 10 | 10 | 10 | 10 | 10 | **50 / 50** | 48 |
| | wrist only (touch off) | 10 | 10 | 10 | 10 | 9 | 49 / 50 | 48 |
| | touch only (wrist off) | 10 | 10 | 10 | 7 | 9 | 46 / 50 | 36 |
| | neither | 10 | 10 | 10 | 5 | 3 | 38 / 50 | 37 |
| **4 cm** | touch + wrist | 9 | 8 | 10 | 8 | 10 | **45 / 50** | 37 |
| | wrist only | 9 | 8 | 10 | 7 | 8 | 42 / 50 | 38 |
| | touch only | 4 | 6 | 8 | 2 | 8 | 28 / 50 | 17 |
| | neither | 6 | 6 | 8 | 0 | 9 | 29 / 50 | 18 |
| **2 cm, then an 8 N pull down for 1 s** | touch + wrist | 10 | 10 | 7 | 9 | 1 | **37 / 50** | 27 |
| | wrist only | 10 | 10 | 3 | 9 | 0 | 32 / 50 | 24 |
| | touch only | 10 | 10 | 10 | 5 | 0 | 35 / 50 | 20 |
| | neither | 10 | 10 | 4 | 4 | 0 | 28 / 50, one fall | 16 |

- **Wrist cameras** are the bigger gain: 11 more lifts of 50 at 2 cm, 13 more at 4 cm, and with touch 17 more at 4 cm.
- **Touch** pays where things slip: the sponge at 2 cm without cameras (9 against 3) and the thin bar under a pull (17 against 7 of 20, cameras on and off together). With cameras and no pull it adds 1 of 50 at 2 cm and 3 of 50 at 4 cm, which ten tries per shape cannot tell from chance.
- **Touch does not find things.** With 4 cm of error and no camera it is worth nothing (28 against 29).
- Cube, can and bar need neither sense at 2 cm: the jaws open wide and the closing fingers centre them.
- The blind sponge is not simply held too loosely: squeezing at 0.65 instead of 0.45 Nm made it 0 of 10. Gripped off-centre, it turns out of the fingers.

This table was made with the code frozen at 14:37. Afterwards only `arms.py` (two fixes below) and the reach bench changed. The final code was rerun with all senses only: 50 of 50 on seeds 200 to 209. The left hand, same seeds, five per shape: 23 of 25 (lost one bar and one mug).

## What is here

- `arms.py`: planted legs and arms. A commanded body stands perfectly still and the reach is solved on it (waist and arm, ten joints). The measured body only corrects it slowly, so the arms never chase the trunk's sway. `Arms.reach(side, pos, R)`, `side_on(side, pos)` for a pose that clears the trunk, `force[side]` for the push on the hand, `tipping` and `margin` for balance.
- `hands.py`: `Hand.grasp(Thing.of("cube", pos, yaw), worktop)`, then `tick(state)` before `arms.tick(state)`; `status` is busy, held or failed, `log` tells the story. It looks with the wrist camera, fits the known shape to the depth picture, comes down until it feels the worktop, closes, checks for an empty grip, lifts, tightens on slip, tries up to four times.
- `g1_tree.json`, made by `make_tree.py`: links, joints and masses.
- `scene.py`, `bench_reach.py`, `bench_grasp.py`; results per trial in `bench_reach.json` and `bench_grasp.json`.

**Fallbacks.** Without touch, contact is read from finger joints that stop short. Without a wrist camera the told place is used, with wider jaws, and retries search around it. No part needs either sense.

## Read this before trusting the numbers

- **Contact settings matter.** The objects use the friction and stiffness of robosuite 1.5.1's own objects (taken from the public package). With MuJoCo's soft default and little torsional friction, as in `sensors/plain_kitchen.py`, every grip creeps. On that set, with a 6 N pull and 5 tuning tries each: cube 3, can 4, sponge 2 with touch; 4, 4, 1 blind. If the judged kitchen is softer than robosuite's own objects, expect less.
- **The shape is told by name**, and so is its size. The place is off by exactly the stated error in a random direction, the worktop height by up to 1 cm, the yaw by up to 0.1 rad.
- The robot is placed near the stance `hands.stance()` asks for: up to 3 cm short and 2 cm to the side. No walking is involved. Things lie 9 to 19 cm behind the front edge, one at a time, on a bare counter.
- **The counter is intangible until the arms are folded**, because hands hanging at the sides of the reset pose would start inside it.
- "Kept" means the lowest point stayed 8 cm above the worktop for 2 s (3 s with the pull), within 30 s, without a fall. A typical lift is held 8.5 s after it starts.
- Seeds 0 to 19 were used for tuning. The table's seeds 100 to 109 were opened once, for the frozen code (and the 0.65 Nm check above).
- `kit/kitchen/g1_senses.py` changed at 13:06 while I worked on a copy. Only the lidar changed there, which these skills do not use.

## What failed, and why

1. **Touch first made things worse** (mug handle 7 of 10 with touch, against 25 of 25 lifts of all shapes blind on the early tuning set). It stopped the fingers at the first two-sided touch, while the handle was still turning between them, and ramped the grip up from almost nothing. Now closing ends when the joints stand still and touch may only add force to the blind grip: 19 of 20 on the same kind of placement.
2. **A correction wound up at an unreachable point spoiled the next reaches** by 48 mm. It now drains while the target is out of reach.
3. **The forearm met the robot's own belly** at points near the middle and less than 34 cm ahead. Turning the hand inwards (`side_on`) cured it for side-on reaches: from 176 to 180 of 180. The remaining miss is a palm-down reach across the middle at the same place. Self-contact is not in the solver.
4. The upper arm still brushed the counter in some reaches, once with 338 N. The elbow is lifted only with the freedom the hand leaves.
5. Thumb torque (1.4 Nm) caps the grip. The sponge loses to an 8 N pull in 39 of 40 tries, whatever the senses.
6. Flat things held between fingertips creep out, so they are rolled on top of the fingers after 4 cm of lift.
7. The one fall in all lifts was blind: the pull took the bar, and the robot went down during its second try. I have not traced why.

## What I would do next

1. Take the place from `grow/senses/near.py` (its middle of a loose thing is off by 10 mm median, 25 mm at the 90th percentile) and test with the shape unknown.
2. Run the lifts in a judged kitchen, where contact settings and clutter are not mine.
3. Add the trunk and upper arms to the reach solver as things to avoid.
4. Use touch to correct the place after a miss, not just to hold. The old body's log shows the same gap: 59 of 60 cabinet misses closed on air at the same step, and the next try used the same place. My retries search in a fixed ring instead.
5. Levers and bars: roll the hand by 0.8 rad for force, as the engineers' board advises, and hold with a pinch, not a hook. Untested here.
