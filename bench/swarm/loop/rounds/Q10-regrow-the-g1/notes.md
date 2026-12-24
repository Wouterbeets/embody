# What earlier builders learned about this robot

From the **old champion**, a **reflex version** of it, and 16 bodies grown in round Q10 (the **new bodies**), about 3,000 practice trials and their logs. The growers of round Q10 worked from
an older version of these notes, `notes-given.md`; what it got wrong is corrected here. "Tested" means paired trials. "Lead" means seen in logs,
never tried. Scores swing by about 0.05 between seeds, so compare on the same seeds, and don't trust a gain from 8 trials: the reflex version's
+0.013 on 60 trials became -0.003 on 120 others.

## The shape that works

Two networks, one switch. The get-up network owns the body from any lying pose until it is nearly up. The walking network owns it from there, also for standing still
(command zero). When the robot falls, the get-up network takes it back. Feed the networks exactly as described, with their own
gains, and add **fast feedback torques on top** (next section). That feedback is where most of the score came from.

Means over the same 60 fresh trials, and over up to 120 more (falls include those while getting up):

| | plain | push | payload | slippery | weak leg | mean, 60 | mean, 120 more | falls in those 120 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| old champion | 0.918 | 0.878 | 0.921 | 0.876 | 0.890 | 0.896 | 0.875 | 33 |
| reflex version | 0.924 | 0.890 | 0.901 | 0.880 | 0.856 | 0.890 | | |
| best new body, patched from the old champion | 0.960 | 0.926 | 0.963 | 0.917 | 0.957 | 0.945 | 0.926 | 29 |
| best new body grown from notes alone | 0.954 | 0.920 | 0.951 | 0.936 | 0.942 | 0.940 | **0.933** | 12 |

The patched one kept the old way of switching (below) and pays for it on ice: 0.844 against 0.912 in the 120 trials, with one trial spent hopping and falling for 15 s.

The reflex version switches the early way and has the "push" and "patter" reflexes; the old champion switches the old way and has none.

## Feedback on top of the walker

**1. Damp the turn rate with the waist (tested alone: +0.025 on 60 trials, better in all five families).** The pelvis wobbles in yaw with every stride, and that is the largest steady loss. Every tick, while the walker
has the body: waist yaw torque = K x (measured turn rate - commanded turn rate), added through `tau`. The sign is plus: the motor turns the torso the way the pelvis errs, and the pelvis gets the reaction. K = 40 Nm per rad/s,
cut at 60 Nm, works. All 16 new bodies found this, with K from 15 to 60. On ice more is better (60 beat 25 beat 10 on three seeds); the feet can't slip from it.
Keep it off during the handover: there it winds up the waist (8 falls in one trial). A share through the hip yaw joint of the loaded leg helps on dry floor (16 to 20) and should fade on ice.

**2. Close a loop around the walking command, on dry floor.** The patched body uses command = goal + k x (goal - measured speed), k = 1.2 forward and sideways and 0.6 for turning, inside the trained range, at 50 Hz. All eight bodies grown without
notes closed a loop on speed, proportional, slow integral or both; the older notes had warned against it, fewer with notes did, and those scored 0.006 lower on the non-slippery, unloaded families (p 0.08, so a lead).
An integral term did fail on the old champion, on ice above all, so on ice cut k to about 0.2 and freeze any integral.

**3. Ankle torque against the speed error, on dry floor.** Shift the pressure under the loaded foot: about 40 Nm per m/s forward, cut at 15 to 20, and 30 sideways, cut at 6. Best at braking: the first second after a stop rose from 0.47 to 0.73 in one body.
Weak or off in the first 0.2 s of a fast start, where pushing the body forward ruins the step.

**4. On ice, change speed gently.** Growers traced most of their late practice falls to braking or reversing on ice. Once feet have slid, remember it for the rest of the trial and ramp the goal: about 0.8 to 1.5 m/s2 when slowing or reversing, 1 to 2.5 when speeding up,
top speed about 0.8 m/s. On dry floor don't ramp at all.

Steady walking is then followed almost perfectly. What is left is the first half second after a big change of command, the shove, and getting up on ice.

## Switching, with numbers

All of this is checked at every tick (500 Hz), without debounce unless stated.

**Down** (get-up network's turn; checked first, so a body that is "down" is never handed over): upright below 0.72, or pelvis below 0.45 m, or pelvis below 0.55 m while both feet together carry less than 200 N. A crouch carried by the feet
isn't a fall.

**Up again, the old way:** 0.2 s in a row of pelvis above 0.66 m, upright above 0.92, horizontal speed under 0.5 m/s, roll/pitch rate under 1 rad/s and more than 5 N on each foot. Safe on good
floor, but on ice that calm never comes: the get-up network hops for seconds until it tips over. Most slippery falls happened while *getting up*, before 7 s.

**Up again, the early way (tested, better):** hand over at pelvis 0.50 m and upright 0.75, not waiting for calm, **and** let the walking command start as the body's own horizontal speed (first two components of its velocity in the pelvis frame) and fade to the goal over 1 s:
command = goal + left x measured velocity, where left falls linearly from 1 to 0 over the second and the velocity is the present one, not the one at the handover. Clip the forward sum to -0.6..1.2 and the sideways sum to -0.5..0.5;
turn is the goal's turn throughout. The walker then steps the momentum off.
On 24 slippery trials falls before 7 s went from 16 to 1 and time on the floor from 2.9 to 1.0 s. Without the speed carry-over the early handover is worse than the old way
(19 falls against 10): told to stand still at once, it trips.

**Restart a network's memory at each switch** (previous action, gait phase, the 50 Hz counter). Don't carry them over.

**The biggest flaw of the early way, and its cure.** Handover at upright 0.75 and taking back at 0.72 almost touch. In the logs of 40 trials, 15 of 55 handovers were taken back within a second, most within 0.1 s, before
the walker had made a single full step; one trial bounced four times in 0.7 s. All 15 ended on the floor. The old way had none of these. So put a real gap between the two. All eight new bodies
that had these notes did: hand over at 0.80 to 0.90 upright and take back only below 0.35 to 0.68. They fell 0.06 times per trial and never after 7 s in 480 trials; the bodies without notes fell 0.13 times per trial, 11 times after 7 s. The height rules nearly touch as well: a body at 0.50 to 0.55 m is handed over when its feet carry 200 N and taken back in the first tick in which they don't. Caution: taking the body away from a *stumbling walker* early is
known to be bad (below 0.85 upright: score -0.03, falls 0 to 5 on 14 slippery trials). Getting up again costs far more than most stumbles.

**Stuck on the floor.** The get-up network is deterministic and can repeat a failing move for ever. After 2.5 s in a row below 0.45 m, restart it *mirrored*, and swap back after the next 2.5 s. Turning over after 1.2 s is
worse, because it interrupts attempts that would have worked.
The 2.5 s count starts again when the pelvis passes 0.45 m; the mirror state is kept through that, and is cleared at each new fall.
Mirrored means: swap left and right in q, dq and foot loads, flip signs, run the network, then swap and flip its targets back.
- Joints: swap left and right legs and arms. Flip the sign of every roll and yaw joint, including the waist's; pitch joints and knees and elbows keep theirs.
- pelvis_quat (w, x, y, z): flip x and z. pelvis_vel: flip y. pelvis_angvel: flip x and z. Height stays. Foot loads swap.
- The previous action lives in the mirrored world too: compute it from the mirrored q at a restart, and keep it unswapped between decisions. Joint limits belong to the real joints.

## Reflexes that paid

1. **Push when stuck (tested).** With 4 to 9 kg extra the get-up sometimes never leaves the floor (one trial lay there for 18 s and scored 0.20). After 0.6 s in a row below 0.45 m, raise kp by half its value per second, up to
   1.5 times; kd by the square root of that factor. Joints 0 to 28 and fingers alike. The ramp runs on through a mirrored restart, and drops
to normal at once when the pelvis passes 0.45 m. Still down at 7 s: from 2 of 24 to none. Together with the mirrored restart
this is what a builder doesn't find alone: all four bodies grown without notes or code had neither. Three of them
lay on the floor for the whole of one payload trial and half of another, and scored about 0.12 lower on payload than the rest. Stiffer from the start is bad: 17 falls against 1 on ice.
2. **Patter on ice (tested).** When loaded feet slide, run the gait clock up to 40 percent faster at the same command: shorter steps need less grip. Worth +0.03 to +0.06 on slippery.
   Signal: horizontal speed of each foot that carries over 80 N, from its world position 20 ms apart (positions are rounded, so not tick by tick), the faster of the two, capped at 1.5 m/s, averaged with a 1 s
   time constant. It keeps its value while no foot is loaded and is never
   reset. No reflex up to 0.12 m/s, full from 0.20, linear between. The clock's own speed term uses the command the network gets. Measured on good floor: median 0.04, up to 0.13 in turns. A gate at 0.04 to 0.10 was on half the time on good floor
   and lost there what it won on ice; always on costs about 0.015 on plain.

## Tried and lost

| Idea | What happened |
|---|---|
| Ramping velocity commands | -0.024 on 30 trials. The walker copes with steps in the command, ramps only add delay. The 1 s fade after a handover is another thing and pays |
| Slow integral correction of measured speed | -0.012, and -0.044 on ice: it asks for more speed when the feet slip |
| Overdriving a new command for a moment | nothing (+0.001) |
| Slowing down for as long as the feet slide | halves falls, but loses as much command following as it saves |
| Hips 0.1 m lower | -0.11 on ice and -0.13 on good floor |
| Stepping toward the lean | -0.09, falls 0 to 10: it fights the walker's own balance |

Each was tried at one or a few settings.

## Falls

- **What kills it:** ice while getting up, braking on ice, a payload that keeps it on the floor, a weak leg or a shove that tips it during the handover. On plain floor almost nothing.
- After 7 s the 16 new bodies fell 11 times in 960 trials: 6 on ice, 4 with payload, 1 after a shove.
- Time before 7 s earns nothing, so it can be used to feel the floor: a few steps and the slip signal tell whether it is icy.
- Falls before 7 s cost no score by themselves, as long as the robot is up and calm at 7 s.
- A get-up on good floor takes 0.5 to 2 s; a weak leg or a payload 1 to 5 s.

## Small things

- Fingers at 0 with kp 1.5, kd 0.15 (the networks' gain lists already say so). The interface's 0.1 rad margin is for the network's bookkeeping; what goes to the motors can be cut to 0.03 rad
  inside the joint limits.
- The old champion also lowers a motor's drive when it turns close to its rated speed (20 to 37 rad/s for legs, waist and arms). This world has no such limit, so leave it out.
- Write the network in charge, uprightness and the slip signal into `note`. The mean score hides which reflex fired.
