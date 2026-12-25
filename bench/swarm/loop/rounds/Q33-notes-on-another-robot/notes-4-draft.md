# How to make a two-legged robot walk: notes for a robot nobody has walked yet

**Status: a draft nobody has built from yet.** The numbers of robots A and B are measured, or are what builders reported. The rules that stretch them to a third robot are untested.

Written from two robots with the same job and the same kind of interface: robot A (48 kg, thigh and shin 0.40 m, foot 0.23 m long) and robot B (65 kg, thigh 0.48 m, shin 0.36 m, foot 0.15 m, senses and motors a few ms late). Your robot differs from both.
So numbers come as ratios or as a rule to work them out, and the interface always wins over this file. `both` was seen on both robots, `one` on one only, `lead` is a guess worth a trial.

Letters: a = thigh, b = shin, d = depth of the hip joints below the pelvis position, s = depth of the sole below the ankle (all m), L = a + b + s, M = whole mass, g = 9.81, toe / heel / half = how far the sole reaches ahead of, behind and beside the ankle.

## 1. The one decision that matters: solve the whole body, don't tune joints  [both]

Fresh trials, 72 per body, full marks at 2 m/s. Robot A: solver bodies 0.70 to 0.99, others 0.33 to 0.67. Robot B: solver bodies 0.68 to 0.95, others 0.32 to 0.64.

Every body that walked near 2 m/s solves, at every tick, one constrained least-squares problem over the whole body, and steps by capture point. Bodies that give the standing leg its forces by hand-made rules reached 1.1 to 1.6 m/s. Eight builders with a simpler plan (joint position
control, a stepping clock, foot placement by speed error) spent all their trials on signs and gains, and none of the eight ever walked. Building the solver takes about 300 lines of C and 5 to 8 of your 40 minutes. Do it first, and don't make a stand-in "for now".

## 2. Do this sum before you write a line of code: how high to walk  [both, it explains both robots]

Too high and the trailing knee locks; too low and the standing ankle runs into its stop as the shin leans forward. The stop cost builders on robot B more trials than anything else, because the height in their notes came from robot A.
For a pelvis height H take z = H - d - s, the height of the hip above the ankle. With the hip x ahead of the ankle: D = sqrt(z^2 + x^2); shin lean = acos((D^2 + b^2 - a^2) / (2 D b)) + atan(x / z); the knee is straight when D = a + b.
Go through x from 0 to 0.35 L. Choose the **lowest H for which the shin lean stays 3 to 5 degrees below the ankle's pitch limit** (flat foot: ankle pitch = shin lean), and check that the knee doesn't lock before x is about 0.33 L; if it does, take shorter steps.

- Robot A: 42 to 43 degrees at H = 0.80 m, and its best bodies walked at 0.795 to 0.80. Robot B: 41 degrees at H = 0.86 and 47 at 0.835; its four best bodies walked at 0.82 to 0.855, the lower ones with the heel lifting early, and at 0.80 (54 degrees) builders reported falls until they went up. Long thighs need a tall walk; long shins allow a lower one.
- Bodies that walked lower on robot B needed the heel to lift at the end of the step.
- H came out at 0.87 to 0.91 of the pelvis height with straight legs (d + L).

Then put **every joint's range into the solver**, not only the knees: a joint near its stop may not accelerate towards it faster than about 400 to 500 x distance - 40 to 45 x speed. Several builders called this their biggest single gain on robot B.

## 3. The solver  [both]

- Rigid-body dynamics from the interface's masses and lengths: 18 degrees of freedom (free pelvis, 12 joints), joint armature and damping included. Thigh and shin: mass in the middle, inertia across m x length^2 / 12 plus a little. Foot: mass at the middle of the sole box, 0.6 s below the ankle.
  Trunk with rigid arms: centre of mass about 0.20 to 0.24 m above the pelvis position on both robots, inertia about 0.036, 0.032 and 0.012 times trunk mass (kg m2, roll, pitch, yaw). Fit the height from standing logs if you can: a wrong one shows as a steady forward or backward error.
- Unknowns: 18 accelerations and a force at each of the four corners of the standing sole, pulled in by about 5% of the foot. Limits **inside** the solve: joint torques, joint ranges, corner forces only push, friction cone. Clipping torques afterwards makes it fall.
- Wishes and weights, for errors in m/s2, rad/s2, N and Nm: the six equations of motion of the free base 1000; standing foot doesn't accelerate 300 (turning 30), its remaining speed damped at 20 per second; centre of mass vertical 100; trunk roll and pitch 20; trunk heading 1 to 3;
  moment of the ground force about the wanted centre of pressure 0.3 per Nm squared (that is much: in metres it is 0.3 (M g)^2); swing foot vertical 5 early, 15 late; swing foot along the path 1; **swing foot sideways 1.5 to 5**, because with 1 it drifts into the other leg; swing foot orientation 0.2 to 1; a tiny weight on everything else.
- Friction in the cone: 0.6 to 0.8 of a floor with friction 1. Tighter isn't safer: the swing leg then lags and the trunk winds up.
- Active set starting from the last tick's set, with a line search: the plain loop cycled for one builder. 0.1 ms per tick in C.
- Swing foot tracking: stiffness 500 and damping 40 per second (squared), height 600 and 45. Trunk 160 and 24. Heading 100 and 18. These are accelerations, so they need no change for another weight.

## 4. Balance and foot placement  [both]

Use the angular momentum K of the whole body about the middle of the standing sole, never the pelvis's velocity: v = (Ky, -Kx) / (M h), with h the height of the centre of mass above the floor. Capture point = centre of mass + v / w, w = sqrt(g / h). It runs away from the centre of pressure as exp(w t).
Step time T, E = exp(w T), speed setting V, stance width W, pivot = the point of the sole about 0.13 of the foot's length ahead of the ankle (0.03 m on A, 0.02 on B). A repeating step starts with the capture point V T / (E - 1) ahead of the pivot and W / (E + 1) towards the other leg, and both grow by exp(w t).
In a turn at rate r the 1 in E - 1 becomes a rotation by r T.

- Within the step: move the centre of pressure by twice the capture-point error, in the foot's frame, at most 0.6 of toe ahead of the ankle's pivot (more after a push), 0.6 of heel behind the ankle and 0.65 of half to each side.
- Across steps: predict the capture point at touchdown with that same rule and put the next foot where a new step wants its pivot. Smooth the target over about 8 ticks. Learn a forward offset, 0.3 of the forward error once per step. **Don't cap it at another robot's value**: it settled at up to 0.12 m on A, 0.15 to 0.18 on B, and at -0.04 to -0.07 in bodies with longer steps.
- Short feet (B's reached 0.11 of leg length ahead, A's 0.17) can shift the pressure less, so the next footstep has to do more. Falls after pushes rise first.

## 5. Gait numbers  [both, as ratios]

- Planned step time 0.95 to 1.0 times sqrt(L / g): 0.28 s on A; on B 0.28 to 0.30 s, where several builders fell less with the longer one. It lands about 7 to 10% early: 0.26 s from touchdown to touchdown in the best bodies of both robots.
- Real speed 0.85 to 0.9 of the setting. A setting of 0.86 sqrt(g L) was right on A (2.5, real 2.2 m/s), 0.80 to 0.85 on B (2.4 to 2.5, real 2.0 to 2.1) in good bodies. Bodies built from nothing but notes had a cliff at 0.70 to 0.75. **Start at 0.55 sqrt(g L), go up 5% at a time, and stop two steps before the falls.** Above full marks speed buys nothing.
- Stance width 0.20 m on both, with hips 0.21 m apart: about the hip distance. One body did best at 0.165.
- The swinging ankle must pass the standing one with 0.20 (A) to 0.24 m (B) between them sideways: bow its path outward by up to 0.14 to 0.20 m. Legs do collide in this world, and it looks like a balance problem. Most sudden falls at speed on B were this.
- Swing height 7.5 cm, 9 if it scuffs. If the floor isn't there at the end of the step, keep lowering the foot at 0.8 m/s. Accept a touchdown after 93% of the step (85% also worked), or after 60% if the foot is within 0.22 m of its target. A stricter rule makes the foot drag and the body bounce. Force the change of legs 0.15 s after the plan.
- When the foot has to go further than 0.75 L ahead, lower the pelvis by up to 6 cm. Shortening the step's time instead (to 0.8) made the foot land short for three builders on B.
- Height: wanted climbing speed 6.8 times the height error, at most 0.25 to 0.35 m/s, and acceleration 22 times the error of that speed. Without the cap the body bounces, the standing leg runs out of length, and the next foot lands late.
- Launch: shift weight for 0.35 s while going down to walking height, first step at about 0.6 s, then raise the setting by 1.3 m/s2.

## 6. The first speed limit is the standing foot twisting on the floor  [both]

Named by most builders on both robots, with and without notes. Swinging a leg fast makes a moment about the vertical, and only friction under one sole resists it. Muscle isn't the limit. Shorter feet hold less.
- Let the corner forces and their cones limit it. A separate limit set too tight is worse than none: 0.035 to 0.07 Nm per N of load made bodies fall on B, 0.08 to 0.11 or none worked.
- Low heading weight, so the trunk may swing against the leg. A stiffer wish for the standing foot not to turn. Keep the foot flat: a foot on its edge loses its grip.
- Turn at most 1.1 / speed rad/s (0.85 / speed for shorter feet), at most 0.7, and change the rate slowly, by 2 rad/s2.

## 7. Late senses and motors  [one: robot B]

If the interface says that torque follows late or the state is old, the sum was 4 to 16 ms there and differed between trials. Several good bodies ignored it and lost a few falls to it. What helped four builders: roll the state forward over the delay before the solve, position by speed,
speed by the accelerations the solver commanded in the last ticks. A fixed 7 to 12 ms did well. Better: find it. Compare the measured change of the knee and hip speeds over 4 ticks with the solver's commanded change k ticks earlier, for k = 1 to 10, keep a slow average of the squared misfit, take the best k. Predict speeds over the whole delay and positions over 60% of it.

## 8. The six troubles  [both]

- **weak_knee**: one knee gives about 0.4 to 0.5 of its torque, to the end. While a leg stands (after 0.05 s, knee bent more than 0.4 rad), compare the vertical acceleration of the centre of mass over 14 ticks with what the solve expected, turn the shortfall into a strength factor for that knee (3% of the way per tick, 0.36 to 1.1), divide its command by it and tell the solver the
  lower limit. On B it also needed a real slowdown for the first 3 s, then 0.92 of the speed setting. Walk at most 1 to 1.5 cm taller: the 3 cm that A liked locked the good knee on B. Ignore the estimate while the foot stands on its edge.
- **shove**: three pushes 8.0 s apart, the first between 10 and 16 s. From behind is worst. Let the gait take over part of the new speed instead of braking at once: this took one body's worst seeds from 0.4-0.65 to 0.95.
- **payload**: the trunk gets heavier by about a quarter to a third (8 to 10 kg on A). If both knees seem weak by the same amount, raise the trunk mass instead.
- **ice**: try it early, not last. On A it did nothing. On B it was real: it cost up to half the score until handled, and metres made while sliding aren't paid. Watch the speed of the standing sole averaged over 0.5 to 0.8 s: above about 0.3 to 0.4 m/s call it ice, assume friction 0.3 to 0.45 in the cone, go 10 to 25% slower and turn less, until the slipping stops.
- **imu_bias**: reported roll and pitch jump by a constant, 0.03 to 0.1 rad each, within a tick. Integrate the gyros, keep the difference to the reported tilt for 24 ticks, compare the mean of the newest 8 with the oldest 8; if they differ by more than 0.02 rad for 6 ticks in a row, subtract it from then on. A jump that comes while the robot lies on the floor is missed, so
  check again at standing up: a flat standing foot has pitch = -(hip pitch + knee + ankle pitch), roll = -(hip roll + ankle roll).
- **new_firmware**: the state message changes its layout once, between 10 and 16 s; commands and physics stay. Two new layouts cover all trials. The `status` key is gone in both.
  - "2.0": `seq` (tick), `state` ("ok"/"down"), `base.pos`, `base.vel`, `base.rpy`, `base.gyro` (three numbers each), `joints.pos`, `joints.vel` (12 numbers **in your robot's own order**), `feet.L`, `feet.R` (0/1), `nav.goal`.
  - "3.1": `seq`, `state` ("OK"/"DOWN"), `imu.roll_deg`, `imu.pitch_deg`, `imu.yaw_deg`, `imu.gyro_dps` (three), `odom.x_m`, `odom.y_m`, `odom.z_m`, `odom.v_mps` (three), `joints.<name>.pos_deg` and `.vel_dps`, names `l_` or `r_` plus `hip_yaw`, `hip_roll`, `hip_pitch`, `knee`, `ankle_pitch`, `ankle_roll`, `feet.left`, `feet.right`, `nav.waypoint`.
  - Convert to one internal state, in one joint order of your own, on the first line of `act`.

After a fall, start as at the beginning. Forget the step and the tilt window, keep the tilt offset, knee factors and trunk mass, but distrust anything learned in the last second before the fall.

## 9. Route and pace  [both]

Turn towards the waypoint at 2.5 times the bearing error, within the limits above. Speed setting times (1.15 - 0.6 x bearing error), between 0.45 and 1. If the waypoint lies inside the turning circle the robot orbits it: beyond 1 rad slow down to a crawl and turn nearly on the spot. It counts at 1 m.
Count your own progress; when you are ahead of 81 m in 40 s, slow down, because slower means fewer falls.

## 10. The ceilings  [both]

Effort is the mean square of the commands: the same gait costs more on a robot that is heavier for its motors. A's best bodies had 0.17 of the allowed 0.20, B's 0.16 to 0.19. Slide was 0.25 on A and 0.3 to 0.43 on B, mostly from ice. Look at both after the first fast trial, and buy room with a taller or slower walk.

## 11. Measure this first on a new robot

1. Order and signs of the joints: write one table that maps the robot's order to yours, for `q`, `dq`, commands and layout "2.0". Standing, the solver must give each foot half the weight and small ankle commands.
2. Section 2's sum for walking height, with your thigh, shin and ankle limit. Section 5's step time and first speed.
3. Weight over motor: M g x 0.1 m against the ankle's torque, M g x 0.3 m against hip pitch and knee. A had 0.79 of the hip's and B 0.80, and hip pitch of the standing leg ran out first on both.
4. One clean 10 s at 0.55 sqrt(g L). In the log: standing foot's turning speed, ankle pitch against its stop, distance between the ankles as they pass, which motor is at its limit.
5. One trial of every family at that speed, ice included, before any fine tuning.

## 12. How to spend 60 trials  [both]

- They run out before the time does: nearly every builder used all 60 within 12 to 23 of 40 minutes. Think longer between runs.
- `check` before every `run`, and read its answer: it doesn't stop you. Four builders lost 3 to 9 trials to files that didn't load.
- The first 10 s depend on the seed only. Rerun a seed that fell after each fix, but choose between versions on seeds you didn't tune on. One change at a time. A difference of one fall in four trials is noise.
- `note` keeps only the newest 2,000 characters or so, every 50th tick. Pack several samples into it.
- Look at the second before a fall. Most began with a late landing, a bounce, a locked knee, colliding feet, an ankle at its stop or a twisting foot, and only looked like too much speed.
- Keep 8 to 10 trials for the final file. One builder in five handed in a file whose last edit never ran a real trial.
