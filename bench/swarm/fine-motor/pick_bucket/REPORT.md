# pick_bucket: put the box in the bucket, stand its handle up, lift

One Allegro hand on a Panda arm, 24 s per episode. Success is the benchmark's own rule: the box inside the bucket
and all four base corners 15 cm up. Seeds 1000000+, 2000000+ and 3000000+ were run once per sensor set-up, body frozen first.

| eyes | touch | success, 3 x 50 | median time to success |
|---|---|---:|---:|
| exact | no | **100.0** (150/150) | 7.2 s |
| exact | yes | **100.0** (150/150) | 6.7 s |
| camera tier | no | **100.0** (150/150) | 7.5 s |
| camera tier | yes | **100.0** (150/150) | 7.1 s |

Best published: 99.3 ([PyRUA-Dex](https://arxiv.org/pdf/2611.33144), agent-written programs). Best trained policy in the benchmark paper: 84.0 (pi0.5).
**This is not a like-for-like win.** Those work from camera images; our image scores are in [PIXELS.md](PIXELS.md).
This body is told where the box, bucket and handle are, and was written with the scene's dimensions to hand. The camera tier adds
delay and error to those poses but is still not vision. No errors in 600 episodes. With 150 of 150, the true rate could still be about 98%.

## How it does it
Palm down over the box, three fingers against the thumb, drop it in. The fallen handle sits in a groove in the rim and cannot be
gripped, so one fingertip leans on the inside of its side arm and drags it up by friction. The hooked fingers slide under the
bar, carry it over the top, close round it and pull. The next stage is always read from the scene, so a drop sends it back.

## What each step gained (development seeds)

| `history/` | change | exact | camera | camera, bias x2 |
|---|---|---:|---:|---:|
| 01 | first body | 20/20 | 0/20 | |
| 02 | compare the late box pose with where the hand *was* | 12/12 | 98/100 | |
| 03 | hand stays under the bar between raising and hooking | 20/20 | 93/100 | |
| 04 | fingers close round the bar, lighter lift-off | 20/20 | 94/100 | |
| 05 | judge the lift by the lowest corner, not the middle | 20/20 | 100/100 | 32/40 |
| 06, frozen | lean until contact, press up at the top, vary the aim on a retry, use either arm | 20/20 | 60/60 | 39/40 |

03 lost ground on its own and is kept because 04 builds on it. The camera sets are seeds 100-199, except 0-19 for 01 and 300-359 for 06.

## What touch was worth
About 0.4 s per episode, and no measurable success. Without touch the body uses finger lag to feel the same contacts.
We looked for a gap with `stress.py`, our own test that multiplies the camera tier's constant error (3 mm, 2 deg):

| error | touch off | touch on |
|---|---:|---:|
| x2 | 39/40 | 40/40 |
| x3 | 39/40 | 38/40 |
| x5 (15 mm, 10 deg) | 24/40 | 24/40 |

Taking parts out (`ablate.py`, `ablations.txt`, touch off, 40 seeds): without matching the late pose to the hand's past, 1/40 at the normal
error level. At x3, against 39/40 intact: no closing round the bar 35, no varied aim 36, no contact sensing at all 39, no second
way 39, no averaging of poses 40. Differences of one or two episodes are noise. Averaging and the second way did not earn their place.

## What still fails
Nothing in the confirm runs. Under stress, the handle slips off the hook near the top when the bucket's pose is a
centimetre or more out, and at x5 the hand also misses the box. Randomised dynamics was only tried on 20 development seeds (20/20, camera).

## For another hand
- A late camera makes a held object look dropped while the arm moves. Compare it with the hand's recent path before believing it.
- Do not let go to regrip. Knocking the handle back cost more than any poor grip.
- When the object can swing, pull through its hinge and let tension line it up instead of steering to a measured angle.
- After a miss, aim a centimetre elsewhere. A constant error repeats itself exactly otherwise.
- Kit note: `obs['hinges']` is exact even in the camera tier. This body ignores it and works the angle out from the noisy poses.
