# pinch_tongs: Panda arm, Allegro hand

Pick up sprung tongs, squeeze them shut three times, end with them at least 10 cm up. Success %, 150 held-out seeds per cell
(the kit's `--confirm`), run once with the body frozen (`FROZEN.sha256`).

| eyes | without touch | with touch |
|---|---:|---:|
| exact poses | 100 | 100 |
| camera-like poses (late, biased, jittery) | 99.3 | 99.3 |

Best published: 57.3 (DP-C, trained on human demonstrations, **working from camera images**). Ours is told where both halves of
the tongs are and saw no demonstrations, so this is not a like-for-like win. Median win: 9.0 s (exact) or 10.2 s (camera) of the 20 s allowed.

The body never reads `obs['hinges']`, which is exact in every tier. It works out the opening from the two poses.
The first squeeze is the grasp itself, on the table. The rule counts it. The other two happen in the air: 40 of 40 development seeds checked.

## Harder conditions (seeds 4000000 and up, same frozen body)

| condition | episodes | success % |
|---|---:|---:|
| camera, spring, friction and mass varied | 150 | 97.3 |
| camera error x2 | 60 | 93.3 |
| camera error x3, without and with touch | 60 each | 80 and 80 |
| covered (tongs unseen once the hand is on them) | 60 | **35** |

`covered` is the real weakness: the body judges "shut" and "open" by eye. Reading the opening from the finger angles is the obvious next step.
Done since, and the unchanged body also won 150 of 150 from the benchmark's own camera images: see [PIXELS.md](PIXELS.md).

## What touch was worth: nothing, as used here
One touch reflex was tried, raising the hand when the thumb lands on something. It lost 3 of 40 development seeds that the same body won without it.
It was removed. What remains is a check that both sides feel the tongs before lifting, and it never changed a result.
The fingers already have a sense of force: a position motor's lag behind its target is a torque.

## What each part was worth (60 development seeds, camera tier; the full body won 60 of 60 on another 60)

| change | success % |
|---|---:|
| squeeze along a fixed hand axis, not the live thumb-to-finger line | 20 |
| older body that sends fingers to positions (`history/02`) | 48.3 |
| no zeroing of the opening against the resting tongs | 98.3 |
| no setting down and re-grasping | 98.3 |
| wrist kept level in the air | 98.3 |

The last three are within noise.

## Versions (`history/`)
0. First grasp lifts the tongs and holds them, but cannot open them.
1. Opens by feedback. With tuned numbers 15 of 16 seeds (exact), but by dropping the tongs and picking them up again.
2. Wrist tilt and a separate finger path in the air. Still drops them.
3. **Fingers push instead of going somewhere.** 18 of 20 with no drops (exact), 9 of 20 (camera).
4. Opening zeroed at rest, and tuned on six seeds: 40 of 40 (exact), 39 of 40 (camera).
5. Sets rolled tongs down and grasps again; also the thumb reflex, later removed.
6. The grip that rolled least in a race of 44 variants. This is the frozen body.

Between versions the numbers were tuned by random search on development seeds. That search was scored with the simulator's
success flag and squeeze count. The body sees neither. It does notice when an episode has not ended after its third squeeze, and squeezes again.

## What still fails
On 1000047 the tongs rolled in the grip, were set down, and landed so that the hand could not get around them again.
A roll like that needed a second grasp in 1 of the 149 camera wins.

## For other hands
- **To hold something springy, command force, not position:** `target = joint + J'F / 2` with these motors (2 Nm/rad).
  Point thumb and fingers at each other along the live line between them, and opening is just pushing less.
- Known rest states are free calibration. The tongs always rest at 0.226 rad, which cancels most of the camera's angle bias.
- Test on fresh seeds after every change, however small. One shorter time limit looked fine on 12 hard seeds and scored 51% on 80 new ones.

The freeze was committed before the held-out run, but that push was refused because someone else pushed first. It reached the server after the four runs.
