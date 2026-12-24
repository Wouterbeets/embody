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

- **The aim is clearly better.** Whether that finishes more kitchens is not settled: the champion usually succeeds on a second or third try anyway.
- **Without camera input nothing changes:** 4 of 4 kitchens identical, event for event.
- **What still fails** with cameras is not aim: in all three misses the hand came down within 7 mm of the plan and the object (apple, potato) then rolled or slid away from the sweep.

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

- **Joint errors.** The simulated joints report their angles exactly. A camera on the wrist should cancel most of an arm's joint error, because it sees the object
  from the hand itself, but that has not been run. An error in how the camera is mounted would not cancel.
- **Real kitchens.** The head detector is a stand-in with guessed noise, objects are plain shapes, and depth is cleaner than a D405 gives on shiny or clear things.
