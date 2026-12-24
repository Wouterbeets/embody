# Confirmation, written down before it was run

Question: do wrist cameras help the kitchen champion aim its hand, and does that finish more kitchens?

- **Bodies.** Blind: `bench/kitchen60/runs/2-unknown-k54/body`, untouched. Sighted: the same with `module/` added by `make_body.sh` (hashes below).
- **World.** `bench/swarm/sensors/plain_kitchen.py`, MuJoCo 3.3.1, 90 simulated seconds per kitchen.
- **Seeds.** 200 to 239, never run before this file was committed. A seed whose world does not build (a known fault: an island of negative size) is left out for both.
- **A, head camera as it is:** all 40 seeds. **B, head camera 6 cm off (`--off 0.06`):** seeds 200 to 223.
- **Main numbers, in this order.** 1. Median distance between where the hand believes the object is and where it is, on the first try, when the hand goes down.
  2. Kitchens done (object in the basin for a second, hand away), compared seed by seed with an exact McNemar test.
- **Expected** from 26 development seeds: error from 1.2 cm to 0.3 cm; kitchens from 18 to 25 of 26.
- **It fails** if the median error does not at least halve in A, or if A finishes fewer kitchens with cameras than without.
- **No camera, no change.** Sighted body without camera input, seeds 200 to 203: every event must equal the blind body's, tick for tick.

    a16506d713036f53fa4685a902f63a6d3610862abfcc1506e0c8431487903331  wrist.py
    4467329f0ddff412c7b552bcb90117a5dd641c8a71754eff59363aa85ce4187c  wrist_eye.c
    a3d0e6031d1366e9251be00deb7a69d88f58604535c18c1c66236f6074a76fb5  motor.patch
    774e1e1b05679805defb48d9391c67c3bac174688609b052b39db4e54e677a46  play.py
    cfaab683ad2b720ccb11eb11cb07dfd311faa5dc38833c7ffcb9a2c1d4d9b190  tally.py

## Changed after the first run, before the one that counts

1. A fault was reported in `plain_kitchen.py`: the robot's waist was not the one the body was built for, so the head camera sat 10 mm lower than the
   body believes, in every trial above and in all development runs. Measured here: 10.0 mm. That is the size of the aim error the module removes, so the
   first run cannot tell help from repair. It stays on record as `runs/first-*`.
2. The repair (commit 253e760) lowered the head around the camera: the camera then sat inside the head and saw nothing else (4800 of 4800 rays, 0
   sightings). A second run, blind body, seeds 400 to 412, was stopped when this was found; it is void, and those seeds are used up.
3. The run that counts uses 253e760 with the head left in place (`kitchen-head.patch`). Checked: links and head camera agree with the body to 0.0 mm at
   three postures, 8 % of the picture is the robot itself and 3 to 5 things are sighted per picture, as before the first repair.

**A: seeds 500 to 539. B: seeds 500 to 523.** Both bodies, same module (same hashes), same rules as above. Only this run is the result.
