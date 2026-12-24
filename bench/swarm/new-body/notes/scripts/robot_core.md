# `robot_core.py`

## Role
The single hardware model everything imports, in standard-library Python: joint map, limits, gains, motor limiter, kinematics, centre of mass (CoM), mirroring, fixture frame, and the once-per-tick feature dict. Written in the first ten minutes and changed only twice afterwards.

## What worked (keep the idea)
- **One full-body tree taken from the robot's own URDF:** 30 links, 36.17 kg, fingers lumped into the wrist. Position, Jacobian, exact CoM, CoM Jacobian and gravity torque all come from it. One cached solution per tick is shared by all modules (about 0.11 ms, timed for these notes).
- **Gravity feed-forward on waist and arms.** Minus measured motor torque, it estimates the force on the hand.
- **Every command states its torque.** The wire keeps the last torque it was sent. Until each command said zero explicitly, a reach's gravity torque stayed on while the robot walked.
- **One limit policy:** 0.03 rad inside each limit, shrinking to a tenth of the range on narrow joints.
- **Motor limiter:** driving torque fades from 83% to 94% of rated speed, then brakes at 5% of maximum torque. K11 saw 3 velocity-clamp ticks in 2.5 million.
- **One fall predicate:** upright cosine below 0.72, pelvis below 0.45 m, or below 0.55 m with under 200 N on the feet. The old height dead zones are gone.
- **Feature dict of plain JSON:** heading-frame CoM error and velocity, capture point and its margin inside the foot polygon, foot loads, `down`, the eight range rays and a validity flag. Pelvis angular velocity arrives in the pelvis frame and is rotated to world here, once. CoM velocity is pelvis velocity plus a smoothed derivative of the CoM offset (weight 0.12 per tick).
- **Sole model:** corners 12 cm ahead and 5 cm behind the ankle, 3 cm each side; sole centre 3.5 cm ahead of the ankle.
- **Fixture frame:** +y into the fixture, +x right when facing it, +z up.

## Conventions worth restating
- Joints: left leg 0–5 and right leg 6–11 (hip pitch, roll, yaw, knee, ankle pitch, roll); waist 12–14 (yaw, roll, pitch); left arm 15–21, right arm 22–28 (shoulder pitch, roll, yaw, elbow, wrist roll, pitch, yaw); hands 29–35 and 36–42.
- Mirroring swaps sides and negates roll and yaw joints. On each hand the first thumb joint keeps its sign and the other six flip.
- The physics caps body gains at kp 250 and kd 40.

## What failed or cost time (do not repeat)
- The first fall predicate counted a crouch carried by the feet as a fall.
- Lying down, take yaw from where the feet or head point, not the forward axis.

## Old cards
Right: `l0_spec` (joint map, motor curve, single limit policy), `prim_spec` (serialisable features, validity flag), `prim_frame` (frame convention), `l0_com` (arm chain, sole centre). Irrelevant once the tree was exact: both fitted CoM regressions.

## What was still weak at the end
- The CoM knows only the robot. A held object, or a hand leaning on a worktop, is not in it.
- Hand force is inferred from arm motor torque: a shoulder or elbow resting on a counter reads as hand force. The body had no touch sensing to tell them apart.
- Range is eight waist-height rays at 10 Hz. Nothing measures range above or below that ring.
- Pelvis pose and velocity come from the simulator; there is no state estimator.

## Refactor target
Keep one file and one tree. Drop unused gain presets and helpers, and leave room for a carried load and measured contacts.

## Added on request: rated joint speeds
In rad/s: hip pitch, hip yaw and waist yaw 32; hip roll and knee 20; ankles, waist roll and waist pitch 30; shoulders, elbow and wrist roll 37; wrist pitch and yaw 22. These come from the generation before the last one. The simulator does not enforce them; fading torque from 83% to 94% of these speeds is the body's own job.
