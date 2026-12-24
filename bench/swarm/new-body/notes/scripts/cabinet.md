# Wall cabinet: OpenCabinet

## Role
Open every door of a wall cabinet, one door or a pair, with handles near 1.58 m. This was the hardest fixture (inferred).

## What worked (keep the idea)
- **Know the doors first.** A handle sits opposite its hinge. More than 12 cm from the cabinet's middle means a single door; two handles closer than 16 cm mean a pair. The robot is laid down before the middle, so the spawn line tells which. Every distance is laid out from the door's free edge, 4.5 cm from the handle, with the hinge 49 cm away.
- **Pair.** Stand 38 cm from the anchor. The left hand starts 14 cm out, creeps in until it feels the panel (22 cm at most), closes behind the right door's bar, presses it toward the hinge, and swings 42 degrees in 4.5 s, turning with the door. The right hand then goes behind that door and pushes it on through 75 degrees. Next it hooks 5 to 6 cm behind the edge of the left door and pulls it 34 degrees. The left hand pushes that one open from inside.
- **Second version for pairs (K11):** before the hands change, the left hand pushes the first leaf further from inside, so it does not fall shut.
- **Finish only:** the later half alone, when the eye says one door already stands open.
- **Single door:** one hand does it all. Stand at 40 cm, feel for the panel, pinch with tripled strength, pull 40 degrees, go round the edge and push from inside. Left-hinged doors use the left hand. In a corner (K7) stand 14 cm toward the hinge.

## What failed or cost time (do not repeat)
- **Pulling the second leaf 45 degrees:** the hand lay flat on the panel, the physics blew up and the robot tipped. 34 degrees works.
- **Hooking 14 cm deep:** the palm jammed on the cabinet floor and the release tipped the robot.
- Going in 3 cm from the seam: the finger landed on the door's edge (K1); 8 cm cleared it.
- Tuning the second push for one kitchen lost another: placing it 8 cm from the seam rather than 3 helped K9 but gave K5 1 of 4 with the real eye, against 2 of 2.
- Letting go near the angle where a door snaps by itself; the present pull ends at 0.84 rad, away from it.
- Taking the next cabinet's handles for ours. Own handles lay up to 59 cm from the spawn line, the neighbour's 79.
- K54, first visit: the README says the left door was over-pushed until its hinge inverted (2.73 rad), which blocked the run. Aiming the pushes past the hinge stop was tried and reverted. The right hand now enters the second leaf 7.5 cm higher, clear of its bottom edge (test sweep still pending at that commit).

## Old-card advice
- Right: overhead handles need a view from further back; doors must be checked leaf by leaf; trust must not be bypassed.

## Results
Held in 11 of 11 kitchens. In K54 it failed on the first visit and held on the second (97 s). Five of nine timed passes took 38 to 112 s, the others 310 to 2392 s, including repairs. Logged bets, K1 to K11: 16 holds, 160 misses; 59 misses in K4 closed on air at the same step (`champion_event_log.md`).

## What was still weak at the end
- With no touch in the hand, a grip on the bar, the panel and the door edge feel alike.
- Handles are out of sight from the stance, and the state of the leaves is a guess from missing handles.
- The pair motion is 34 to 38 steps long.

## Refactor target
Treat each leaf as a separate goal with its own angle estimate.

## Added from the engineers' boards
- The unseen kitchen's door at 2.73 rad was not pulled too far. The right arm snapped and threw the left leaf inward through its closed stop (direction inferred).
- Doors tip at about 0.43 rad. Below it they fall shut in about 2 s, above it they open on their own; 2 N at the bar moves them.
- Pair of doors, by kitchen: K5 8 of 13; K9 0 of 2, then 3 of 5 after a depth fix; K7 corner 1 of 5. Round knobs were never solved.
