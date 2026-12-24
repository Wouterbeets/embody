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
   sightings). A second run, blind body, seeds from 400 on, was stopped when this was found; it is void.
3. The run that counts uses 253e760 with the head left in place (`kitchen-head.patch`). Checked: links and head camera agree with the body to 0.0 mm at
   three postures, 8 % of the picture is the robot itself and 3 to 5 things are sighted per picture, as before the first repair.

**A: seeds 500 to 539. B: seeds 500 to 523.** Both bodies, same module (same hashes), same rules as above. Only this run is the result.

# Second question, written down before it was run: arm encoders that are off

The arm above knows its own angles perfectly. A real one does not: calibration of the TALOS humanoid found joint offsets up to about 1.5 degrees, most of
them in the arms ([arXiv 2507.16369](https://arxiv.org/abs/2507.16369)). No published figure for the G1 was found.

- **The error.** `--joint 0.7`: each of the 14 arm joints reads wrong by an angle of its own for the whole trial, normal with 0.7 degrees, cut at 1.5. It stands
  in what the body reads and in what the motors hold. It moves the fingertip 0.9 cm at the median. Not modelled: backlash, bending, waist and leg offsets, a camera mounted askew.
- **Bodies.** One body, `make_body.sh` with `module/` as committed; "without" gets no wrist pictures.
- **World.** `../sensors/plain_kitchen.py` as committed (a9a46641), the version the sensor comparison uses. 90 simulated seconds.
- **Kitchens.** 64: seeds 600 to 663, not played before.
- **It passes** if more kitchens are finished with wrist cameras than without, exact two-sided McNemar p < 0.05. Otherwise the gain is called not shown.
- **Also reported:** the distance between where the hand really comes down and where it should, on the first try; kitchens done on the first try.
- **Seen before writing this:** development seeds 0 to 11 with the same error: 12 and 12 finished, 9 and 11 on the first try, 1.6 cm and 0.8 cm. Nothing in the module was changed for it.

    a3d0e6031d1366e9251be00deb7a69d88f58604535c18c1c66236f6074a76fb5  module/motor.patch
    aa3c1d39e7e6b037abfe6ce1a033704232982a77443d4346c690b4030ff756f2  module/wrist.py
    76c1cea556dd49dbab8a94303ef28faddf7dd6a8ee60e30c5e495834b5cb0f64  module/wrist_eye.c
    c4a317a46184b662de6a8372f59d4b085669e7636beefd8d7fb97df92a4ad404  play.py
    cfaab683ad2b720ccb11eb11cb07dfd311faa5dc38833c7ffcb9a2c1d4d9b190  tally.py
    a9a466411c147813c654d225b65e92dd493905d979b903115d9545751b44ff59  ../sensors/plain_kitchen.py
    a70f41e1b4806d7854ae705871c80634af8fc53a73818717582fbace68d6acaf  ../sensors/g1_senses.py

# Third question, written down before it was run: wrist cameras mounted crooked

An error in the camera's bracket does not cancel the way a joint error mostly does: the body believes the camera sits where the drawing says.

- **The error.** `--askew 1`: each wrist camera is turned about each of its axes by a normal angle of 1 degree and moved along each by 5 mm (both cut at twice that),
  the same for the whole trial, unknown to the body. Typical: 1.6 degrees and 8 mm. For scale: on the AGIBOT A3 Ultra humanoid, calibration moved the two wrist cameras
  from the drawing by 1.74 degrees and 10.6 mm, and 1.25 degrees and 6.3 mm ([arXiv 2609.19582](https://arxiv.org/abs/2609.19582)). No figure for the G1 was found.
- **Joint errors stay on** (`--joint 0.7`) in every arm, as a real robot has both.
- **Three arms, same kitchens:** no wrist cameras; crooked cameras; straight cameras. One body, module and world as in the second question.
- **Kitchens.** 64: seeds 700 to 763, not played before.
- **It passes** if more kitchens are finished with crooked cameras than without, exact two-sided McNemar p < 0.05. Otherwise the gain is called not shown.
- **Also reported:** crooked against straight, by the same test: what a crooked bracket costs; the aim on the first try; kitchens done on the first try.
- **Seen before writing this:** development seeds 0 to 11: 11 finished with crooked cameras, 12 without, 12 straight; aim 1.5, 1.6 and 0.8 cm. That does not promise a pass.
  The module was not changed.

    a3d0e6031d1366e9251be00deb7a69d88f58604535c18c1c66236f6074a76fb5  module/motor.patch
    aa3c1d39e7e6b037abfe6ce1a033704232982a77443d4346c690b4030ff756f2  module/wrist.py
    76c1cea556dd49dbab8a94303ef28faddf7dd6a8ee60e30c5e495834b5cb0f64  module/wrist_eye.c
    d3f7cf84585f15a3430d8838b9ce67f29eda0ba896d2e686ae6f76ff27009dc8  play.py
    cfaab683ad2b720ccb11eb11cb07dfd311faa5dc38833c7ffcb9a2c1d4d9b190  tally.py
    a9a466411c147813c654d225b65e92dd493905d979b903115d9545751b44ff59  ../sensors/plain_kitchen.py
    a70f41e1b4806d7854ae705871c80634af8fc53a73818717582fbace68d6acaf  ../sensors/g1_senses.py

Correction, made while the runs were going and before any result was read: seeds 700 to 763 had been played by the grasp comparison in `../sensors-hands`
(without joint errors and without wrist cameras). No body with wrist cameras had played them, and nothing here was chosen from those runs.

# Fourth question, written down before it was run: a body that measures how its wrist cameras sit

The camera sees its own hand, whose shape is known. New in the module: from the first eight pictures of a reach it finds the turn and shift that lay the hand
in the picture onto the hand as drawn, and uses that place for the camera from then on.

- **A fault repaired first.** The simulated wrist camera drew nothing nearer than 1 % of the room's size, 8 to 9 cm, so the hand looked cut open in every
  run above. `play.py` now draws from 1 cm (the camera itself still gives no depth below 7 cm). The body never read depth from its own hand before, but the
  hand now hides a little more. The arm "straight" shows whether that matters.
- **Errors, in all arms:** arm encoders `--joint 0.7` as before, and now finger encoders too (`--fingers 0.7`), because the measurement relies on the fingers.
  Not modelled: a hand that differs from its drawing, a depth picture that is wrong by a constant factor.
- **Four arms, same kitchens:** *none*: no wrist cameras. *Crooked*: `--askew 1`, module before this change (wrist.py aa3c1d39, wrist_eye.c 76c1cea5).
  *Measured*: `--askew 1`, module as committed here. *Straight*: no mounting error, module before this change.
- **Kitchens.** 96: seeds 1000 to 1095, not played before by any run published in this repository.
- **It passes** if *measured* finishes more kitchens than *none*, exact two-sided McNemar p < 0.05.
- **Also reported,** same test: *measured* against *crooked*; *straight* against *none*; the aim and the first tries of each.
- **Seen before writing this:** development seeds 0 to 11: 12 finished, 10 on the first try, aim 0.8 cm (crooked without measuring: 11, 10, 1.5 cm). On 200 random
  brackets the seat was found every time, to 0.5 degrees and 0.5 mm at the median (`measure_seat.py`). After those kitchens the fit was made cheaper (every other
  pixel, fewer rounds); the bench numbers are from after that.

    a3d0e6031d1366e9251be00deb7a69d88f58604535c18c1c66236f6074a76fb5  module/motor.patch
    64c4f84200262597366ba0ba4531d68da2c3a318900981702fab3e861d96a4ef  module/wrist.py
    4161036b0e2c2cc69f4ab36b3cab7be6b5a47dcd2630b9a99fa6cbcb767ca555  module/wrist_eye.c
    9a751791fc9a6d60aa5f13d2b5f586a6f1164bcdbc1393c7611634dbe26596f0  module/wrist_hand.bin
    34797dea7af2b26821c01f7363f0b407c600ca22f03e7faa6bd94e13c9f38673  play.py
    cfaab683ad2b720ccb11eb11cb07dfd311faa5dc38833c7ffcb9a2c1d4d9b190  tally.py
    a9a466411c147813c654d225b65e92dd493905d979b903115d9545751b44ff59  ../sensors/plain_kitchen.py
    a70f41e1b4806d7854ae705871c80634af8fc53a73818717582fbace68d6acaf  ../sensors/g1_senses.py
