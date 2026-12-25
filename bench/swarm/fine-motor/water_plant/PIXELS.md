# water_plant from the camera images: 150 of 150

The same body as in [REPORT.md](REPORT.md), not one line changed, played from the pictures DexJoCo gives its policies
(front, left, right and wrist camera, 640 x 640). Every bottle, trigger, plant and table reading comes out of those pictures through `kit/pixels.py`.

| success %, `rand-obj` | episodes | |
|---|---:|---|
| **this body, camera images, no touch** | 150 | **100** |
| this body, camera images, touch | 150 | 100 |
| PyRUA-Dex, best published, told less than ours | 150 | 92.0 |
| best policy trained on demonstrations, camera images (pi0.5) | 150 | 88.7 |

**Best published method:** [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026) scores 92.0 here, and 79.3 in the harder `rand-full` setting (best trained policy there: 75.3). A coding agent writes its programs, without demonstrations. It is told less than we are: uncalibrated cameras, no object shapes, no simulator labels.

No errors in either run, and no missed bets without touch. The median win takes 8.9 s of the 20 s allowed. 150 of 150 puts the true rate above about 97.5% (95% confidence).
Body, eye and kit were frozen together (`FROZEN-PIXELS.sha256`, pushed first) and run once per setup on seeds 6000000 to 6000149, in three blocks of 50.
The machine restarted during the second block with touch; that block was run again from its start. The 8 episodes it had finished were all wins.

**Not identical to the published setting.** Our eye was trained on simulator labels, and it knows each object's shape and where the fixed cameras stand.
The trained policies had neither. They had 100 human demonstrations, which we did not use. For moved cameras, changed lights and new table tops, see `rand-full` below.

## The eye

9,000 labelled pictures from 451 practice episodes (21 minutes on 4 cores), then 35 minutes of training from scratch on the CPU. 1.7 MB.
On 12 practice episodes it had not seen:

| part | median error | 95% of readings within |
|---|---:|---:|
| bottle | 0.6 mm, 0.5 deg | 3.9 mm, 4.7 deg |
| trigger | 0.7 mm, 0.7 deg | 9.6 mm, 10.7 deg |
| plant | 0.8 mm, 0.1 deg | 2.7 mm, 0.6 deg |
| table height | 0.3 mm | 1.3 mm |

Pictures are taken every 0.12 s and poses arrive 0.08 s later. The larger errors probably come once the hand covers the bottle; this was not split out.

## Why nothing had to change

- The body was tuned on made-up camera poses with a steady error of about 3 mm and 2 deg. The real eye's typical error is smaller.
- After the grasp the body needs little from the eye: roughly where the nozzle is, within a 17 cm circle, and whether the trigger moved.
- An episode costs about 140 CPU seconds, nearly all of it drawing the pictures.

## Touch: no gain, and a weak spot

All 150 episodes took exactly as many steps with touch as without. But in 47 of them the body decided the finger had slipped off the trigger
when it had not, and began to take the finger back. Each episode was won before the trigger came loose.
The eye was still reporting the trigger as not pulled, with the finger in front of it. The body believed the eye, and with touch on it waits only 0.3 s
before giving up on a pull, instead of 0.8 s. It uses fingertip force on the trigger only when told the bottle is hidden, which the image tier did not report.
A next version should let the fingertip's force overrule the eye here. A task that needed a longer pull would have failed on this.

## With a moved camera, other lights and other table tops (`rand-full`): 150 of 150

Still the same body. Only the eye is new (`eye-full.npz`), and it is never told where the moved camera stands.

| `rand-full`, from images, no touch | success % |
|---|---:|
| **ours**, 150 fresh episodes (seeds 8000000 to 8000149), frozen first | **100** |
| PyRUA-Dex, best published, told less than ours | 79.3 |
| best policy trained on demonstrations | 75.3 |

The median win takes 8.9 s of the 20 s allowed. No errors and no missed bets. 150 of 150 puts the true rate above about 97.5% (95% confidence).
It took 12,000 practice pictures (22 minutes) and 45 minutes of training, starting from the normal eye. All 32 practice episodes were won, so nothing was tuned.
The first attempt at the scored run was cut off by a machine stop after 12 episodes, all wins. It was run again from the first seed with the same frozen files, in six blocks of 25.

| on 12 practice episodes | median error | 95% of readings within |
|---|---:|---:|
| bottle | 1.5 mm, 1.0 deg | 3.6 mm, 3.8 deg |
| trigger | 2.1 mm, 1.4 deg | 8.7 mm, 7.1 deg |
| plant | 1.6 mm, 0.5 deg | 5.4 mm, 1.4 deg |
| the moved camera's own place | 10.6 mm, 0.5 deg | 44.1 mm, 1.9 deg |
| table height | 2.0 mm | 6.4 mm |

Typical errors are about twice those of the easier setting, and still within what the grasp forgives.

**Still easier than the published setting:** the eye learned from simulator labels under the same kinds of light and table top. It knows each object's shape,
where the two other fixed cameras stand, and the moved camera's focal length. PyRUA-Dex has none of that. Touch was not run here.

Files: `eye-full.npz`, `FROZEN-FULL.sha256`, `confirm-full.json`.
