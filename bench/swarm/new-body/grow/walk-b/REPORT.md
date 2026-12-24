# walk-b: model-based stepper with learned corrections

Method: an inverted-pendulum stepper (foot placement from the capture point, numerical leg IK, gravity and centre-of-pressure feed-forward) decides at 50 Hz. A small network, trained with PPO, corrects joint targets, footholds, step timing and the choice of first leg. Everything is computed with the stance leg mirrored to the left, so the walk is exactly symmetric.

**About the clock.** Times are UTC on 24 Dec 2026 and are the save times of the log, weight or result file named beside them. Earlier versions of this report carried times I had estimated, some of them later than the file itself; those were wrong and are gone. "Samples" is the reliable measure of training; the trainer's own minutes also count spells when it was paused for a bench. Lines marked (screen) were read from the terminal and not saved to a file, so treat them as notes.

| Saved | Samples | What |
|---|---|---|
| 12:05 `tuned0.json`, 12:08 `tuned.json` | 0 | Stepper alone, 17 constants tuned by CMA-ES on the batch: 90% of 6 s trials without a fall over ten commands |
| (screen) | 0 | Stepper alone, judged world, from standing: push 2/8, walk 3/9 |
| 12:22 `run1` | 2.9 M | Walk 9/9, mean error 0.051, push 2/8 (screen). Weak shoves only so far; shoves then grew four times faster |
| 12:56 `w2.npz` | 12.3 M | Push 7/8, walk 9/9 from standing; 450 N 10/16, 600 N 0/16 (screen). The batch said 15/16 and 7/16. With self-contact off, the judged world agreed with it much better: thumbs and wrists strike the hips and knees cross, which `rig/batch.py` leaves out. Those contacts were added to training |
| 13:15 `bench3.json` | 16.7 M | First official bench from the floor (getup-2, then this walk): push 5/8, walk 9/9 |
| 13:20 to 14:33 | | No training: the session was interrupted |
| 14:46 `bench_4a.json`, 14:47 `judge_4a.json` | 21.1 M | Forearms level, thumbs folded, so hands clear the thighs. **Official bench: push 7/8, walk 9/9** (previous body 6/8, 9/9). From standing 7/8, 9/9, error 0.029; 450 N 12/16, 600 N 1/16. Kept in `shoves/` |
| 14:56 `run5` | 22.6 M | New input, a wanted stance. No robot ever arrived: feet landed 5 cm off, almost all of it a steady sideways bias |
| 15:12 `w6.npz` | 26.5 M | Wider bias correction, lenient start, and planted feet held where they stood down: 16/16 stances inside 1 cm and 1 degree, median 6.4 s; 8/16 pulls held (screen) |
| 15:33 to 15:36 `bench_7a`, `stance_7a`, `stop_7a`, `judge_7a` | 31.9 M | Official bench 8/8, 9/9. Stances 32/32 reached, 24/32 inside 1 cm and 1 degree. But only 6/24 stops: training had taught it to keep stepping at zero velocity, since nothing in the reward asked for stopping. Stopping then became part of the stepper |
| 16:20 to 16:24 `bench_8a`, `stance_8a`, `stop_8a`, `judge_8a` | 38.3 M | A type error had stopped a run at its start and about 20 minutes passed before I looked. Then: bench 7/8, 9/9; 450 N 16/16; stances 26/32; pulls held 16/32; after a stop the feet crept for 3.6 s |
| 16:38 to 16:43 and 16:56 `results/final_8a/` | 38.3 M | Same weights, but the network's joint offsets fade to 20% once planted: they had been rubbing the feet along. Bench 7/8, 9/9; stops 24/24; stances 62/64 inside 1 cm and 1 degree; pulls held 55/64. From standing it missed the 1 m/s command by 0.159 against 0.15 allowed (walk 8/9) |
| 16:58 to 17:01 `results/final_9a/` | 41.3 M | **The version to use**, trained a little longer with that fade in place. Numbers below |

## The version to use: `walk.py`, `stepper.py`, `walk.npz`

| Test (judged world) | Result |
|---|---|
| Official bench from the floor, with getup-2 | push **7/8** (one 600 N shove fell), walk **9/9**. Previous body: 6/8, 9/9 |
| Same trials from standing | push 7/8, walk 9/9, mean error 0.042 |
| Shoves from 16 directions | 450 N 16/16, 600 N 1/16, 750 N 0/16 |
| Stances 5 cm to 2 m away, 64 random | 64 arrived; **61 with both feet inside 1 cm and 1 degree**, worst 1.01 cm and 1.04 degrees; median 0.83 cm, 0.38 degrees, 4.3 s; no falls |
| 15 N pull on one wrist for 3 s on that stance | 60/64 held: no step, feet moved under 1 cm (median 0.6 cm); no falls |
| Stop after walking, 8 commands x 3 phases | 24/24 stop and stay still to the end of 10 s; still after a median 0.39 s, 20/24 within 0.5 s, all within 1 s |
| Tick | 0.29 ms on average |

Use: `w.tick(state, vel)` or `w.tick(state, stance=[x, y, yaw])`, where the stance is the midpoint between the **soles** in the world and the soles end 25 cm apart. A sole's centre is 3.5 cm ahead of the ankle joint. `w.placed` says it stands there, `w.miss` gives the remaining error in metres and radians. The walk states all 43 joints: it folds the thumbs and holds the arms.

## Limits
- walk-a is much stronger on hard shoves (its report: 600 N 10/10). Take this one for stances and stopping, not for shoves.
- The arms are the walk's own. Nobody else's arm targets, and no reaching pose, were trained or tested with it.
- Under a pull the feet still turn by a few degrees even when they do not step.
- Arriving takes about 4 s, much of it small correcting steps. Letting each foot learn its own bias was tried to cut that and made it worse (12/32 arrived, not saved to a file).
- Position, velocity and heading come from the simulator's true pelvis state. Training noise on position was only 1 mm, so 1 cm is not proven with an estimator.
- The final choice was between two checkpoints on these same tests, so expect slightly worse on new ones.

## Next
Train with someone else's arm targets, then test inside the current body. Shorten the correcting steps.

Trainer: `train.py` (PPO, 1,024 robots), `env.py` (reward, contacts, forces), `cma.py` (stepper constants). Reward terms, curriculum and run history: `walk.json`. Judges: `judge.py`, `judge_stance.py`, `judge_stop.py`.

## Inside the full body

Tested on a copy of body-v5: far more exact feet, but no gain on counter to sink (25 of 28 against 26) and slower, so not merged. Weights that accept someone else's arms, and all results: [in-body/REPORT.md](in-body/REPORT.md).
