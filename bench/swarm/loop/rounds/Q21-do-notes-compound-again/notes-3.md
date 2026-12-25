# What earlier builders learned about robo12

`confirmed` was measured on fresh trials, `practice` is a lead. Third edition: written from the two best bodies so far (0.99 on 72 fresh trials each, one of them falling 2 times in 72 trials, the other once) and from
what 24 builders reported. Cards that builders found wrong are corrected here, cards nobody used are gone.

## [confirmed] A body that walks 2.2 m/s and rarely falls scores 0.98 to 0.99

Evidence: 72 fresh trials per body. Eight bodies that improved an earlier walker: 0.957 to 0.991. Eight built from notes: 0.70 to 0.92. Eight built from nothing: 0.33 to 0.67

Breaks when: speed is pushed past 2.4 m/s: a speed setting 0.05 higher with faster turns gave six falls in eight trials

Among bodies that don't fall, the score is simply metres walked out of 80. The best of those built from notes walked 1.9 to 2.0 m/s, the weaker ones 1.6 to 1.8. So first get a gait that doesn't fall at 1.7 m/s, then raise speed. A real 2.2 m/s is needed for full marks,
because launch and corners cost about 4 s (a body with a weak knee gets there at 2.0 to 2.1 if it was fast before). The ceilings are far away: the best bodies slide 0.23 to 0.25 m/s and have an effort of 0.17 at 2.2 m/s, slower ones 0.08 to 0.2 and 0.10 to 0.13. All good bodies share one design, described below. No body that instead gave the standing leg torques by hand-tuned rules came above 0.67.

## [confirmed] Design: every tick, one constrained least-squares problem over the whole body

Evidence: all eight bodies at 0.957 or better, and most of those built from notes, work this way

Breaks when: torque limits are applied after the solve (clipping) instead of inside it

Build the rigid-body dynamics from the masses and lengths in the interface: 18 degrees of freedom (free pelvis and 12 joints), with joint armature and damping. The hip joints sit 0.06 m below the reported pelvis position. Trunk mass 31 kg, its centre of mass about 0.20 m above the pelvis position, inertia about 1.1, 1.0 and 0.35 kg m2.
Unknowns: 18 accelerations and a force at each of the four corners of the stance sole. The equations of motion are a near-hard constraint. Thighs and shins have their mass in the middle and the inertia of uniform rods (0.065 and 0.042 kg m2 across), the foot has its mass 3.5 cm ahead of the ankle and 3.5 cm below. The wishes, with rough weights: equations of motion 1000; stance foot doesn't accelerate 300 (its remaining speed damped at 20 per second);
vertical acceleration of the centre of mass 100; centre of pressure where the balance rule wants it 30; trunk upright 20; height of the swing foot 5 early and 15 late in the step; trunk heading 3; horizontal path of the swing foot 1. Inequalities: every joint torque within its limit, friction cone 0.6, corner forces only push, swing knee and stance knee not below about 0.08 rad. A plain active-set loop that starts from the last tick's active set needs one or two passes. In C this takes about 0.1 ms per tick; in numpy it is about 0.7 ms.
Joints that hit their limit must become constraints and the rest be solved again. Scaling the swing leg's acceleration down instead, as the last edition said, made feet run away. So when motors run short, the swing foot's horizontal path gives way first.
The motor that runs out first is the hip pitch of the standing leg: at its limit during about a fifth of all ticks at 2.2 m/s. Knees rarely are, unless weak.

## [confirmed] Balance: the velocity that counts comes from angular momentum about the stance foot

Evidence: same bodies

Breaks when: pelvis velocity is used instead: it wobbles with every leg swing

Take the angular momentum L of the whole body about the middle of the stance sole (below the ankle), world axes, and divide by mass and height h of the centre of mass above the floor: v = (Ly, -Lx) / (m h) is the effective horizontal velocity. Capture point = centre of mass + v / w, with w = sqrt(g / height), about 3.4 per second. During a step it runs away from the centre of pressure as exp(w t).
Each step has a reference path for the capture point that repeats from step to step. With step time T = 0.28 s, E = exp(w T), speed setting V and stance width W, measured from a pivot 0.03 m ahead of the stance ankle: the step starts with the capture point V T / (E - 1) ahead of the pivot and W / (E + 1) towards the other leg, and both grow by exp(w t).
At V = 2.5 that is 0.46 m ahead and 0.06 m inward. In a turn at rate r the 1 in E - 1 becomes a rotation by r T, which moves the start point to the side by itself. Two controls keep it there. Within the step: shift the centre of pressure by twice the error (error of the capture point against its reference), in the frame of the foot, limited to 0.08 m behind, 0.09 to 0.115 m ahead of the pivot and 0.035 m to each side. Across steps: predict the capture point at touchdown, with that same centre-of-pressure rule, and put the next foot so that its pivot has the capture point where a new step wants it. Smooth the target over about 8 ticks. A learned forward offset removes the steady error: move it by 0.3 of the forward error once per step, between -3 and 12 cm.

## [confirmed] Gait numbers that work at 2.2 m/s

Evidence: measured from the best body: about 0.26 s from touchdown to touchdown, pelvis height 0.80 m, 2.2 m/s before trouble starts, no falls outside pushes in 18 practice trials

Breaks when: pelvis at 0.83 m or higher at this speed: the trailing knee locks

- Planned step 0.28 s (it lands a little early, at about 0.26 s), shorter when the new footprint has to be further than 0.66 m ahead of the standing one or 0.32 m aside, never below 0.8 of the plan. Stance width 0.20 m between footprints. A plan of 0.25 s fell more after pushes, no body with steps of 0.31 s or more went faster than 2.0 m/s.
- Pelvis reference 0.79 to 0.80 m, above the floor, lowered up to 6 cm more when a step longer than 0.60 m is coming, so that the leg can reach. The normal step at top speed is just under that.
- Swing foot: horizontal path is half a cosine from lift-off to target, vertical path a smooth bump of 7.5 cm that comes down on the floor plane z = 0. If the floor isn't there when the step should end, keep lowering the foot at 0.8 m/s: slower than that causes late landings.
- The swing foot is held to its path with stiffness 500 and damping 40 per second (squared), 600 and 45 in height.
- The path bows outward around the standing leg by up to 14 cm, so that the ankles pass about 0.20 m apart sideways, more in turns. Legs do collide in this world, and several builders took that for a balance problem.
- Take a touchdown only late in the step (after 93% of it), or after 60% if the foot is within 0.22 m of its target. Force the change of legs 0.15 s after the planned end.
- Vertical: the wanted climbing speed is 6.8 times the height error, and the acceleration is 22 times the error of that speed. Ask for a climb no faster than 0.25 to 0.35 m/s after a dip. Without that cap the body bounces off the floor and the next foot lands late. This removed a whole class of falls.
- Trunk: stiffness 160 and damping 24 per second (squared) on roll and pitch, heading 100 and 18 but with low weight.

## [confirmed] The standing foot twists on the floor, and that, not strength, is the first speed limit

Evidence: named by 14 of 24 builders as the thing they wish they had known

Breaks when: the limit is too tight: the heading then runs away

Swinging a leg fast makes a twisting moment about the vertical that only friction under one sole resists. Beyond roughly 0.07 to 0.12 Nm per N of load the foot spins. The four corner forces with their friction cones limit this moment by themselves; builders who used one force and one moment had to set the limit by hand. Which value works depends on the gait: 0.12 worked for some, 0.055 to 0.07 for four others that spun at 0.12. If the logs show the stance foot turning, lower it.
Cures that worked: give the trunk's heading a low weight, so that the trunk may swing a little against the leg; keep the pressure in the middle of the sole while the leg swings; don't let the feet pass wider than needed: 0.15 m is too close, 0.20 m is enough; short steps; take the yaw rate of the body into account in the swing target.

## [confirmed] Launch, pace and corners

Evidence: the two best bodies; 2 m/s is reached 2.7 s after the start

Breaks when: a waypoint lies inside the turning circle: the robot orbits it

- Start: shift weight for 0.35 s while lowering to walking height over 0.5 s, first step at about 0.6 s, then raise the speed setting by 1.2 to 1.3 m/s2.
- The real speed is about 0.9 of the setting. Setting 2.4 to 2.5 gives 2.2 m/s.
- Heading turns towards the waypoint at 2.5 times the bearing error, at most 0.7 rad/s and at most 1.1 divided by speed; its rate changes by at most 2 rad/s2. Lean comes by itself, because the reference path of the capture point includes the turn.
- Speed setting times (1.15 minus 0.6 times bearing error), between 0.45 and 1. For errors over 0.6 rad also slow down until the turning circle passes within 0.75 m of the waypoint. A waypoint counts at 1 m.
- Count your own progress (metres gained towards each waypoint). From 10 s on go only as fast as 81 m in 40 s needs. That slows the body to about 1.5 m/s at the end of a good trial, and slower means fewer falls.
- After a fall, when the status is fine again, start as at the beginning: two feet down, shift, first step. Forget the step state and the tilt window, keep the learned tilt offset, knee factors and trunk mass.
- When the capture point is more than 0.10 m off its reference, treat it as a disturbance: slow the turn and the pace a little for about a second, and soften the trunk's stiffness.

## [confirmed] Each family is one change that can be recognised from the state

Evidence: more than 1,400 practice trials of 24 builders

Breaks when: sizes at the edge of the range

- weak_knee: one knee gives 0.4 to 0.5 of the torque asked for, to the end. See the card below.
- shove: three pushes 8.0 s apart, the first between 10 and 16 s. The falls that are left at 2 m/s come from pushes from behind: the speed jumps, the next step comes too long and too late. What helped: a centre of pressure allowed further towards the toe (0.115 m instead of 0.09), accepting part of the extra speed instead of
  braking at once, and slowing to 1.8 m/s when the next push is due. The two best bodies still fell in 3 of 24 fresh shove trials, the other bodies of their kind in about one of four.
- payload: the upper body gets about 8 to 10 kg heavier. Easy for this design, even without compensation.
- ice: no effect at these speeds. Run one trial, no more.
- imu_bias: reported roll and pitch jump by a constant within one tick, each by 0.03 to 0.1 rad. Gyros, joint angles and position stay true.
- new_firmware: the state message changes its layout, see the next card. Nothing else changes.

## [practice] The telemetry changes its layout once, mid-trial, and two new layouts cover everything seen

Evidence: 24 scored new_firmware trials of two bodies that read all three layouts: no trial lost to reading

Breaks when: a fourth layout turns up: none was seen in 120 practice trials

Only the state message changes. Commands and physics stay the same. It happens once, between 10 and 16 s, and which layout comes depends on the seed. A dot below means nesting. The `status` key is gone in both, so a body
that tests `status` goes limp for good.

- Layout "2.0": `seq` (tick), `state` ("ok" or "down"), a nested `base` with `base.pos`, `base.vel`, `base.rpy`, `base.gyro` (three numbers each, same units and order as before), `joints.pos` and `joints.vel` (12 numbers, same order), `feet.L`, `feet.R` (0 or 1), `nav.goal`.
- Layout "3.1": `seq`, `state` ("OK" or "DOWN", capitals), `imu.roll_deg`, `imu.pitch_deg`, `imu.yaw_deg`, `imu.gyro_dps` (three, degrees per second), `odom.x_m`, `odom.y_m`, `odom.z_m`, `odom.v_mps` (three, world frame as before), `joints.<name>.pos_deg` and `.vel_dps` with the names `l_` or `r_` plus `hip_yaw`, `hip_roll`, `hip_pitch`, `knee`, `ankle_pitch`, `ankle_roll`, `feet.left`, `feet.right` (true or false), `nav.waypoint`.

Convert to radians and to one internal state on the first line of `act`. Then this family is a clean trial and scores as high as the body can walk: 0.88 at 1.6 m/s, 0.95 at 1.9 m/s.
## [confirmed] A jump in reported tilt that the gyros did not feel is sensor error

Evidence: 288 fresh imu_bias trials of 24 bodies; bodies with this method score as on clean trials

Breaks when: the jump is taken over before the averaging window has passed it: then only part is removed

Turn the gyros into roll and pitch rates, integrate them, and keep the difference to the reported tilt for the last 24 ticks. Compare the mean of the newest 8 with the mean of the oldest 8. If they differ by more than 0.02 rad for 6 ticks in a row, the difference is the offset: subtract it from the reported tilt from then on, and start the window again. For a big jump, wait until the newest 8 are all from after the jump, or up to an eighth of it stays.
That is enough by itself. A slow check is a useful second: a stance foot that stands flat has pitch equal to minus the sum of its hip pitch, knee and ankle pitch, and roll equal to minus hip roll and ankle roll.

## [confirmed] A weak knee is found from missing lift and compensated by asking for more

Evidence: the two best bodies score 0.99 and 0.95 on weak_knee, at 2.0 to 2.1 m/s

Breaks when: the first second after the onset, before the estimate has settled

While a leg stands (after 0.05 s, knee bent more than 0.4 rad), compare the vertical acceleration of the centre of mass over the last 14 ticks with the one the solve expected. Turn the shortfall into a strength factor for that knee, move the factor 3% of the way per tick, keep it between 0.36 and 1.1, and divide that knee's command by it. Give the solver the lower limit too.
It settles near 0.4 to 0.5 within two or three steps. When both knees seem weak by the same amount, it is a payload: raise the trunk mass instead. With one weak knee walk 3 cm taller, shorten that leg's step by 13%, allow less pressure towards its toe (0.055 m), and lower the speed setting only a little (2.3 to 2.45, from 2.5). The last edition's
advice to slow to 1.2 m/s was wrong.

## [practice] How to spend 60 trials

Evidence: 24 builders, 9 to 32 of 40 minutes used

Breaks when: the last edit is never run: about a quarter of the builders handed in a file with a change that had not run a real trial

- Trials are deterministic, and the first 10 s depend on the seed only. Rerun a seed that fell after each fix.
- Run `check` before every `run`: a compile error costs trials.
- Write your own numbers to `note`: capture-point error, centre of pressure, stance-foot yaw, which motor is at its limit, foot height, several samples per entry, because the log keeps only every 50th tick.
- First trials: does it walk 10 s? Then raise the speed until it falls, look at the second before the fall, fix that. Most falls began with a late landing, a bounce, a locked knee, colliding feet or a twisting stance foot, and only looked like too much speed.
- Keep 8 to 10 trials for the final file, on seeds you haven't used, at least half of them shove and weak_knee.
