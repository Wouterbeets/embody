# pinch_tongs from the camera images

**150 of 150 won** on held-out seeds 6000000 to 6000149, run once, with body and eye frozen and pushed first (`FROZEN-PIXELS.sha256`).
Best policy trained on demonstrations: 57.3 (DP-C). Median win: 10.5 s of the 20 s allowed.

**Best published method:** [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026) scores 100 here, and 91.3 in the harder `rand-full` setting (best trained policy there: 28.7). A coding agent writes its programs, without demonstrations. It is told less than we are: uncalibrated cameras, no object shapes, no simulator labels.

The body is `body.py`, unchanged from the pose tiers. All it knew about the scene (both tongs poses and the table height) came from the
benchmark's four pictures: front, left, right and wrist. The finger and arm joint readings are the robot's own.

## With touch
**Also 150 of 150**, on the same seeds. Every episode took exactly the same number of steps as without touch, so the fingertip readings never changed
what the body did. It only uses them to confirm that thumb and fingers are pressing, and here they always were. Touch neither helped nor hurt.

This run was interrupted after seed 6000071 and finished later the same day, on seeds 6000072 to 6000149; no seed was scored twice. Seeds up to 6000071 have
only the log (`results/pixels-confirm-touch-part1.log`). In between, `../kit/pixels.py` and `../kit/worlds.py` were updated for other tasks (gathering
practice pictures, training, and a new `--every` option left at its old value), so those two no longer match `FROZEN-PIXELS.sha256`. Body and eye do.

## Still not identical to the published setting
- The eye was trained on simulator labels: 9,000 pictures from 450 practice episodes played by our own body. The trained policies had no such labels.
- It knows the shape of the tongs and where the fixed cameras stand.
- It takes a set of pictures every 6 ticks and gets the answer 4 ticks later, on simulated time. On this machine one set takes about a second, nearly all of it drawing.
- The trained policies had 100 human demonstrations. We used none.

## How well it sees
Trained for 35 minutes on 4 CPU cores, starting from the weights of the hammer task's eye (`../hammer_nail/eye.npz`).
On 12 practice episodes it had never seen:

| | median | 95th percentile |
|---|---:|---:|
| fixed half of the tongs | 1.1 mm, 0.8 deg | 2.8 mm, 2.4 deg |
| moving half, angle | 0.8 deg | 2.4 deg |
| table height | 0.2 mm | 0.9 mm |

The moving half's position reads 7 mm off (median) only because its origin lies half a metre from the tongs, so a small angle looks like a large shift.
The wrist camera is by far the worst of the four (marks 1.1 cells off against 0.1 to 0.2). Three fixed cameras are what keep the tongs in sight around the hand.

## Practice
The unchanged body won 12 of 12 in `check`, then 20 of 20 on seeds 0 to 19.

`body_pixels.py` reads the opening from the 16 finger joints once it is squeezing (`feel.json`, from `fit_feel.py`). It also won 20 of 20, about 1.5 s faster,
but there was nothing left to fix, so the unchanged body was the one frozen. It matters when the eyes are truly blocked. In the `covered` pose tier:

| practice seeds | body.py | body_pixels.py |
|---|---:|---:|
| covered | 35 (60 seeds) | 100 (30 seeds) |
| covered, twice the camera error | not run | 93.3 (60 seeds) |

The seed sets differ between the two columns. `feel.json` was fitted to the simulator's true opening on seeds 5000 to 5059.

The JSONs say `dev` because the seeds were passed by hand.

## With a moved camera, other lights and other table tops (`rand-full`): 86 of 90, PARTIAL

**Unfinished.** 150 held-out episodes were planned (seeds 8000000 to 8000149). The run was stopped after 90 because the project was being wrapped up, not because of the score.
Body, eye and kit were frozen and pushed first (`FROZEN-FULL.sha256`). The body is the same file as before; only the eye is new (`eye-full.npz`).

| `rand-full`, from images, no touch | success |
|---|---:|
| ours, first 90 of 150 (seeds 8000000 to 8000089) | 95.6 (95% interval 89 to 98) |
| PyRUA-Dex, best published | 91.3 |
| best policy trained on demonstrations (DP-C) | 28.7 |

With 90 episodes this is not a clear win over PyRUA-Dex. Median win 10.8 s, no errors. The four losses are seeds 8000032, 8000034, 8000055 and 8000081; their causes were not looked into.
All four first missed the same bet, opening the tongs in the air (tick 252 to 306), and none recovered in time.

**Practice.** `check` won 11 of 12 and seeds 0 to 19 won 20 of 20, both before the table fix below. The loss (seed 90006) was the body's, not the eye's: poses were
a few millimetres off, the tongs rolled in the grip, were set down, and the second grasp got stuck.
Replaying seed 4 and the 12 check seeds with a first version of the table fix gave 12 of 13, with the same loss.

**The table fault.** In seed 4 one misread table mark behind the wrist camera moved the table height by 13 cm for the rest of the episode, and `check` showed errors up to 40 cm.
The click_mouse work fixed the same fault in `kit/pixels.py` first (commit 866812b5), and that fix is what was frozen. On the recorded looks of seed 4 it brings the worst error from 128 mm to 6 mm.

**How well it sees** (12 `check` episodes, median and 95th percentile): fixed half 1.7 and 4.2 mm, 1.2 and 4.9 deg; moved camera placed to 8.8 and 47.7 mm; table 1.8 mm median.
The eye trained for 45 minutes on 12,000 pictures from 474 practice episodes, starting from `eye.npz`. The differences from the published setting listed above hold here too.

**Next step.** `kit/pixels.py` has changed since, so check out commit 8515a2cc, which holds the frozen files, and score the missing seeds, about 1.5 hours on 4 cores, then add the rows to `results/pixels-full-confirm-PARTIAL.json`:

    python ../kit/run.py body.py pinch_tongs --confirm --eyes pixels --full --seeds 8000090:8000150 --out rest.json

After that, record the four losses and see whether they are the roll and stuck regrasp seen in practice. If so, the regrasp is the reflex to patch, scored on new seeds.
`rand-full` with touch was not run.
