# Aiming the hand with wrist cameras

The kitchen champion (K54) finds an object with its head camera, then reaches for it without looking again. `module/` lets the hand's own camera look
on the way down and corrects the reach. **The real G1 has no wrist cameras from the factory.** This models an aftermarket RealSense D405 on a bracket;
where it sits on the wrist is an assumption (see `../sensors/SENSORS.md`).

## Result

Plain test kitchen, counter to sink, 90 s per kitchen, same seeds for both bodies, none used in development. Rules written down first in `PREREG.md`.

| | without | with wrist cameras |
|---|---|---|
| **Head camera as it is, 40 kitchens** | | |
| aim error as the hand goes down, median | 1.5 cm | **0.4 cm** |
| aim error, worst | 4.5 cm | 2.0 cm |
| kitchens done | 34 | 39 (6 gained, 1 lost, p = 0.125) |
| done on the first try | 25 | 37 (13 gained, 1 lost, p = 0.002; not one of the numbers chosen beforehand) |
| **Head camera 6 cm off, 24 kitchens** | | |
| aim error as the hand goes down, median | 5.7 cm | **0.5 cm** |
| kitchens done | 22 | 22 (2 gained, 2 lost) |
| done on the first try | 14 | 20 (p = 0.11) |

- **The aim is clearly better.** These 40 kitchens alone do not settle whether that finishes more of them; the next two sections do.
- **Without camera input nothing changes:** 4 of 4 kitchens identical, event for event.
- **What still fails** with cameras is not aim: in all three misses of this table the hand came down within 7 mm of the plan and the object (apple, potato) then rolled or slid away from the sweep.

## With arm encoders that are off

Each arm joint reads wrong by its own angle for the whole trial, normal with 0.7 degrees, at most 1.5 (`--joint 0.7`). That moves the fingertip 0.9 cm at the
median. The size follows calibration of the TALOS humanoid ([arXiv 2507.16369](https://arxiv.org/abs/2507.16369)); no figure for the G1 was found.
64 fresh kitchens, seeds 600 to 663, rule written first; the module was not changed for it.

| | without | with wrist cameras |
|---|---|---|
| kitchens done | 44 | **60** (16 gained, 0 lost, p = 0.00003): **passed** |
| done on the first try | 39 | 59 |
| where the hand really comes down, distance from plan, median | 1.2 cm | 0.6 cm |
| the same at first contact, worst | 4.6 cm | 1.6 cm |

In all four misses with cameras the first try was aimed within 8 mm and the object (two apples, a potato, a banana) moved off without landing in the sink.
Whether encoder errors by themselves cost kitchens was not tested: no run on these seeds has perfect encoders.

## With cameras mounted crooked: not passed

Each wrist camera is turned and shifted in its bracket without the body knowing, by 1.6 degrees and 8 mm at the median (`--askew 1`). That is about what
calibration found on another humanoid, the AGIBOT A3 Ultra: 1.74 degrees and 10.6 mm, 1.25 degrees and 6.3 mm ([arXiv 2609.19582](https://arxiv.org/abs/2609.19582)).
The encoder errors above stay on. 64 kitchens, seeds 700 to 763, rule written first, module unchanged.

| | without | crooked cameras | straight cameras |
|---|---|---|---|
| kitchens done | 55 | 58 | 60 |
| done on the first try | 50 | 57 | 59 |
| where the hand really comes down, distance from plan, median | 1.5 cm | 1.0 cm | 0.6 cm |
| the same at first contact, worst | 4.1 cm | 2.5 cm | 1.5 cm |

- **A gain with crooked cameras is not shown:** 7 gained, 4 lost, p = 0.55. Nor on the first try: 12 gained, 5 lost, p = 0.14.
- **The cost of a crooked bracket is not shown either:** straight cameras finish 2 more and lose none, p = 0.5. The aim error does grow, from 0.6 to 1.0 cm.
- **These kitchens left little room.** Straight cameras did not pass here either (8 gained, 3 lost, p = 0.23), because the body without cameras finished 55
  and not 44 as on seeds 600 to 663. The set-up was the same (4 kitchens played again came out identical), so the kitchens were easier.
- **Straight cameras with encoder errors, both sets together:** 99 of 128 without, 120 with (24 gained, 3 lost, p = 0.00005). Adding them up was decided afterwards.

## One figure for the wrist cameras, perfect encoders

The sensor comparison (`../sensors/results/final_*`, seeds 300 to 339) found 29 without and 38 with; this directory found 34 and 39. **Together: 63 of 80
without, 77 of 80 with (16 gained, 2 lost, p = 0.0013).** Same champion, same module, no kitchen in common, each kitchen compared only with itself.
Adding them up was decided after both were known.

Why the two "without" numbers differ, from playing the bare champion on both sets of seeds in both versions of the test kitchen:

| kitchens done without wrist cameras | seeds 300 to 339 | seeds 500 to 539 |
|---|---|---|
| `plain_kitchen.py` a9a46641 (head shell invisible to the head camera) | 29 | 31 |
| 253e760 with `kitchen-head.patch` (the head shell fills about 8 % of the picture) | 30 | 34 |

In one version the gap is 2 or 4 kitchens instead of 5, and neither version nor seeds make a difference that chance could not (versions: 8 against 4 of the
12 kitchens that came out differently, p = 0.39). With all 80 kitchens in a9a46641 the result is the same: 60 without, 76 with (18 gained, 2 lost, p = 0.0004).

**Which part helps?** The camera gives the object's place, its width, and the height of the worktop. On the 13 kitchens that only the full module did on
the first try, place alone did 6 and worktop height alone 2. The other five need the width or several parts together. These kitchens were picked
because the full module succeeds there, so this ranks the parts and does not measure their size.

## Two faults in the test kitchen

An earlier confirmation (`runs/first-*`: 27 against 38 of 40, p = 0.007) is **not** the result. The simulated head camera sat 10 mm below where the body
believes it is, which handicapped the body without wrist cameras. The first repair then put that camera inside the head, where it saw nothing. The result
above uses `plain_kitchen.py` of commit 253e760 plus `kitchen-head.patch`, which has neither fault. The later official repair (240a1da) differs
slightly: there the head shell stays 10 mm lower and is made invisible to the camera.

## How it works

`wrist_eye.c` turns each depth picture into a height map of the worktop around the place the hand was sent to, and adds up all pictures of the reach,
so that what the thumb hides in one shows in another. Colour is not used. `wrist.py` takes the nearest thing on it, moves the servo's frame there,
keeps the hand clear of its side, and tells the hand how high the worktop is. The stroke still ends at the sink. The hook is one line in `motor.py`.

    sh make_body.sh /tmp/body                                                  # champion + module
    python play.py --body /tmp/body --wrist --seeds 0-3 --out out.jsonl        # G1_XML as in SENSORS.md, MuJoCo 3.3.1, pyopengl < 3.2
    python tally.py runs/A-blind.jsonl runs/A-sighted.jsonl
    python test_wrist.py /tmp/body

## With the touch grasp

The module that was confirmed is `wrist.py` a16506d7 (commit 7259a05). The one here also aims the two grasps of `../sensors-hands`; the sweeps came out
identical, event for event, in 4 of 4 kitchens. On 16 development seeds touch plus wrist finished 15 kitchens and touch alone 14, which shows no gain.
The 15 joins two versions: 8 seeds were run again after a correction for flat things seen from above, tuned on these same seeds.

## Not tested

- **Other errors of a real arm.** Backlash, bending under load, waist and leg encoders.
- **Real kitchens.** The head detector is a stand-in with guessed noise, objects are plain shapes, and depth is cleaner than a D405 gives on shiny or clear things.
