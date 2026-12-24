# `whole_body.py` + `stance.py`

## Role
Two ways to own the legs. `whole_body` wraps the learned walking policy for walking and idle standing. `stance` is an analytic planted stance that never steps, lent to manipulation while a hand works.

## What worked (keep the idea)
- **Split legs.** Learned legs step when disturbed, so a pull turns the body; planted feet give the hand a fixed base.
- **Tipping guard: planted legs must know when to give up.** An attempt ends when the capture point is 4 cm outside the feet for 15 ticks, and the learned legs then step. In 16 paired hand pulls (29–59 N): 16/16 falls without it, 1/16 with.
- **CoM feedback on the true CoM.** Forward and sideways: about 7 rad per metre of error, 1.4 per m/s, 0.35 on lean, integral 3 with a small cap. It drives the ankles, with about a third to the hip forward. A softer version could not carry an outstretched arm.
- **Sideways balance from the hips, not the ankle edge:** ankle roll capped at 0.08 rad, hip roll takes 0.8 of the effort up to 0.25 rad.
- **Balanced rise curve:** the old squat-to-stand postures with hip pitch re-solved so the CoM sits over the sole centre. Standing: hip −0.26, knee 0.65, ankle −0.36 rad, pelvis about 0.72 m above the ankle.
- **Skill-controlled posture, all slewed:** CoM lean forward (+5/−4 cm) or sideways (±6 cm) at 3 cm/s; trunk bow to 0.4 rad for deep reaches; knees straightened by up to 0.45 rad to raise shoulders and clear the cabinet.
- **Planted means planted:** it keeps the foot placement walking left behind. It survives a telemetry fault of up to 25 ticks.
- **One owner of the walking policy.** Commands are scaled together so direction survives saturation (1.2 m/s forward, 0.6 back, 0.5 sideways, 1.3 rad/s turn). External arm targets are slewed at 1.5 rad/s, as trained. A tick gap over 2 resets its memory.

## What failed or cost time (do not repeat)
- A skill's lean first never reached the legs. A faucet skill tuned under that bug held nothing, caused a live fall and was retired.
- Planted feet spin under sideways hand load. The finding was to limit the hand, not the hips: an attempt ends when the feet have turned 0.4 rad while the hand stood still.
- Starting a reach while still tipping. The body now waits for 150 quiet ticks.
- After a miss, walking off with the arm out hooked handles. The arm folds back on planted legs first.

## Old cards
`l0_balance` was right about regulating CoM instead of pelvis, rotating angular velocity to world, and the posture family. Its reach gains were about half of what was needed. Its arm counter-swing survives only in the scripted stander, which never runs when the policy weights are present.

## What was still weak at the end
- Falls remained: 18 in K1, 7 in K8, 4 in K9, 5 in K11, 2 on each K54 visit by the receipts. Five kitchens had none.
- Many logged tips came from the arm winding up against the torso, a cabinet floor or a panel, then releasing. The stance cannot sense that contact; it sees only foot load and CoM motion after the release.
- It cannot tell a knee or hip resting on a cabinet from its own balance error (inferred), nor see behind it when it must step back.

## Refactor target
Keep both leg modes and the guard. Remove the scripted idle stander if the learned policy is always present.

## Added from the engineers' boards
- Load at the hand: about 15 N steady is held, 30 N topples. Sideways, 17 N turns the body 15 to 19 degrees.
