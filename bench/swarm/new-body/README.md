# New body: grown from notes, with better sensors

The second regrowth of the G1 kitchen body. The previous body (`bench/kitchen60`) was distilled into prose, its code and weights were sealed away, and a new body starts from a blank `motor.py` with news of four extra senses.

**Stopped on 25 December 2026. Start with [RESULTS.md](RESULTS.md)**: all eight tasks in one visit in 7 of 12 practice kitchens (version 11); the comparison with the previous body was **not** run. The sections below are the history.

- `notes/`: all the new body inherits. Start at `notes/INDEX.md`.
- `blank/`: the blank starting body.
- `rig/`: plain-floor simulator, CPU training batch and the fixed bench.

- `body/`: the new body so far. Version 12 gets up and does all eight kitchen tasks (drawer open and closed, faucet, coffee, microwave door and button, cabinet, counter to sink) with its own trained eye, and sweeps a loose thing into the sink. Earlier versions are in this folder's history.
- `grow/`: each grown part with its trainer and report. Weights in use are in `body/`.

## Result so far, 24 December 2026

`python rig/bench_loco.py --body body`: 37 fixed trials on a plain floor with the kitchen's robot, each starting flat on the back. One run per body.

| | Previous body's policies | New body, version 1 |
|---|---:|---:|
| Get up, open floor | 12/12 | 12/12 |
| Get up beside counters | 8/8 | 8/8 |
| Shoves of 0.1 s, 150 to 600 N | 6/8 | 8/8 |
| Walk to command | 9/9 | 9/9 |
| Median time to get up | 1.68 s | 1.66 s |

Trained on 4 CPU cores without a GPU: getup 73 minutes and 22 million decisions, walking 72 minutes and 42.5 million, side by side on two machines. The previous body reached its final getup and walking 67 minutes after a blank start, on an RTX 4090. The growers could see this bench while training, the previous body never saw it. So the 37 trials favour the new body; its reports also give fresh trials.

Known weak points: after a limp drop from random poses it got up in 22 of 24 trials and kept standing in 20. 

First look at real RoboCasa kitchens (8 kitchens, 9 s each, getup only): standing at the end in 8 of 8, but it sank back at least once on the way in 4 of 8. There the soles touch the cabinet front, which training never showed it. The bench's new `front` trials reproduce this: 6 of 12.

## Version 2: first task, plain kitchen only

Counter to sink, from flat on the back to the 500-tick hold, in `bench/swarm/sensors/plain_kitchen.py` (flat walls and boxes):

| Kitchens | Held | Falls |
|---|---:|---:|
| Seeds 70-79, first run, by the grower | 10/10 | 0 |
| Seeds 80-89, first run, rechecked on another machine | 9/10 | 0 |

Median 14.8 and 15.7 s. The miss is a banana that rolled away, the known weak spot. The 37 bench trials still all pass.

**Two things here are given, not earned.** The object detector is a stand-in that reads the true scene and adds noise, and the pelvis position is the simulator's own. In real RoboCasa kitchens version 2 has no detector yet, so it holds no task there. One 20 s look (kitchen 21): up after one fall, then standing with nothing to do, its pelvis sinking slowly from 0.73 to 0.69 m. That sinking is unexplained.

To rerun: `python grow/nav-tasks/bench/bench_tasks.py --body body --seeds 80-89 --seconds 60 --sensors ../sensors --jobs 3`, with `G1_XML` pointing at menagerie's `g1_with_hands.xml`.

## Version 3: getting up with a cabinet at the feet

Only the getup network changed, retrained with a cabinet front at the soles. The bench now has 49 trials with the `front` kind.

| | Version 1 | Version 3 |
|---|---:|---:|
| Bench: cabinet at the feet | 6/12 | 12/12 |
| Bench: the other 37 trials | 37/37 | 37/37 |
| Median time to get up | 1.66 s | 1.58 s |
| Eight real RoboCasa kitchens, 9 s, getup only: standing at the end | 8/8 | 8/8 |
| Same kitchens: sank back at least once | 4/8 | 1/8 |
| Same kitchens: invalid ticks | 18 | 0 |

The kitchen comparison also includes version 2's new servo and planted stance, so not all of it is the getup. In kitchen 27 it still rose, slid 25 cm backwards and sat down once. The grower's own fresh trials are less flattering than the bench: about 1 in 7 open-floor rises and 1 in 4 wedged ones sink back once.

Counter to sink with version 3, plain-kitchen seeds 90-99, first run: 9/10, no falls, median 17.2 s. The miss is a carton. Over the three sets of fresh seeds that is 28 of 30, with the stand-in detector and the simulator's pelvis position.

## Hands (a grown part, not in the body yet)

`grow/hands/` lifts single objects off a bare counter, from planted legs, told the object's shape and a place that is 2 cm wrong. No training, numpy only.

| Senses on, 50 lifts each | Place 2 cm wrong | Place 4 cm wrong |
|---|---:|---:|
| Touch and wrist cameras | 50 | 45 |
| Wrist cameras only | 49 | 42 |
| Touch only | 46 | 28 |
| Neither | 38 | 29 |

Rechecked on another machine with new placements: 19 of 20, no falls; the miss is the thin bar. So the wrist cameras are the upgrade that pays here, and touch adds little unless the camera is missing or the object slips. Not tried in a real kitchen, after walking, or with the shape unknown. Every caveat is in `grow/hands/REPORT.md`.

## Version 4: the other getup network

Two growers trained getting up separately. The second one to finish is better, and is now in the body. Both ran the same 200 starts, used for training by neither. "Clean" means up without ever sinking back, and no fall in the next 3 s.

| Clean rises, 40 starts each | Version 3 (`grow/getup-2`) | Version 4 (`grow/getup`) |
|---|---:|---:|
| Open floor | 34 | 40 |
| Beside counters | 38 | 36 |
| Wedged, 23 to 32 cm from a box | 29 | 29 |
| Cabinet at the feet | 39 | 40 |
| Dropped limp from random poses | 28 | 40 |
| **All** | **168/200** | **185/200** |

Bench 49/49, median 1.46 s. In the same eight real kitchens it sank back in none (version 3: one), with no invalid ticks. Wedged starts stay the weak spot. Joints peak at 1.1 to 1.5 times their rated speed, which the simulator allows and a real robot would not.

Counter to sink on plain-kitchen seeds 90-99, the same ones version 3 ran: 8/10 against 9/10, no falls, median 12.9 s against 17.2 s. A banana and a carton are missed.

## Version 5: the sink task in real RoboCasa rooms, with a stand-in eye

New: planted legs that no longer sink (3 mm over 60 s), turning to face the sink, a steadier counter edge, and no idling after a miss. Getup and walk are unchanged; bench 49/49.

Counter to sink, floor to 500-tick hold, seed 777, 60 s, one visit per room, none of them used before that run:

| Rooms | Run by | Held | Falls after standing | Median |
|---|---|---:|---:|---:|
| 13-17, 19-23, older code | grower | 4/10 | 0 | 15.5 s |
| 25-29, 31-35 | grower | 9/10 | 0 | 12.0 s |
| 37-41, 43-47 | recheck on another machine | 7/10 | 0 | 11.7 s |

So the present code held 16 of 20. The recheck's misses: 37 (a beer, swept twice, ends beside the basin), 41 (a tangerine that ends 0.8 m along the counter), 43 (an ice cube; the body kept walking to new goals and never swept, 14 invalid ticks).

**The eye is still a stand-in** that is told true places in view, with noise and lost sightings, and the pelvis position is the simulator's. Without a detector this body holds nothing in the judged runner. These numbers are not comparable with the previous body's kitchen score.

## Open drawer with the trained eye, in the scoring runner

`grow/fixtures/open-drawer/`, not merged into the body yet. One visit each from the floor, seed 777, lidar on, handle found by the trained eye (first weights, now `body/eye.npz`, sha256 9e181860087a60b2).

| Kitchens | Run by | Held | Falls | Median |
|---|---|---:|---:|---:|
| 1-5, 7-11, tuned on | grower | 10/10 | 0 | 13.2 s |
| 37-41, 43, 44, 46, new to this skill | recheck on another machine | 7/8 | 0 | 13.1 s |

Kitchen 43 was not held within 35 s. The eye was trained on pictures of some of these kitchens, so they are new to the skill, not to the eye. The recheck needed one missing helper function put back into the copied `getup.py`. The pelvis position still comes from the simulator, as it did for the previous body.

## Version 6: open and close drawer in the body, and a better getup

The body now takes its task from the state, switches when it changes, and finds drawers with the trained eye. Checked in the scoring runner, seed 777, lidar on, in kitchens the drawer skill was not tuned on:

| Kitchens | Tasks listed | Result | Falls |
|---|---|---|---:|
| 45, 47, 49-52 | open, close drawer, 60 s | both held in 3 of 6 (49, 50, 51) | 0 |

In kitchen 50 the close-drawer scene starts with the task already true, so that one was given. With the earlier eight kitchens, open drawer was held in **10 of 14** new ones. The misses in 45, 47 and 52 have three causes: something beside the handle holds the hand off; the body cannot reach its place; the bar slips out during the pull. In all three the retries repeat the first try. Those three failed the same way with the skill's own body, so merging is not the cause. In the grower's all-task visits (kitchens 2 and 4, tuned on) the body passed both drawer tasks and stopped at the faucet, which has no working skill yet.

The getup is a new version that also spares the joints. Fresh starts, clean rises:

| Starts | Version 4 and 5 | Version 6 |
|---|---:|---:|
| Set A, 200 starts, run by the grower | 185 | 193 |
| Set B, 200 other starts, recheck | not run | 190 |
| Peak joint speed over rated, median by kind of start | 1.02 to 1.13 | 0.82 to 0.93 |

In the eight real kitchens used for every getup version it rose without sinking back in 8 of 8, 5 s each, no invalid ticks. Bench 49/49. Extra senses did not help getting up: 97 of 100 with lidar and touch, 96 without.

## Version 7: faucet, a better eye, and lidar that arrives

**A correction first.** Until 24 December, 20:45 UTC, `kitchen/visit_senses.py` gave the body the lidar file's path outside its jail. The body could not open it, so every scoring-runner result above that says "lidar on" was in fact made **without lidar**: the eye guessed its distances from the picture. The previous body's scores are not affected; it uses the head camera only. The runner is fixed.

Version 7 has the eye's second weights, working lidar and the first faucet skill. Scoring runner, own eye, seed 777, 70 s for three tasks in a row:

| Kitchen | Open drawer | Close drawer | Faucet | All three by | Falls |
|---|---|---|---|---:|---:|
| 40 | held | held | held | 36.2 s | 0 |
| 49 | held | held | held | 35.5 s | 0 |
| 51 | held | held | held | 41.5 s | 0 |
| 38 | missed | blocked | blocked | | 0 |

None of these was used to tune the faucet. Kitchens 45 and 52 still miss open drawer (32 s each). Bench 49/49.

## Version 8: coffee, and skills in phases

The skills now have one form ([SKILL-FORM.md](body/SKILL-FORM.md)): each phase is a bet with what it expects, what voids it and how long it may take, and a missed phase leaves one log line with its name, reason and numbers. The next try changes the way, the hand or the distance.

Scoring runner, own eye and lidar, seed 777, 90 s for four tasks in a row. Seconds are for each task:

| Kitchen | Open drawer | Close drawer | Faucet | Coffee | Falls |
|---|---:|---:|---:|---:|---:|
| 49 | 14.3 | 11.4 | 11.3 | 11.6 | 0 |
| 50 | 13.8 | 1.0 | 18.7 | 13.0 | 0 |
| 38 | 23.9 | 20.6 | missed | blocked | 2 |
| 40 | 13.2 | 9.9 | missed | blocked | 1 |

Kitchen 38's drawer, missed by version 7, holds. Kitchen 40's faucet, held by version 7, is lost: the lever is very short and close to the spout, and the hand sweeps past it. In kitchen 50 the drawer to close was already shut. Bench 49/49.

## Version 10: all eight tasks in one kitchen

All skills merged, with the mend from patch drill 1. Scoring runner, own eye, lidar only, seed 777, 300 s. **Kitchen 1 held all eight in 134.6 s, no falls:**

| Drawer open | closed | Faucet | Coffee | Microwave door | button | Cabinet | Counter to sink |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 13.6 | 10.0 | 12.9 | 12.3 | 19.1 | 9.9 | 42.3 | 14.4 |

Kitchen 3 also held all eight, in 180.5 s with one fall. Kitchen 32 held six, then stopped at the cabinet: the eye read the door's facing the wrong way round, and the robot searched behind its back for the last 200 s. All three are practice kitchens. Bench 49/49.

**Version 11** (in `body/`) mends that: a half turn is dropped, and a look that finds nothing changes the view and is logged as a miss. It also tells a pair of doors from a single one, and picks things up with the wrist camera before it tries to push them. Bench 49/49. Its kitchen visits, with touch, lidar and wrist cameras on, are running.

## Patch drill 1: a fresh agent mends a saved failure

A fresh agent that had never seen this code got the body, the one-page skill form and the saved log of one failure: kitchen 28, coffee missed. It was told to mend the cause, not the kitchen.

| | |
|---|---|
| Start to cause found | 6 min |
| Start to final patch | 10.5 min, two rounds (a second fault hid behind the first) |
| Size | two files, three code lines and one log field |
| Afterwards | coffee holds in 28 (11.9 s, first press) |
| Regression checks | coffee in 25 and faucet in 34 still hold; microwave not run |

The place finder hid the real button because it lay more than 0.5 m aside in the first view, and settled for a ghost with 2 votes. Then the finger took the arm's settling for a touch. What slowed the agent: the log names only the winner among the eye's candidates, not the others or why they were dropped. One visit per check, one seed. An earlier start of this drill was cut off after a few minutes and begun again with a new agent. [Report, log and diff](patch-drill-1/).

## Six tasks in a row

Version 9 plus the cabinet and a fetch by hand from counter to sink, without the microwave, 200 s: kitchen 1 held all six in 199.3 s, kitchen 34 held five and missed the sink. No falls. In both the faucet was slow (110.9 and 43.6 s). In 34 the eye's first place was 10 cm off. Both are practice kitchens.

## Version 9: all four fixture tasks in a row

The finished drawer skill, faucet and coffee version 3, retries that change hand or distance, and two getup networks that take turns. Scoring runner, own eye and lidar, seed 777, one visit each:

| Kitchen | Open drawer | Close drawer | Faucet | Coffee | All four by | Falls |
|---|---:|---:|---:|---:|---:|---:|
| 25 | 12.7 | 10.9 | 11.9 | 10.8 | 46.3 s | 0 |
| 32 | 12.3 | 1.0 | 12.0 | 13.4 | 38.7 s | 0 |
| 34 | 12.3 | 9.5 | 15.5 | 16.3 | 53.5 s | 0 |
| 43 | 20.3 | 1.0 | 12.0 | 10.6 | 43.8 s | 0 |

**These are not fresh kitchens:** each skill had been tested in them alone, and the drawer was fixed on 25 and 43. A closing in 1.0 s says nothing about the skill: the drawer was shut from the start. The body reads its own position from the simulator, as the previous body did. Two earlier starts of 25 and 32 were cut off by lack of memory and run again. Bench 49/49.

**Three kitchens no skill had seen**, first visit each, same settings:

| Kitchen | Open drawer | Close drawer | Faucet | Coffee | All four by | Falls |
|---|---:|---:|---:|---:|---:|---:|
| 55 | 49.7 | 1.0 | 16.8 | 11.2 | 78.8 s | 0 |
| 56 | 12.5 | 9.4 | 13.0 | 19.2 | 54.1 s | 0 |
| 58 | 12.5 | 10.8 | 10.9 | 12.7 | 46.9 s | 0 |

The first start of 58 was killed for lack of memory before it had a result, and was run again.

**The second walker (`grow/walk-c/round2`) in the same body** also held all four in 25, 32, 34 and 43, but took 89.4, 77.7, 43.7 and 70.0 s, against 46.3, 38.7, 53.5 and 43.8 s, and fell twice in 32. It withstands shoves far better on the bench; here that brought nothing, so the first walker stays. One visit per kitchen, so the difference is a hint, not a measurement.

## Faucet and coffee, third version

Ten kitchens chosen beforehand and never tuned on (25, 26, 28, 31, 32, 34, 37, 38, 43, 44), one visit each with one task, own eye and lidar in the scoring runner, seed 777, 45 s: **faucet 8 of 10, coffee 9 of 10, no falls.** Both missed kitchen 28; the faucet also missed 37. Short levers close to the spout (14, 28, 40) are still open. Details in [the grower's report](grow/fixtures-3/REPORT.md), code in `grow/fixtures-3/v3/`.

The scoring world's rescue after three invalid ticks lowers a standing robot to 0.55 m, which can throw it. We leave that as it is, because the previous body was scored with the same rule.

## Three walkers

| | walk-a (in the body) | walk-b | walk-c |
|---|---|---|---|
| Method | network, PPO | stepping model plus small network | network, off-policy |
| Decisions, minutes of training | 42.5 M, 72 | 41.3 M | 35.0 M, 194 |
| Bench from the floor, push and walk | 8/8, 9/9 | 7/8, 9/9 | 8/8, 9/9 |
| 600 N shoves while standing (own tests) | 89/100 | 1/16 | 100/100 |
| Stands on a wanted spot within 1 cm and 1 degree | not built | 61/64 | not built |
| Stops still after walking | no, steps on the spot | 24/24 | not tested |

walk-c was tried in body version 5: bench 48/49 against 49/49, and counter to sink on 14 new plain kitchens 11 against 13. That is no real difference, so walk-a stays. walk-b is weak against shoves but lands its feet where they are wanted, so it is a candidate for the last metre before a task. It was then tried in body version 5 for the last half metre (`grow/walk-b/in-body/`). The feet landed far more exactly: sideways error 0.2 cm instead of about 4, turn 0.4 degrees instead of about 4 at worst. Counter to sink did not gain: 25 of 28 against 26 of 28, and 1 to 2 s slower, no falls. So it is not merged. A task that needs exact feet, such as a button, is untested.

## Built for patching

The swarm's core principle, optimise for patchability and not just score, now stands in the growers' common rules (`briefs/0-COMMON.md`): a contract per phase as data, clean hand-offs, sensing apart from moving, failures that name their phase and numbers, and a one-minute test per skill with its saved failures. Version 6 is not there yet. Its bet loop checks expectations and time limits, but the skills inside it report only a status and a reason, and their retries repeat.

To be measured, not claimed: once the skills are merged, a fresh agent gets one saved failure and the body's folder. We count the minutes until that failure passes, the lines changed, and how many other tests break.

## The final comparison, fixed before the new body's first visit

Kitchens 6, 12, 18, ... 60, seed 777, 900 simulated seconds, eight tasks in a fixed order. A task that is not done blocks all later ones. The previous body's scores are in (`kitchen/champion/`): **54 of 80 tasks held, all eight in 4 of 10 kitchens** (6, 36, 48, 54).

| Kitchen | 6 | 12 | 18 | 24 | 30 | 36 | 42 | 48 | 54 | 60 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Previous body, held of 8 | 8 | 0 | 4 | 6 | 6 | 8 | 0 | 8 | 8 | 6 |

- The new body is frozen and committed here before its first visit. One visit per kitchen; no rerun unless the machine fails, and any rerun is reported.
- Main score: tasks held of 80, with the new senses on. Second: kitchens with all eight held.
- The same body is also run with the head camera only, in the unchanged runner. That separates what the sensors add from what the regrowth adds.
- The previous body had visited 6 and 54 before, so both totals are also given without them (previous body: 38 of 64).
- One visit per kitchen is little. A difference of a few tasks is not a finding.
