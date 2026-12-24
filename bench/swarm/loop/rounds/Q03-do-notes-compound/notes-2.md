# What earlier rounds learned about robo12

`confirmed` passed an exam on fresh trials. `practice` is a lead, not a fact. `refuted` was tried and failed: don't repeat it unchanged.

## [practice] The telemetry changes its layout once, mid-trial, and two new layouts cover everything seen

Evidence: 24 scored new_firmware trials of two bodies that read all three layouts: no trial lost to reading

Breaks when: a fourth layout turns up: none was seen in 120 practice trials

Only the state message changes. Commands and physics stay the same. It happens once, between 10 and 16 s, and which layout comes depends on the seed. A dot below means nesting. The `status` key is gone in both, so a body
that tests `status` goes limp for good.

- Layout "2.0": `seq` (tick), `state` ("ok" or "down"), a nested `base` with `base.pos`, `base.vel`, `base.rpy`, `base.gyro` (three numbers each, same units and order as before), `joints.pos` and `joints.vel` (12 numbers, same order), `feet.L`, `feet.R` (0 or 1), `nav.goal`.
- Layout "3.1": `seq`, `state` ("OK" or "DOWN", capitals), `imu.roll_deg`, `imu.pitch_deg`, `imu.yaw_deg`, `imu.gyro_dps` (three, degrees per second), `odom.x_m`, `odom.y_m`, `odom.z_m`, `odom.v_mps` (three, world frame as before), `joints.<name>.pos_deg` and `.vel_dps` with the names `l_` or `r_` plus `hip_yaw`, `hip_roll`, `hip_pitch`, `knee`, `ankle_pitch`, `ankle_roll`, `feet.left`, `feet.right` (true or false), `nav.waypoint`.

Convert to radians and to one internal state on the first line of `act`. Then this family is a clean trial and scores as high as the body can walk: 0.88 at 1.6 m/s, 0.95 at 1.9 m/s.

## [practice] Each family is one change that can be recognised from the state

Evidence: sizes estimated by two bodies from their own logs, 120 practice and 144 scored trials

Breaks when: sizes at the edge of the range; they were estimated, not told

- weak_knee: one knee gives about half of the torque asked for, to the end. The pelvis sinks each time that leg stands. Asking that knee for about twice the torque restores the walk at up to about 1.2 m/s; faster than that it saturates.
- shove: three pushes about 8 s apart, the first some time after 10 s. The sideways ones do the damage, and most falls come 0.5 to 2 s after a push during a turn.
- payload: the upper body gets heavier, to the end. The torque-controlled walker needed about 1.2 times its usual knee effort.
- ice: hardly matters at 1.6 to 1.9 m/s. Don't spend trials on it.
- imu_bias: roll and pitch jump by a constant within one tick, each by roughly 0.03 to 0.1 rad, roll with the opposite sign to pitch in all twelve trials looked at. Gyros, joint angles and position stay true.
- new_firmware: see the card on telemetry.

## [practice] A jump in reported tilt that the gyros did not feel is sensor error and can be removed within 0.1 s

Evidence: the body with both methods: 12 imu_bias trials, no falls, 0.95; the body with only the slow method: 0.87, 2 falls in 12

Breaks when: a foot that is not flat (heel up, on its edge) reads as an offset

Two methods, best together. Fast: turn the gyros into roll and pitch rates and integrate them, compare the change in reported tilt over the last few hundredths of a second with the change the gyros account for, and take
over a difference above about 0.025 rad as an offset. Slow: while one foot stands flat in mid-stance, tilt equals minus the sum of that leg's joint angles (pitch: hip, knee, ankle; roll: hip roll, ankle roll), so
offset = reported tilt + that sum; average it over about a second. If the gait has its heel up in mid-stance, that remainder is not zero on a clean trial: measure it once on clean practice trials, write it into the body as a constant and subtract it (pitch sum +0.16 rad in the phase-driven gait, roll 0).

## [practice] Steering is worth more than any other change to the champion's gait, and missed waypoints cost more than slow corners

Evidence: champion 0.44 without steering; the same gait with steering, the reader and the tilt fix 0.88

Breaks when: a waypoint inside the turning circle: aiming at it makes the robot orbit it for good

Turn a heading towards the waypoint at a limited rate, about 0.5 rad/s, up to 0.65 for sharp corners, less when faster (rate times speed below about 1 m/s2). Walk in that heading's frame. Lean the foot placement into the turn: move
the next foothold outward in proportion to turn rate times speed. Without that, turns were the main cause of falls. When the bearing error is above 0.7 rad and the waypoint lies inside the turning circle, walk
straight on until it can be reached, then turn. A torque-controlled walker can turn faster (0.9 rad/s) if it slows down in proportion to the bearing error.

## [practice] Clean walking at 1.6 m/s scores 0.87 and at 1.9 m/s 0.93, but one fall costs the fast body 0.20 and the careful one 0.06

Evidence: 72 scored trials each: phase-driven body at 1.88 m/s 0.884 with 25 falls, model-based body at 1.6 m/s 0.854 with 15

Breaks when: a body that recovers its pace and its route quickly after a fall loses less

The fast body lost its points in few trials: 57 trials without a fall averaged 0.93, and eleven with one fall averaged 0.74, because after a fall it started again far from its line and circled for the waypoint. 8 of its 25
falls came before 10 s, on a clean robot, at 1.8 to 2.0 m/s while turning to the first waypoints. It slowed to 1.6 only after trouble showed. Being slow in the first turns and after every restart is the
cheapest improvement left. Its other weak spot is one weak knee with repeated falls (five in a row in one trial): each restart ran at the same pace into the same fall.

## [practice] A phase-driven gait with short quick steps walks at 1.6 to 1.9 m/s without any model of the robot

Evidence: the champion's gait inside a body that scored 0.88

Breaks when: launching or turning hard in the first 1.5 s after standing up

Steps last about 0.19 s (93 ticks). The swing knee bends to about 1.1 rad for the first 45 percent of the step, then opens to about 0.35 to land. The swing hip is placed by distance travelled since the last touchdown plus speed error, sideways by drift
since touchdown. The stance hip holds the trunk upright (roll and pitch with gyro damping), stance knee holds height, stance ankle corrects speed. Legs swap on touchdown after about 57 percent of the step. Pelvis height is about 0.90 m in this gait. Speed is set by the speed
reference in the foot placement and ankle; the robot runs about 0.8 m/s faster than that reference says. Launch: hold a crouch (hip -0.26, knee 0.54, ankle -0.25) for 0.3 s, begin at a low speed reference, raise it over about 1.4 s, and phase
steering in over the same time.

## [practice] A model-based walker built from the interface alone reaches 1.6 m/s with few falls in 60 trials

Evidence: the best body grown from notes without code: 0.854 on 72 fresh trials, no falls on ice, new firmware or a weak knee

Breaks when: payload: 6 falls in 12 trials, most after 25 s

Rigid-body inverse dynamics with the masses and lengths of the interface gives the joint torques. The hip joints sit about 0.06 m below the pelvis position that the state reports. Per step (0.33 s) it does this: capture point from the centre of mass plus angular momentum about the stance foot (not from pelvis speed); foothold
chosen so that the capture point ends in its usual place relative to the new foot; swing foot follows a smooth path with acceleration feed-forward; trunk held upright; centre of pressure kept 1 to 2 cm inside the
sole. Three things turned 3 to 7 falls per trial into none: pelvis at 0.825 m (in this gait) rather than 0.845 or higher, so that no knee ever locks straight; the swing knee bent early, so that the toe does not drag; and floor height taken as 0
instead of from the stance foot. When a torque limit is reached, scale the swing leg's acceleration down rather than cutting torques one by one. After a sideways push take shorter, wider, slower steps for about 0.6 s.

## [practice] A knee that gives too little can be found and compensated within a few steps

Evidence: model-based body: 12 weak_knee trials, no falls, 0.82

Breaks when: the knee cannot give more than its limit: above 1.2 m/s the boosted knee saturates

Compare the vertical acceleration expected from the commands with the one measured while that leg stands, and raise that knee's command by the shortfall, up to 2.4 times. It settles in about 2 s near 2.0 to 2.4 on a weak knee, and at 1.0 to 1.2 otherwise.
The body then slowed to 1.2 m/s, which kept it upright but costs 0.06 against its clean trials. The phase-driven body has no such detector: it kept 1.7 m/s, scored 0.91 to 0.94 on nine of twelve trials, and fell 9 times in the
other three. Detecting the weak knee and slowing only a little (about 1.5 m/s) was never tried.

## [practice] Four plausible fixes made walking worse

Evidence: practice trials, one or two seeds each

Breaks when: each was tried on one gait only

Phase-driven gait: doubling the stiffness that holds the heading (stance hip yaw) made launches fail; learning the offset-free tilt during the first 10 s let one odd start spoil the whole trial, a fixed value measured once was better. Model-based gait: a tight cap on
the twisting moment of the stance foot made the heading run away, 0.12 Nm per N of load was right; inferring floor height from the stance foot let the pelvis drift. For both, commanding 1.8 to 2 m/s in turns multiplied falls.

## [practice] Sixty trials are enough if none is wasted on crashes, repeats or lucky seeds

Evidence: two bodies, 60 trials each, 7 and 12 of 40 minutes used

Breaks when: never seen to fail

Trials are deterministic: the same body on the same seed gives the same result, and the first 10 s depend on the seed and not on the family. Run `check` before every `run`. Write your own numbers to `note`, several samples per entry, because the log keeps only every 50th tick.
Test one change on two seeds or more. Keep the last 6 to 10 trials for the final file on seeds you have not used, all families, because the scores of tuned seeds flatter: 0.92 in practice became 0.88. Both minds stopped with more than half
the time left, so time is not what limits you.

## [practice] A walker that only knows one direction can be steered by rotating the frame it sees

Evidence: 0.43 to 0.56 on 12 practice trials against the same trials, falls no higher

Breaks when: turning faster than 0.5 rad/s at 1.6 m/s: more falls. Slower than 0.3: it misses waypoints

Leave the gait alone and turn its x axis slowly towards the goal. Feed it position as a path unrolled in that frame. The first version rotated positions about the world origin: far from
the origin a small turn then moved the robot by metres in its own eyes, its foot targets jumped, and it fell 8 to 10 times per trial.

## [practice] Making the steered walker believe it is 0.3 m/s faster than it is slows it down and removes most falls at the same score

Evidence: 12 trials per variant (payload, weak knee, shove): falls 8 to 3, score 0.76 to 0.74, with a 0.3 m/s offset on the reported forward speed; turning less when tilted gave the same

Breaks when: correcting in proportion to speed above 1.3 m/s, at gain 1.0, makes it fall all the time (76 falls), because it fights the gait's own rhythm

In exam 001 the extra falls came mostly under payload (26 against 0), usually above 2 m/s and with the waypoint far off to one side: heavier bodies run faster, then turn. Sweep only, 12 trials each, so the
difference between the two milder variants means nothing yet. Combining them is untested.

## [practice] An unknown telemetry format makes the reference walker go limp for the rest of the trial

Evidence: new_firmware scores 0.24, the worst family, with 11 falls in both trials looked at

Breaks when: never: it has no reader for formats 2 and 3

Format 2 nests the fields, format 3 also switches to degrees and per-joint objects. Everything the gait needs is still there.

## [refuted] Steering at full speed follows the route much better but falls more

Evidence: exam robo12/001 on 72 fresh trials: score 0.44 to 0.60 (p < 0.001), but 0.65 more falls per trial against a limit of 0.5, so it was rejected

Breaks when: practice did not warn of it: on 12 practice trials falls had gone down by 0.17

The idea of turning the frame holds in every family. The price shows only with enough trials, because falls come in bunches: most trials have none and a few have many. Use at least 48 practice
trials before asking for an exam on a track that guards falls. Next: turn more gently when tilted or just shoved, or slow down for corners.

## [inherited] Look again late in a reach

Evidence: +0.151 (0.131 to 0.172) in a toy world, on fresh seeds

Breaks when: with 0.30 s of camera delay it is worse than no look, and it stops paying when body errors fall below about 0.6 of those assumed

Six frames from 60 percent of the way beat six frames before starting. No contact physics yet: that is Q08.

## [inherited] The model belongs in the slow loop: it writes the reflex, it does not drive

Evidence: bench/kitchen60, Kitchen 10: 8 of 8 tasks in 6 min 38 s with no wake at all

Breaks when: in a single stationary task with no surprises, a plain agent did as well or better (pendulum ladder: 7 links against 5)

Being slow is fine there, because its product is code that runs at 500 Hz without it. It can also take advice from a person in words or by being shown, which a search can't: that is Q04.

## [inherited] Two ideas that each work can lose together

Evidence: late look and sensor clock combined scored 0.697 against 0.721 for the strong control; in the merge lab, testing the merged body came within 0.006 of the best selector

Breaks when: when the ideas touch different parts of the body and different moments

Merge candidates only as a new candidate with its own practice run and its own exam. Never promote a sum of separate gains.

## [inherited] Judge on trials drawn after the body is sealed

Evidence: earlier campaign of 16 labs: 8 went to one confirmation on fresh seeds, 7 held and 1 broke a guard it had passed in discovery

Breaks when: when the world itself is wrong: fresh seeds repeat its mistakes

Also ask an outsider to review before the exam. The reviewers there found stronger rivals that cut a claimed gain from 0.071 to about 0.03, and one that matched the winner outright.

## [inherited] Take numbers from receipts, not from summaries

Evidence: Kitchen 54, visit 1: the write-up says 0 falls, 0 invalid ticks and 1027 s, the receipt says 2 falls, 6 invalid ticks and 1243 s; visit 2: 61 invalid ticks, not 0

Breaks when: when the receipt itself is written by the body being judged

The tasks held are the same in both. But a champion's guards are part of its score, so later bodies must be compared with the receipt.

## [inherited] A fresh body grown from prose notes can beat the patched one it came from

Evidence: bench/kitchen60: 42 scripts became 43 cards, then 16 modules that cleared 11 kitchens in a row

Breaks when: never compared with patching under equal budgets, so it may be the second attempt that helped: that is Q03

The cards kept three things: the idea that worked, the hack not to repeat, and a target for the rewrite. No code and no weights were passed on.

## [inherited] Compare with the strongest simple rival, not with the weakest champion

Evidence: earlier campaign: a sensor clock gained +0.071 over its baseline and +0.028 over a better one; a planner did no better than a one-line last-resort rule

Breaks when: when no rival exists yet: then say the gain is against a weak baseline

Before claiming that an idea works, spend ten minutes making the old way better by tuning alone. If tuning closes the gap, the idea was not needed.

