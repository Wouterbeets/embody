# Void starts

A start is unsound when the robot is laid within 0.6 m of a place without floor, overlaps furniture by more than 5 mm, sinks by 3 cm while limp, or has no open place to lie. `starts.py` finds that out without a body or a camera.
With `kitchen.patch`, `kit/kitchen/play.py` asks it before every visit and passes an unsound scene over, for every body alike.

**To install:** copy `starts.py` into `kit/kitchen/`, then `git apply bench/swarm/loop/rounds/Q34-many-kitchens/void-starts/kitchen.patch` from the top of the repository. `track.json` needs no change: the fingerprint of a world already covers every `.py` file in that folder,
so installing this changes the fingerprint, and an exam that is running must finish first.

- The next scene depends on the seed alone. After five void scenes in a kitchen, at least one of them unsound, the next kitchen of the same pool takes over. When none is unsound the trial stops, as before.
- A check that breaks stops the trial as the machine's failure. So does a scene that the check can't build and the visit can.
- The reasons go under `judge` in the result, not in the trial's log.
- It adds about 15 seconds and up to 4 GB for that time to each trial.

**Tried:** 12 tests with a stand-in checker (`python3 -m unittest test_play`), and one real trial, OpenDrawer with seed 34027. Kitchen 46's scene 2000, where both bodies fall through the floor, was passed over for "hole", and the joined body opened the drawer in scene 102000 after 32 s.

**How sure are the limits?** In kitchen 46 bodies fell with the hole 0.3 and 0.4 m away, and not with it 1.3 m away or more. Between 0.4 and 1.3 m nothing has been measured. In the 34 practice kitchens, scene 2000, 6 of 272 starts are unsound: three in 46, two in 19, one in 49.
