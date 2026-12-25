# Unlock an iPad from the camera images

**The frozen body, unchanged, unlocked 150 of 150 held-out tablets from the benchmark's own pictures** (seeds 6000000 to
6000149, no touch). Best policy trained on demonstrations: DP-C, 52.0. Median time 6.7 s. With touch, on the same seeds: also 150 of 150.

**Best published method:** [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026) scores 100 here, and 99.3 in the harder `rand-full` setting (best trained policy there: 32.7). A coding agent writes its programs, without demonstrations. It is told less than we are: uncalibrated cameras, no object shapes, no simulator labels.

| | no touch | touch |
|---|---:|---:|
| told the positions, exact / camera-like (seeds from 4000000) | 100 / 100 | 100 / 100 |
| **from images** (seeds from 6000000) | **100** | **100** |

**Closer to the published setting, not the same.** Our eye learned from 9,000 simulator pictures with exact labels, and it
knows the tablet's shape and where the fixed camera stands. The trained policies had neither. They learned from 100 human
demonstrations, which we did not use. Our body's code was also written for this one task.

## What the eye sees

One fixed camera and the two wrist cameras, 640 x 640, a set every 6 ticks (0.12 s), used 4 ticks (0.08 s) after it is taken.
On 12 practice episodes, all won:

| | position error, median / 95% | angle error, median / 95% |
|---|---:|---:|
| tablet | 0.5 / 2.0 mm | 0.2 / 0.9 deg |
| stand | 7.0 / 30.8 mm | 1.4 / 4.1 deg |
| table height | 1.6 / 4.2 mm | |

All ten buttons follow from the one tablet pose, so they are wrong together, unlike in the camera tier.
The stand is mostly hidden behind the tablet. The body does not need to know where it is: it only uses the stand's apparent
motion to decide that its eyes are noisy.

**One change to the eye:** the middles of the ten printed digits are marks, next to the usual eight points on the outline
(`PRINTED` in `kit/pixels.py`, used for this task only). It was made before the first training run, so we did not measure
what it was worth. The wrist cameras see the digits large and sharp while the finger types.

## Checked

- The tablet was off its stand and gripped by thumb and two or more fingers at every digit in 20 of 20 episodes, seeds
  6000000 to 6000019 (`held.py`, judged from simulator contacts).
- Practice: 20 of 20 on seeds 0 to 19 and 12 of 12 on 90000 to 90011. Body and eye were hashed (`FROZEN-PIXELS.sha256`) and
  pushed before the held-out seeds were played.
- The touch run was cut off by a machine shutdown after 76 episodes, all won. The other 74 were played afterwards with the same
  body and eye. No seed was replayed after a loss, because there was none.
- With 100% either way, these runs cannot show whether touch helps.

## Cost

28 minutes to gather, 35 to train, and about 100 s of one CPU core per episode, nearly all of it drawing.

    python kit/run.py bimanual_unlock_ipad/body.py bimanual_unlock_ipad --eyes pixels --seeds 6000000:6000150

## The harder setting, `rand-full`

The fixed camera is moved by up to about 70 degrees, and the lights and table top change. **The same body, still unchanged, unlocked
150 of 150** (seeds 8000000 to 8000149, no touch). PyRUA-Dex scores 99.3 and the best trained policy 32.7. A gap of 0.7 points is within chance,
so this is level with PyRUA-Dex, not ahead of it, and it is told less than we are, as above.

The eye was trained again for this (`eye-full.npz`: 12,000 pictures, 45 minutes, starting from the normal eye). It is not told where the moved camera
stands. On 12 practice episodes, all won:

| | position error, median / 95% | angle error, median / 95% |
|---|---:|---:|
| tablet | 0.6 / 4.9 mm | 0.2 / 1.7 deg |
| moved camera | 8.8 / 17.7 mm | 0.3 / 0.5 deg |
| table height | 3.9 / 36.8 mm | |

- The table height error was measured before the kit's fix for misread table marks (commit 866812b). The 20 practice episodes (20 won) and
  the 150 above were played with the fix. The body uses the table height only to choose how high to hold the tablet.
- The body keeps updating the tablet's position until it closes its hand, so a poor first look is corrected on the way.
- The tablet was off its stand and in the grip at every digit in 20 of 20 episodes, seeds 8000000 to 8000019.
- Body, eye and kit were hashed (`FROZEN-FULL.sha256`) and pushed before the held-out seeds were played. Touch was not tried here.

    python kit/run.py bimanual_unlock_ipad/body.py bimanual_unlock_ipad --eyes pixels --full --seeds 8000000:8000150
