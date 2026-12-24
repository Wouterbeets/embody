# What the engineers told each other

## Role and limits
Three message boards: kitchens 1 to 11 (717 messages) and kitchen 54 (116; the third file repeats its first visit). Most results are single runs, and many were retracted. "Real eye" below means a run with the camera, not a bench with the true position.

## Contradicts or corrects a card
1. **Five kitchens needed no new code, not one** (`task_flow.md` says only K10). K3, K5, K6, K9 and K10 reached 8 of 8 before any install there. Persistence did it: K5's cabinet held after 20 misses, K6's object on about the ninth sweep.

2. **The inverted cabinet door of K54 was not over-pushed** (`cabinet.md`, `event_log_lessons.md`). The right arm, reaching behind the left leaf, snapped at 354 rad/s and threw the leaf inward through its closed stop. In simulation a leaf pushed too far outward counts as open and springs back; one thrown inward counts as shut for ever. No hand could repair it, so the scene was restarted. Three wrong diagnoses came first; the leaf's angle, measured in the picture, plus the score settled it. A guard on hand lag was dropped: healthy pulls lag 6 to 7 cm as well.

3. **Hinged doors have a tipping angle, now measured: 0.43 rad** (K2, K4, K5; K11 about 0.40; K12 between 0.30 and 0.60). Below it a wall-cabinet door falls shut within about 2 s; above it, it swings on to 0.71 to 0.85 alone. About 2 N at the bar moves it, so the grip need not be strong, only last past 0.43. Most lost cabinet attempts were a leaf let go too early, or carried back by the retreating hand, while the next 25 s of motion swept air before a shut door.

4. **Raising the force limit does not raise the force** (`faucet.md`, `hand_force_and_grasp.md`). With a flat hand the wrist pitch motor saturates at 5 Nm, about 21 N at the fingertip, whatever the limit. Rolling the hand by 0.8 rad shares the load with wrist yaw: about 30 N. Below saturation the arm is a spring, so force grows with how far ahead the target lies. The tap lever has 1.0 Nm of dry friction (K1, K8, K11 alike): 13 to 17 N near its top, over 26 N low down.

5. **What the planted feet can take** (`whole_body_and_stance.md`). About 15 N steadily, backward or forward; 30 N topples. Sideways at the hand, 10 N turned the body 8 degrees, 17 N 15 to 19, and 30 N felled both the planted and the learned stand. Holding heading with the hips fell at 25 N. Balancing sideways from the hips cut the spin under 15 N from 1.17 to 0.38 rad.

6. **The second K54 fall has a cause** (`falls.md`). The arm that dropped at the mid-reach install opened a drawer below. The body then walked into it, and physics threw it down with 34 kN on each foot.

7. **The K54 saucepan was won by an ordinary sweep** (`pick_and_place.md`). The special stroke never went live; nothing was installed in the last four minutes. It was wanted because the eye marks the middle of pan plus handle, 15 cm off the bowl, and the hand kept meeting the pan in front of its centre and slipping past. Fingers inside the bowl did drag it once, by accident; the lift lost it.

## Measured rates the cards lack
- **Faucet in K1, from the floor:** 8 of 16 before one merge, 0 of 8 after it. K2 with the lever told from its pillar and a fresh look after each miss: 4 of 5. The later stroke that meets the pin instead of passing over it: 21 of 21 on the bench at up to 1.5 cm sideways error (K1 to K7), and 4 of 4 first tries with the real eye (K1, K9, K10).
- **Low spout (K8):** 2 of 3 with the real eye. **Handles before the sink (K11):** the left thigh stood on the cabinet's bar handles and stopped the walk 5 to 7 cm short.
- **Drawer pull,** once the lean really reached the legs: 5 of 5 first tries (K1).
- **Pick and place,** first installed version: 4 of 8 within 30 s.
- **Cabinet:** K5 pair 8 of 13; K9 pair 0 of 2, then 3 of 5 once the depth one hand felt served the other (two of those by a kick); K7 corner 1 of 5, and 0 of 18 on the bench, yet it held live.
- **Microwave pull, K10 bench:** 3 of 4 ended in a physics kick, 0 of 4 with a half-stiff arm; in K9 the same cure failed 4 of 4.
- **Which cabinet doors are open, by sight:** 30 of 30.

## Why reaches missed
- **Walks end 2 to 3 cm short every time.** Benches that start in the exact stance hide this. Standing 4 to 5 cm nearer cured the faucet (K3), the microwave button (K7) and the drawer push (K7).
- **Depth errors have a sign.** The eye usually reads near: faucet 1.5 to 3 cm, coffee 10 to 14, things deep on the worktop 6 to 12. A near faucet also reads high, by 0.28 of the depth error. A fresh look helped the faucet but not coffee. A probe with enough travel helps all: 22 cm instead of 17 took K9's cabinet from failing to mostly holding.
- **Reaching further can shorten the reach.** Bending the trunk laid the shoulder on the worktop (50 to 70 N) and held the fingertips 5 to 11 cm up. Straight knees freed them; the hand then went where it was sent, within 8 mm.
- **The hips drift back 5 to 9 cm when an arm stretches.** Command a forward lean of 3.5 to 4.5 cm; 6 cm tips.
- **Physics kicks come from wedged fingers.** A finger flat on a panel or between bar and door reached 731 to 1658 rad/s in a tick or two. The hand force estimate never warned.
- **Knobs were never solved** (K12): in 122 contact samples only one finger touched, the thumb never. Every grip slid off by 0.28 rad.
- **Sink scoring:** the basin is larger than its scoring box, so 2 of 10 resting poses in one corner did not count.

## Tried and dropped
Swinging the spout aside; a dipped hand (0 of 12); a deeper stroke for everyone; the left hand on the faucet; 25 closing grips on K5's thin bar, which stands 1 cm off the door while the finger is 18 mm thick; pushing the second leaf nearer the hinge (won K9, lost K5).

## Where they disagreed
- **Which seed rebuilds the live scene?** "42 plus 100 per task" matched K1, K6 and K7; "42 plus the task's number" matched K4. Even the right seed may put the object left or right of the sink. Copy the scene, not the seed.
- **Does a hinge have a spring?** No, said two. Yes, said one, who saw a door close by itself. The tipping angle explains both (inferred).

## How they lost time
- **Crowded machine.** Three or four simulators slowed the live world to 240 to 400 Hz and dropped camera frames. Replays with lost frames made a ghost handle in 18 to 38% of cases; the fix brought that to 0 of 400.
- **Cloud machines never ran a kitchen:** a module was missing. The board reports it about ten times.
- **Three or four claimed the same stall** at least eight times.
- **Benches that ran something else:** dropped options, a wrist starting inside a drawer, a pin 3 cm inside the wall, an anchor on the wrong handle, a check against the nearest drawer.
- **Installing 9 s into a scene** cost about five attempts (K8).
- **New skills start with middling trust** and so go first in the next kitchen. In simulation one lost K1 that way.

## What they wished for
Nobody asked for new hardware by name. They asked to know whether a sweep took the object over the rim, whether a door is shut or ajar after a missed probe, and how deep the target is at the stance. Benches had to tell them whether a grip was around the bar. Touch cells and wrist cameras answer these (inferred).
