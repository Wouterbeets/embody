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
