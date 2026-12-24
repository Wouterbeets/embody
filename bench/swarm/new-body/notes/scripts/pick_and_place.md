# Counter to sink: PickPlaceCounterToSink

## Role
Get the named object from the worktop into the basin. The champion never grasps it: an open hand stands behind it and slides it over the rim.

## What worked (keep the idea)
- **The sweep.** Stand about 42 cm from the object, 24 cm from the counter front. The hand on the object's side is held flat like a blade, comes in high, and goes down 8.5 cm (15 in the wide version) beyond the object until it feels the worktop. It then slides toward the sink at 0.22 m/s, stopping 13 cm from the sink centre. The stroke slants inward, because a strip of worktop runs before the basin.
- **Turn the hand square to the slant,** or round things (K8 egg) roll back under the wrist.
- **Landing on a lid** (K9 jar): lift 5 cm, go 5.5 cm further over the edge and come down beside it.
- **Things at the back:** start before the hand's own shoulder with the fingers leading by 0.5 rad. That moved a rolling pin 18 to 28 cm per stroke in simulation, against 4 to 11 before.
- **Against the wall** (beyond 52 cm): press fingertips on top and drag it 16 cm back. It rolls 3 to 5 cm off the wall, and the next stroke gets behind it.
- **Leaning on the basin wall** (K11): a second blind stroke along the rim tips it in, at most two between sweeps.
- **Which object:** the target is laid down within about 40 cm of the counter front, the decoy deeper. The counter front is the median of three estimates, each sometimes 15 cm wrong.

## What failed or cost time (do not repeat)
- An early palm-down drag; the wide sweep replaced it.
- Going to the back of the worktop too soon. The first retry should trust the measured depth.
- Standing 12 cm further toward the sink: the elbow lay on the worktop and the hand landed on the object.
- Keeping object sightings after a sweep. They are wiped now.
- Far objects read 10 to 25 percent too near.

## Old-card advice
- Right: the geometry-sized sweep, and entering with the elbow out. The curled-finger cage gave way to a flat hand.

## Results
Held in 11 of 11 kitchens, but in unseen K54 it was not reached on the first visit and took 944 of the run's 1182 simulated seconds on the second. Nine of 12 held passes took 17 to 37 s; the others 61, 172 and 944 s. Logged bets, K1 to K11: 16 holds, 197 misses; in K4, 91 of 108 never felt the worktop (`champion_event_log.md`).
- In K54 the trouble was an open vessel, apparently a pan (inferred from file names), pushed along but not in. The patches go back to the target's own side and look for vessels up to 80 cm from the sink. The code also asks for a special "drag from inside" stroke, but **no such motion exists in the final skill file**; it falls back to the ordinary sweeps.

## What was still weak at the end
- The body does not know what it is moving. The detector has one class, "object"; only the task's words distinguish an open vessel.
- The hand cannot feel whether an object is against it, slipped past, or was ridden over.
- Depth near the worktop is poor, and the object is hidden behind the arm during the stroke (inferred).
- Nothing gets behind an object 58 cm deep.

## Refactor target
Keep the sweep as the quick first choice. Add a real way to handle vessels and things at the wall, with feedback during the stroke.

## Added from the engineers' boards
- The unseen kitchen's pan was held with no special stroke installed. The eye placed it 15 cm toward its handle.
- The first installed version held 4 of 8 within 30 s. The basin is larger than its scoring box: 2 of 10 resting places in one corner did not count.
