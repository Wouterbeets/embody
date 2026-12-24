# bimanual_microwave_cook: 150 of 150 with every sensor setup

The right hand hooks the door open, pinches the hot dog, puts it in the microwave and presses start. The left hand shuts the door.
`body.py` was frozen and committed first (`FROZEN.txt`), then run on seeds 4000000 to 4000149, which nobody had run before.

| success % (150 episodes each) | no touch | touch |
|---|---:|---:|
| exact object poses and door angle | 100 | 100 |
| camera-like poses and door angle (`--eyes camera --hinges`) | 100 | 100 |
| hard set, 50 episodes: 5x the camera error, food unseen once the hand is near (`--eyes covered --hinges --blur 5`) | 82 | 84 |

No errors. The median win takes 13 s of the 22 s allowed. The best published score is 73.3 (DP-T).
**This is not a like-for-like win.** The published policies work from camera images and learned from human demonstrations.
This body is handed object poses, even in the camera tier, plus an exact table height and the microwave's fixed dimensions.
150 of 150 puts the true rate above about 97.5% (95% confidence), on this placement range only. The four columns share seeds, so they are not 600 independent scenes.
The JSON files say `kind: dev` only because the seeds were passed by hand.

**How the wins happened.** The scorer wants food inside, door within 0.57 degrees of shut, and any contact with the start button.
All 600 wins came during the deliberate press, after the body had judged the door shut. No bet missed in any of the 600.

## What each version was worth

No touch throughout. "Camera" is `--eyes camera --hinges`, 24 development seeds (20 to 43). "Hard" is as above, 24 development seeds (100 to 123).

| body in `history/` | camera | hard | what changed |
|---|---:|---:|---|
| 01 | 79 | - | all five skills; worked on its first complete run |
| 02 | 71 | - | thumb comes down behind the food instead of on top of it; lift before crossing |
| 03 | 75 | 0 | fingers slope down to press; held level, the arm could not push |
| 04 | 75 | 4 | the fingers, not the eyes, decide whether the food is held |
| 05 | 79 | 46 | tighter grip test, waits for late eyes, tries other spots for the button |
| **06, frozen** | **100** | **71** | left palm pushes the door home and feels it stop |

With 24 seeds, one episode is 4 points, so 71 to 79 is a tie. Versions 01 to 05 were tuned while the door angle was exact, where 02 onwards won every
development seed. That hid the real fault: two degrees of angle error is more than the door tolerance, so they could not tell shut from nearly shut.

## What touch was worth

Nothing measurable: 100 against 100, and 42 against 41 of 50 on the hard set. The body without touch gets the same facts from its joints.
A pinch that holds food stops 13 cm wide and an empty one closes to 11 cm or less. A palm that stops short of its target has met the door.

## What still fails

On the hard set, 9 of 50 without touch and 8 of 50 with it. Most lose time at the door: the hook misses the 4.5 cm gap behind the handle,
or a door read as less than open gets pulled again. The body then runs out of its 22 s. It never searches for the handle by feel, which is the obvious next step.
Not tried: camera images, a microwave that moves, other foods.

## Lessons for another hand

1. Check which readings stay perfect in the "noisy" tier. One did here, and it was worth 21 points.
2. Judge contact events (held, shut) by where the hand stopped, not by a pose seen late.
3. The arm controller is heavily damped. Lead a moving target by 0.40 s in position and 0.57 s in rotation and the hand tracks within about 1 cm.
4. If the arm stops short with no contact, it is folded near a singularity. Change the hand's slope instead of pushing harder.
5. After a lift, wait for the eyes to catch up before working out how the object hangs.
