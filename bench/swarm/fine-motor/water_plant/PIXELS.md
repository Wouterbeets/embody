# water_plant from the camera images: 150 of 150

The same body as in [REPORT.md](REPORT.md), not one line changed, played from the pictures DexJoCo gives its policies
(front, left, right and wrist camera, 640 x 640). Every bottle, trigger, plant and table reading comes out of those pictures through `kit/pixels.py`.

| success %, `rand-obj` | episodes | |
|---|---:|---|
| **this body, camera images, no touch** | 150 | **100** |
| this body, camera images, touch | 150 | running |
| best published, camera images (pi0.5) | 150 | 88.7 |

No errors and no missed bets. The median win takes 8.9 s of the 20 s allowed. 150 of 150 puts the true rate above about 97.5% (95% confidence).
Body, eye and kit were frozen together (`FROZEN-PIXELS.sha256`, pushed first) and run once on seeds 6000000 to 6000149, in three blocks of 50.

**Not identical to the published setting.** Our eye was trained on simulator labels, and it knows each object's shape and where the fixed cameras stand.
The published policies had neither. They had 100 human demonstrations, which we did not use. Moved cameras, changed lights and new table tops (`rand-full`) are untested.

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
