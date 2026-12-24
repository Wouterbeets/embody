# The G1's own hands: hammer, bucket, mouse

A Unitree G1 upper body with its three-finger Dex3-1 hand stands in for the Panda arm in three DexJoCo tasks. The scenes and success rules
are unchanged. **The robot stands on a 16 cm step**, because from the floor its arm is too short to finish (see below).

Success %, 150 fresh seeds per cell, body frozen and pushed first:

| task | camera-like poses | same, with touch | exact poses | same, with touch | Allegro hand, camera-like | best published |
|---|---:|---:|---:|---:|---:|---:|
| hammer_nail | 100 | 100 | 100 | 100 | 99.3 | 84.7 |
| pick_bucket | 99.3 | 98.7 | 100 | 100 | 100 | 84.0 |
| click_mouse | 100 | 100 | 100 | 100 | 100 | 85.3 |

**No published number exists for this robot, and this is not a like-for-like win.** The published policies are another robot working from
camera images. Our bodies are told where the objects are. No errors in any episode.

Hammer and bucket are a **second freeze**, on seeds 4000000 to 4000149. The first (`confirm/first-freeze/`) scored, in the column order
above, 99.3, 99.3, 100, 100 on the hammer and 99.3, 97.3, 99.3, 100 on the bucket. Its failures were read, fixes made, and new seeds used.
The mouse body was frozen once, on the kit's confirmation seeds. All 600 of its wins came after it had backed off and gone for the button from above.

## How it grasps
The thumb closes against two fingers, palm down: over the hammer's handle, or over the food box. For the bucket, the two fingers press on
the fallen handle from inside, drag it up by friction, curl under it and pull. The mouse is swept with the back of the hand, then clicked with one finger.

## What touch was worth: nothing measurable
Motor torque above the joint's own friction says the same thing as the 33 touch cells. With camera error tripled (40 seeds each):

| | hammer | bucket | mouse |
|---|---:|---:|---:|
| without touch | 92.5 | 75 | 97.5 |
| with touch | 92.5 | 70 | 97.5 |

The Allegro bucket body kept 39 of 40 under the same error, so ours is the more fragile one. The bucket body reads the handle's
angle, which is exact in every tier by default; with noise on that too it still won 40 of 40 practice seeds.

## Standing on the floor, as a kitchen robot does
40 practice seeds, camera-like poses, no touch. Grasping survives. Reaching high over the table does not.

| task | the grasp or push worked | whole task done |
|---|---:|---:|
| hammer_nail | 32 lifted the hammer | 3 |
| pick_bucket | 34 put the box in the bucket | 1 |
| click_mouse | 40 swept the mouse | 9 |

## What failed and what fixed it
- **The arm ran out of height with the bucket hanging from it.** Palm down it can rise only about 16 cm there. Lifting in towards the shoulder gave
  about 5 cm more and rescued all five camera-tier failures of the first freeze.
- **The hand held the hammer and let go**, because the cells did not feel it. "Held" now means cells or motors. The Allegro body had the same bug.
  Not every hand needs this: the kitchen pick-and-place in `bench/swarm/sensors-hands/`, whose pads meet the object squarely, reports no false alarm in the
  three drops it checked. It also found no gain from the cells: on 64 new
  kitchens with thin objects the grasp carried 44 without them and 38 with them (p = 0.11).
- Closing 19 times on nothing: after three misses it now goes up and looks again.
- Early versions lifted before the fingers were tight (the hammer drooped 29 degrees), and let the thumb pinch the bucket's wall instead of its handle.

## What still fails
Three bucket episodes in 600. In two (the same seed) the handle fell over to the far side and the body kept pressing where it used to lie.
In the third it kept losing the handle during the lift, took it up again, and ran out of time.
The one bucket failure of the first freeze with exact poses (seed 3000007, presses for the handle and misses it) is not fixed either.

## For another hand
1. Let finger targets run ahead until the joint stops following, then hold a torque. Only then lift.
2. Learn where the object sits in the hand while the wrist is slow. A late camera is centimetres off when it moves.
3. Check how high the wrist can go in the grasp's orientation before choosing where to lift.
4. Keep the elbow above the table and the upper arm off the chest in the arm solver, not in the body.
5. When the same bet misses three times, change something.

`kit/run.py body.py g1:TASK` puts the robot on the step, `g1floor:TASK` on the floor. `clip.mp4`: seed 4000003, camera-like poses, no touch.
The second-freeze JSONs say `dev` because the seeds were passed by hand.
