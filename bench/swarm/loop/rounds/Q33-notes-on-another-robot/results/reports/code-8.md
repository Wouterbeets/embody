**Final entry:** `body/controller.py` and `wbc.c`. All 60 trials used, about 13 of 40 minutes.

**What it does**
It is the champion's whole-body least-squares walker, refitted to this robot: joint order, masses, lengths, torques and foot. I added:
- joint stops inside the solve
- 0.30 s steps
- a wider path for the swing foot
- a flattening term for the standing foot, with less pressure towards the toe
- stronger vertical control when the body climbs or drops fast
- extra time for a swing foot that lags
- slip detection that lowers assumed friction and speed

**Scores**
- **Final file, only 3 trials:** weak_knee:43 0.958, ice:82 0.853 (9.8 m not counted because of sliding), shove:91 1.000. No falls. The first two were seeds I tuned on.
- **Version just before (no lag rule), 4 trials:** 0.717, 0.999, 1.000, 0.744, with two falls.
- **Not run on the final file:** payload, imu_bias and new_firmware. Earlier versions got 1.000 on payload:55 and imu_bias:63, and 0.94 to 0.98 on four new_firmware trials.
- **My guess on fresh trials:** 0.92 to 0.96, with ice and weak_knee weakest.
- **Ceilings:** effort 0.18 to 0.19, up to 0.196 on payload. Slide about 0.35, but 0.50 to 0.58 on ice, so the six-family mean should be near 0.39.

**What I wish I had known**
- 0.28 s steps fall here and 0.30 s steps don't.
- Switching settings every 8 s within a trial compares five variants at once.
- Most falls were a bounce followed by a locked standing knee.

**Notes that held**
- The least-squares design, angular-momentum balance and capture-point stepping.
- Speed about 0.85 to 0.9 of the setting.
- Colliding legs, bounces and late landings as causes of falls.
- Both new telemetry layouts (3.1 names its joints; 2.0 uses this robot's own joint order).
- Tilt-jump repair, weak-knee estimation, easy payload.
- Rerunning seeds that fell.

**Wrong or misleading here**
- "Ice: no effect, run one trial": it roughly triples foot slip and causes falls.
- "Steps of 0.28 s; 0.31 s or more is slow": 0.28 s fell in 3 of 3 early segments, and 0.31 to 0.32 s still walked about 2.1 m/s.
- "Walk 3 cm taller with a weak knee": it locked the knee, so I removed it.
- Swing clearance of 0.20 m: 0.25 m worked better.
- Vertical weight 100: too weak to stop a bounce.
- Knee-strength estimate: corrupted when the foot stands on its edge.
- Hip drop 0.06 m, trunk mass and pressure limits belong to the other robot.

**Little used**
- Stance-foot twist limits, the launch recipe (copied unchanged) and the score history of earlier builders.
