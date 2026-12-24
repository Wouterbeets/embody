# ALOHA insertion: 150 / 150 with every sensor set

The left hand picks a hollow socket, the right hand picks a peg, both lift, and the peg goes in until it touches the pin 20 mm inside.
Body frozen, then scored once on 3 x 50 unseen seeds, 400 steps (8 s) per episode. No demonstrations, no simulator inside the body.

| eyes | touch | benchmark's rule | stricter `--hold` rule | median steps to win |
|---|---|---:|---:|---:|
| exact | no | 100 | 100 | 132 |
| exact | yes | 100 | 100 | 131 |
| camera tier | no | 100 | 100 | 153 |
| camera tier | yes | 100 | 100 | 152 |

150 of 150 means the true rate is above 97.5% (95% interval). `--hold` asks for the peg 18 mm deep, both pieces in hand and off the table, for 0.5 s.

**Published:** ACT 32 (scripted demos) and 20 (human demos), [Table I](https://arxiv.org/abs/2304.13705), 3 x 50 episodes. Best later number we found: 83.2 / 30.2,
[Diffusion-Based Imaginative Coordination](https://arxiv.org/abs/2507.11296). **Not like for like:** those policies see camera images.
Ours is given the pose of each piece, and knows their sizes. Even the camera tier is only a noisy pose, not vision.

## What each sensor was worth (camera tier, 40 fresh seeds, seeds 4000000+)

| camera error | `--hold` score, no touch | with touch |
|---|---:|---:|
| x1 (3 mm, 2 deg), from the confirm run | 100 | 100 |
| x2 | 92.5 | 90 |
| x3 | 70 | 70 |
| x4 | 52.5 | 52.5 |

- **Fingertip force sensors: nothing measurable.** The jaw's own position already says whether something is held and whether it sits off centre.
- **Using the closed hand to correct the eyes: a lot.** Take out that one step (`without_feel.py`) and x1 falls from 100 to 87.5, x2 from 92.5 to 50.

## Versions (camera tier, benchmark's rule, same 40 fresh seeds)

| version | what changed | score |
|---|---|---:|
| 01 | pick both, line up, push | 67.5 |
| 02 | lean on the goal until the arm is really there; push slowly | 67.5 |
| 03 | closed jaws and the table fix the eyes' bias | 92.5 |
| 04 | correct the hand's path while it moves, not only at rest | 100 |
| 05 to 08 | faster (208 to 152 steps); feel for a missed piece; regrip a crooked grasp | 100 |

02 raised the exact-eyes development score from 80 to 100 (20 seeds) but did nothing for the camera tier.
08 fixed two failures in 80 development seeds under `--hold` that this table is too small to show.

## What still fails

Past x2 camera error a finger comes down inside or on top of the hollow socket and tips it. Squeezing a tipped socket can fling it away.

## Lessons for another hand

1. **Grasp, then recalibrate.** Closing two flat fingers centres a part to about 0.1 mm. With a table of known height, that gives position and tilt on every axis but one. Use it to measure the camera's bias, which stays the same for the whole episode.
2. After that, trust the hand for where the part is, and use the eyes only to notice a slip.
3. Compare a late camera with where the hand *was*, not where it is.
4. Correct tracking error during the push. The hand rode 6 to 9 mm high while moving, more than the 8 mm of clearance allows.
