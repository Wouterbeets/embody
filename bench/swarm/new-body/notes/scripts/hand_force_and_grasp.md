# Hand force and grasp (champion: `manip.py`, probes, yielding and fingers)

## Role
Decides when the hand has touched something, how hard it may push, how the fingers close, and whether they hold anything.

## What worked (keep the idea)
- **Force from the arm's own motors.** Measured joint torque minus computed gravity, passed through the arm Jacobian and smoothed, gives a three-axis hand force. It was the only touch sense there was.
- **Yielding.** Beyond a cap (12 N by default) the reference gives way, up to 10 cm, and recovers slowly. The standing robot topples near 30 N. Doors use 14 to 22 N, the faucet 18, or 36 under a low spout.
- **Probing.** The hand creeps forward at 5 to 9 cm/s until it feels 5 to 6 N and has nearly stopped for 15 ticks. The difference from the expected surface then corrects every later step. This absorbs much of the eye's depth error.
- **What a probe can tell:** stopping 1.2 cm or more early on a single door means the end of a handle bar; pass beside it. A stretched arm presses softly, so half the force together with a 4 to 5 cm lag also counts.
- **Leashed fingers.** The finger command is never more than 0.35 rad from the measured finger, so torque is bounded (gain 6, tripled for thin bars). The right hand is the exact sign mirror of the left.
- **Named shapes** instead of finger angles: tucked, flat, hook, point, claw (open, before a grip), cage, clamp, pinch, power. A clamp that closes past the thinnest bar still squeezes one 6 mm thick.
- **Empty-hand test.** Fingers that close fully hold nothing. On air they ended within 0.010 rad of closed; the thinnest real grip (K1) stopped 0.021 rad short; the threshold is 0.015.

## What failed or cost time (do not repeat)
- Making the force cap act only along the push direction for every step. The drawer pull fell over. It is now used for the faucet strokes only, where a shoulder resting on the counter would otherwise count as force.
- Calling a hand that swings back in free air a touch (K9, K11). A probe now counts only within 1.5 cm of its farthest point.
- Judging the grip before the pull on the microwave. A thin bar looks empty, and air looks full while a finger leans on the door. There it is judged halfway.
- Planted feet spin under a sideways hand load. Limit the hand; do not stiffen the hips.
- Continuing while tipping. Ending the attempt once the capture point leaves the feet, so the walking legs can step, cut falls in 16 paired hand pulls (29 to 59 N) from 16 to 1.

## Old-card advice
- Right: named hand shapes, bounded finger torque, thumb tucked on approach, mirrored hands, tactile depth probing.
- Changed: the old touch rule was position lag alone; force plus standstill replaced it.

## What was still weak at the end
- **The champion had no contact sensor in the hand.** It could not tell which finger touched, nor a bar from a panel, nor a slipping grip until the fingers had closed. A mid-pull slip check for the cabinet was added and then dropped.
- A force anywhere on the arm reads as a force at the hand.
- Whether the hand sits on the bar was inferred from depth alone.

## Refactor target
Keep the yielding, the probe-then-correct habit and the empty-hand test. Replace every guess about contact by a measurement where the new hand offers one.
