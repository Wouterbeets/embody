# bimanual_photograph from the camera images: 150 of 150

The same body as in [REPORT.md](REPORT.md), not one line changed, played from the three pictures DexJoCo gives its policies
(behind the robot and both wrists, 640 x 640). The camera's pose and the table height come out of those pictures through `kit/pixels.py`.

| success %, `rand-obj` | episodes | |
|---|---:|---|
| **this body, camera images, no touch** | 150 | **100** |
| this body, camera images, touch | 150 | 100 |
| PyRUA-Dex, best published, told less than ours | 150 | 66.7 |
| best policy trained on demonstrations, camera images (DP-T) | 150 | 56.7 |

**Best published method:** [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026) scores 66.7 here, and 47.3 in the harder `rand-full` setting (best trained policy there: 23.3). A coding agent writes its programs, without demonstrations. It is told less than we are: uncalibrated cameras, no object shapes, no simulator labels.

No errors and no missed bets. The median win takes 5.3 s of the 20 s allowed. 150 of 150 puts the true rate above about 97.5% (95% confidence).
Body, eye and kit were frozen together (`FROZEN-PIXELS.txt`, pushed first) and played seeds 6000000 to 6000149, in blocks of 50.
The last touch block was cut off by a machine restart after 28 wins and no failures, and was played again from its start.

**Not identical to the published setting.** Our eye was trained on simulator labels, and it knows the camera's shape and where the fixed view stands.
The trained policies had neither. They had 100 human demonstrations, which we did not use. Moved views, changed lights and new table tops
(`rand-full`) are untested. As in the report, the body never finds the logo: aiming at the middle of its range always counts.

## The eye

7,056 labelled pictures from about 420 practice episodes (33 minutes on 4 cores), played by this body and an earlier version of it.
Then 35 minutes of training on the CPU, starting from hammer_nail's eye. 1.7 MB. On 12 practice episodes it had not seen:

| part | median error | 95% of readings within |
|---|---:|---:|
| camera | 0.5 mm, 0.4 deg | 3.6 mm, 1.4 deg |
| table height | 0.5 mm | 1.5 mm |

Pictures are taken every 0.12 s and poses arrive 0.08 s later.

## Two mistakes found in the kit first

- It used five views here because the scene contains front, left and right cameras. The benchmark never shows those to a two-handed policy.
  The same was true of `bimanual_hanoi`. Both now use the right three.
- The camera's own screen was drawn black. It now shows the live picture, and the one view compared matched the benchmark's image pixel for pixel.

Both were fixed before any picture used here was taken.

## Why nothing had to change, and what touch was worth

- The body was tuned on made-up poses with a steady error of about 3 mm and 2 deg, and practised at four times that. This eye's typical error is far smaller.
- Once the camera is held, its pose comes mostly from the arm's joints, which do not care what the hand covers. Those readings are exact here; real ones are not.
- Touch had no room to help: both runs are at 100, with the same median time.
