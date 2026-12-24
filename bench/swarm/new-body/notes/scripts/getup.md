# Getting up from the floor

## Role
Every task begins with the robot lying on its back on the kitchen floor, so this runs at the start of all eight tasks as well as after every fall. It owns the whole body from the moment the fall predicate fires until a calm stand, then hands over to the walking policy.

## What worked (keep the idea)
- **A learned policy, trained from scratch in simulation.** The first one took the robot from supine to standing in 1.1 s in the CPU simulator, with no outside help. It is a plain feed-forward network deciding at 50 Hz over 500 Hz position control, with the same input layout, shape and C runner as the walking policy, but its own weights. The command, crouch and gait-clock inputs are simply zero.
- **One fall predicate for every module.** The body is down when the upright cosine is below 0.72, or the pelvis is below 0.45 m, or it is below 0.55 m while the feet carry less than 200 N together. A deliberate deep crouch on loaded feet is therefore not a fall. This closed both height gaps the old cards complained about.
- **Hysteresis on leaving.** Getup lets go only after 0.2 s of unbroken calm: pelvis above 0.66 m, upright above 0.92, horizontal speed under 0.5 m/s, roll and pitch rate under 1 rad/s, both feet touching.
- **Retraining beside counters.** Version 2, trained next to furniture half an hour after version 1, was never replaced. Same 42 shoved-over falls in kitchens 2 to 9: version 1 stood up from 34, version 2 from 40. Same 8 starts in cramped kitchen 8: 5, then 8.
- **The mirror trick.** A deterministic policy wedged against furniture repeats the same failing motion. After 2.5 s below 0.45 m the state is mirrored left to right, the policy is reset, and its output mirrored back, so it pushes the other way. On five poses from a fall that had lain 61 s, both feet propped on a cabinet front, the plain policy rose 0 of 5 and the mirrored one 5 of 5 in 4 to 7 s; it also cured version 2's last two failures. This works because the getup network is not symmetric at all: on random inputs its mirrored answer differs from its answer by as much as the answer itself (checked for this card).
- Recovery outranks reaching, which outranks walking. Finger motors stay limp. A telemetry fault resets the policy's memory.

## What failed or cost time (do not repeat)
- **A scripted keyframe launch.** Keyframed launches, 44 numbers each, were searched on cloud CPUs and then the GPU. The kept results of both cloud searches record zero success. It was deleted 22 minutes after it first landed, two minutes after the learned policy arrived. Go straight to learning.

## Old-card advice
- Right: 50 Hz learned getup, unpadded inputs, the joint gain table, fading motor torque from 83% to 94% of rated speed, no dead zone, furniture in training, no violent open-loop whip.
- Irrelevant: the library of 20 reference motions and its sequence selector. Nothing like it is in the final body.
- Not followed: contact and torque inputs (only one touch bit per foot was used), and a symmetric policy.

## What was still weak at the end
- In 140 live scenes (kitchens 1 to 9) one start relapsed, costing 3 s. The weak point is the end of the rise: some spawns stand, run sideways at 1 to 1.5 m/s and topple once (K6 cabinet, K9 drawer). Cramped kitchen 8 took 2 to 6 s instead of 1.
- In K11, 2 of 17 starts collapsed within 2.6 s of a getup scored as kept, both feet carrying 1,200 to 2,100 N against the usual 175: probably soles pressed into the floor (inferred). Getup was kept 29 of 29 in K11 and K54, so the score does not show it (`champion_event_log.md`).
- The policy knows only posture, speeds and two foot-contact bits. **It cannot sense what is pinning it, what is above it or which side is open**, so escape is trial by mirroring at 2.5 s a try.

## Refactor target
Keep one fall predicate, one learned getup, the hysteresis and a fallback for being wedged. Train beside counters from the first version, and score every version on one fixed set of real kitchen falls, as was done here with 42.

## Added while growing the new body (24 December, 15:00 UTC)
In real kitchens the robot lies with its **soles touching the cabinet front**: 0.71 to 0.80 m from pelvis to front in seven of eight starts measured. A first kick then pushes off the cabinet and shifts the motion. The new body's first getup, 12/12 on open floor and 8/8 beside counters, sank back once in 4 of 8 kitchens before standing. The plain-floor bench now has these starts (`front`): it got 6 of 12, failing at gaps of 0.75 to 0.80 m. Train with a counter front there from the first version.
