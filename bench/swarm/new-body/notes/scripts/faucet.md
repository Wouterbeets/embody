# Sink faucet: TurnOnSinkFaucet

## Role
Swing the lever of a sink tap sideways until water runs. The lever is thin, about 1.0 m high and 55 cm behind the counter front, with a pillar or spout a few centimetres beside it.

## What worked (keep the idea)
- **The motion.** Stand 70 cm before the lever, almost straight on, the weight 3.5 cm forward. Raise the arm beside the body, fold it high, and point with the index finger. Come to 16 cm in front and 9 cm above the lever, slightly to its left. Go in between spout and lever, about 2.4 cm left of it and 3.7 cm above the anchor. Push 17 cm to the right, with the arm 2.4 times as stiff as usual, up to 18 N, waiting up to 8 s as long as the lever creeps. Back out, and make a second stroke lower (about 3 cm above).
- **Three variants from the same stance:** the plain one; one 2 cm deeper; and one under a low spout (K8), with the hand rolled about 45 degrees so both wrist motors share the load, the weight 3 cm toward the push, 3 cm deep and up to 36 N.
- **A last resort** from 8.5 cm to the right, for stances blocked by cabinet handles (K11): four strokes, alternately rising along the lever and finishing low.
- **Stopping rules.** A push that has moved nothing for 2 s ends. If the feet turn by more than 0.9 rad (0.4 for the deeper variant) while the hand stands still, the attempt ends, because a fall follows.
- **The anchor is found by vote** over many views. Averaging pulled the depth 10 cm off, toward the pillar.

## What failed or cost time (do not repeat)
- Hours went into depth. With the anchor 1.5 cm too near, the finger passed in front of the lever. Pushing 2.5 cm deeper everywhere held on the bench but missed with the real eye from the floor (K5, K7, K8), and was reverted. What remained is two depths that cover each other.
- The first stroke sometimes passed over the lever's top (K9, K10); it now goes in lower and further from it.
- Early strategies tuned under a balance bug, and one experiment that scored 0 of 4 floor starts, had to be thrown away.
- Standing where the arm's reach just ends: the stance was moved closer twice, by 3.5 and 4 cm.
- A shoulder resting on the counter reads as hand force. For these strokes only force along the push counts.

## Old-card advice
- Right: several distinct strategies are needed. Wrong in detail: seven near-copies are not; three depths and one other stance did the job.

## Results
Held in 11 of 11 kitchens and on both visits to K54. Logged bets, K1 to K11: 23 holds, 364 misses, 4 first tries (`champion_event_log.md`). Of 13 timed passes the median was 60 s from the floor, the best 22 to 24 s, the worst 508, 1200 and 1936 s.

## What was still weak at the end
- **The finger could not feel which part it was pushing.** Lever, pillar and spout were told apart only by whether the hand crept on.
- Depth of a thin lever from one distant camera is 1 to 3 cm wrong, about as much as the motion tolerates. Nothing looked at it from close by.
- The stroke always goes to the right.

## Refactor target
One stroke that finds the lever first, then pushes. Close the gap in the last 3 cm by sensing instead of by a choice of depths.

## Added from the engineers' boards
- Trial rates: K1 8 of 16, then 0 of 8 after a merge; K2 4 of 5; the last stroke 21 of 21 on the bench and 4 of 4 with the real eye from the floor.
- A lever needs 13 to 17 N near its top and over 26 N low down. A flat hand cannot give that: the wrist pitch motor saturates at 5 Nm, about 21 N at the fingertip. Rolling the hand 0.8 rad gives about 30 N. The 36 N in this card is a setting, not a force reached.
