# ALOHA transfer cube: 150 / 150 with every sensor set

The right hand picks a 40 mm cube and passes it to the left hand in the air.
Body frozen, then scored once on 3 x 50 unseen seeds, 400 steps (8 s) per episode. No demonstrations, no simulator inside the body.

| eyes | touch | benchmark's rule | stricter `--hold` rule | median steps to win (rule / hold) |
|---|---|---:|---:|---:|
| exact | no | 100 | 100 | 99 / 132 |
| exact | yes | 100 | 100 | 99 / 132 |
| camera tier | no | 100 | 100 | 99 / 133 |
| camera tier | yes | 100 | 100 | 99 / 133 |

150 of 150 means the true rate is above 97.5% (95% interval).
The benchmark pays as soon as one left finger touches the lifted cube. `--hold` asks for a real handover: both left pads on it, right hand off it, for 0.5 s.

**Published:** ACT 86 (scripted demos) and 50 (human demos), [Table I](https://arxiv.org/abs/2304.13705), 3 x 50 episodes. Best later number we found: 95.9 / 78.1,
[Diffusion-Based Imaginative Coordination](https://arxiv.org/abs/2507.11296). **Not like for like:** those policies see camera images.
Ours is given the cube's pose and knows its size. Even the camera tier is only a noisy pose, not vision.

## What each sensor was worth (camera tier, `--hold`, 40 fresh seeds, seeds 4000000+)

| camera error | no touch | with touch |
|---|---:|---:|
| x1 (3 mm, 2 deg), from the confirm run | 100 | 100 |
| x2 | 100 | 100 |
| x3 | 97.5 | 95 |
| x4 | 90 | 92.5 |

**Fingertip force sensors: nothing measurable.** Differences of one episode in 40 are noise. The jaw position does the same job.
Touch first made things worse: contact readings flicker, the body thought it had dropped the cube, and opened its hand.
With pads it scored 90 on 80 development seeds against 98.8 without, until it was made slow to believe a loss.

## Versions (camera tier, benchmark's rule, same 40 fresh seeds)

| version | what changed | score |
|---|---|---:|
| 01 | pick from above, turn, hand over | 0 |
| 02 | exact inverse kinematics; big moves in joint space, so the wrist cannot flip | 0 |
| 03 | compare the late picture with where the hand was | 100 |
| 04 | accept off-centre grips; smooth flickering touch | 100 |
| 05 | trust the hand for where the cube is; feel to the side after a miss | 100, 115 to 99 steps |
| 06 | wait ten ticks before believing the cube is lost | 100 |

With exact eyes 01 scored 85 and 02 scored 100 on 20 development seeds, so handling the camera's delay closed the gap.

## What still fails

At x3 camera error and above, some first grasps miss by more than the 14 mm of room each side, and the retries can run out of time.

## Lessons for another hand

1. A 66 ms delay breaks "is the cube in my hand?" as soon as the hand moves. Check against the hand's last nine positions.
2. A hand that lets go on one bad reading is worse than one with no sensor. Ask for ten in a row.
3. If only one finger's position is reported, an off-centre grip looks like the wrong width. That is also a free measure of how far off centre it is.
