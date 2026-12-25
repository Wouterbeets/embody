# click_mouse: 150 of 150 with every sensor setup

An Allegro hand on a Franka arm slides a computer mouse about 15 cm onto its pad, then clicks the left button.
`body.py` was frozen (`FROZEN.txt`, committed first), then run once on the 3 x 50 confirmation seeds.

| success % (150 episodes each) | no touch | touch |
|---|---:|---:|
| exact object poses | 100 | 100 |
| camera-like poses (15 Hz, 66 ms late, 3 mm / 2 deg bias, jitter) | 100 | 100 |

No errors. The median win takes 3.9 s of the 24 s allowed. The best published score is 98.7 (PyRUA-Dex); the best policy trained on demonstrations has 85.3 (GR00T N1.5).
**This is not a like-for-like win.** The published policies work from camera images and learned from human demonstrations.
This body is handed object poses, even in the camera tier, and had none of the demonstrations.
150 of 150 puts the true rate above about 97.5% (95% confidence), on this placement range only. The four columns share seeds, so they are not 600 independent scenes.

## The success rule is looser than the task's name

The button only has to move 1 mm, from any direction, while the mouse is on the pad. The first body won 40 of 40 practice scenes
without ever clicking: a pushing finger leaned on the side of the button. So deliberate clicks were counted separately,
as wins where a fingertip had already felt the button from above. In confirmation that is 150/150 with exact poses and 149/150 with the camera tier
(seed 2000040 won during the push). The simulator also reports the button's travel. The body never reads it.

## What each step and each part was worth

40 practice seeds, camera tier, no touch. "Clicked" means won with a deliberate click.

| body | won | clicked | median steps when won |
|---|---:|---:|---:|
| 01 shove with three fingers | 40 | 0 | 169 |
| 02 push low, hand kept square | 38 | 7 | 157 |
| 03 back off, then press | 37 | 27 | 190 |
| 04 lean the hand against spin, bet on every 3 cm | 40 | 34 | 184 |
| **05 front finger kept off the button (final design)** | see above | see above | 195 to 197 |
| final, push 3 cm up the side instead of 1.3 cm | 39 | 3 | 243 |
| final, row of fingers 17 mm further forward | 40 | 30 | 181 |
| final, fingers not leaned past their pose | 39 | 39 | 264 |
| final, no lean against spin | 40 | 40 | 198 |
| final, no backing off before opening the hand | 40 | 39 | 191 |
| final, no feeling at all: contact guessed from height | 40 | 39 | 198 |

**Touch was worth nothing here.** Neither were its stand-ins: with finger lag removed too, the body still won every practice scene.
The button is about 5 by 10 cm and the table height is known exactly, so there is little left to feel. A task with a smaller target or an unknown surface is where to look for touch.
The final design also won 150 of 150 practice scenes with the mouse's mass varied by 25% (camera tier, no touch).

## What remains

- No confirmation failures to learn from, so the retry paths (other press spots, pushing from behind) are barely tested.
- `table_z` is exact in both tiers. A wrong table height is probably the first thing that would break the low push.

## For another hand

1. Finger motors are soft (2 Nm/rad). Command them past the pose by twice the remaining error, or a push folds them.
2. The arm lags 0.4 s. Ask for `here + 0.4 * velocity`.
3. Push low on a wall. Higher up, fingertips climb it, press the object down and add their own drag.
4. Keep the hand's heading fixed while pushing. If it follows the object, nothing resists the spin.
5. Bet on progress ("3 cm closer within 40 ticks"), not on arrival. The arrival bet missed on healthy pushes and hid the bad ones.
6. Read how each win happened. The score alone would have stopped this at body 01.

`hand.py` is the Allegro fingertip geometry (checked against the simulator to 0.04 mm) and is reusable as is.
To rerun an old body: `PYTHONPATH=. python ../kit/run.py history/NN-*.py click_mouse`. `clip.mp4` shows three confirmation seeds, camera tier, no touch.
