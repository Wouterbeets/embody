**Controller** (`body/`: `controller.py`, `wbc.c`, `params.h`; C built at start, 0.1 ms per call)
- Whole-body least squares every tick, with torque and friction limits inside.
- Capture-point foot placement: planned step 0.28 s, speed setting 1.95 (1.85 with a weak knee), about 1.8 m/s real.
- Adds tilt-offset correction, knee-strength estimate, foot-twist limiter, swing-knee unlock and three message layouts.

**Scores, final file, four trials:** payload 0.868, shove 0.854, new_firmware 0.846, weak_knee 0.652 (one fall). Mean 0.805, slide about 0.10, effort about 0.13.
- The payload and shove seeds had already been used at setting 2.1, where both fell (0.681, 0.773). The other two were fresh.
- Setting 2.0 (weak knee 1.9), on seeds I had tuned on: 0.876, 0.865, 0.818, no falls.
- The final file never ran ice or imu_bias. Slightly earlier versions, tuned on those seeds, got 0.769 and 0.870 without falls.

**Weak spots:** the weak-knee fall came in a corner just after the knee weakened, and I had no trials left to fix it. Corners caused most late falls. Expect roughly 0.80 to 0.85, with occasional falls. All 60 trials used, 22.6 of 40 minutes.

**Wish I had known:**
- Swing-foot errors are huge accelerations and outvote balance unless the pressure-point weight is about 2000.
- Change turn rate only early in a step.
- Leave room for narrow steps.
- Speed has a cliff: 2.0 held, 2.1 fell.

**Notes that held:** whole-body solve; angular-momentum capture point; 0.28 s steps; twisting stance foot; colliding legs; locked knees; tilt-jump detection; weak-knee factor; rerunning fallen seeds.

**Wrong or misleading here:**
- The task weights. Taken as listed, in my units, the pressure point was ignored and the robot barely accelerated.
- Speed setting 2.4 to 2.5: fell about every 6 s.
- Turning at 0.7 rad/s: too sharp.
- Lowering the pelvis for long steps by the full 6 cm: seemed to hurt.
- Ice "no effect": the stance foot twisted much more, up to 0.9 rad.
- The tilt window misses a jump that happens while the robot is down. I added a flat-foot check at stand-up.

**Not usable directly:** masses, hip offset and foot limits (different body).

**Unclear:**
- Payload mass estimate stayed near zero, yet payload trials went fine.
- I didn't confirm which message layouts appeared. All three convert identically on made-up data, and three of the four new_firmware trials after the gait worked had no falls (the fourth, 0.755, had none either).
