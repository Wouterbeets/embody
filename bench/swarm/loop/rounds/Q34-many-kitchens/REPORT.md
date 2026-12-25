# Q34: practise in many kitchens, not in twelve scenes

**Status: partial. The project was stopped before the final comparison, so there is no score against the champion and no hand-in.**
What exists is a better cabinet motion, tested in tuning kitchens only, and the tools and lists to finish the round. The closed third was never played.

## What was found

**1. Starts inside furniture.** 6 of 272 practice starts and 12 of 128 exam starts are faulty: the robot lies inside furniture or beside a hole in the floor. Such a hole is why kitchen 46 falls. The check is in [`void-starts/`](void-starts/); of the exam only the total was looked at. A faulty start is not always lost: from two of them the drawer was still closed.

**2. Variety.** 34 free layouts times 34 free styles give 1,156 kitchens without an exam or held-out number. Door sizes and counts are in [`VARIETY.md`](VARIETY.md).

**3. Cabinets.** Whole visits in tuning kitchens, one play each, held for the full second:

| Body | Held | Falls |
|---|---|---|
| Q29's joined body | 9 of 20 (9 of 19 without kitchen 19, a faulty start) | 4 |
| two in-between versions (`l5`, `l6`) | 5 of 14 | 3 |
| the last three versions (`l8` 6 of 7, `l9` 4 of 5, `l10` 2 of 2) | 12 of 14 | 3, all in kitchen 26 style 46 |

These rows are **not the same doors**, so they can't be compared directly. The in-between versions were sent mostly to doors the old body had missed; most of the last row's doors were never played by the old body.
On the 12 visits that both the old body and some changed version played, the old one held 2 and a changed one 5. Those 5 come from different versions, and doors were used to tune them.

The body in [`wip/body`](wip/body) (`l10`, digest `58e51fa01fad1e76`) is one step past `l9`: the hand gets more time to slip round the door. It has opened **one door in one single reach** (kitchen 7 style 22, which `l8` missed), and it held **both whole visits it played** (50:37 and 52:50).

What changed against Q29's body:
- The hand's height is measured from the handle, no longer fixed at the lower edge.
- The thumb pulls 5 cm from the handle, no longer 9, so it doesn't slip off narrow doors.
- The hand comes in higher, clear of an oven or coffee machine under the door.
- The last push goes further; doors used to stop 2 degrees short.
- The stance gives way to a neighbour, and one special case (`cab_corner`) is gone.
- From the cabinet thread: `HIGH_EDGE` 0.10, pull to 24 degrees.

**4. Taps.** The old body held 17 of 23 with no falls, and its motion is unchanged. The misses looked at closely have levers shorter than about 7.5 cm. About 25 lower or stiffer strokes were tried; none turned the lever far enough. The best reached 0.27 rad of the 0.40 needed. In kitchen 50 the robot jams its hip and chest on the worktop; in kitchen 3 one stroke put a knee on the floor. The motions are kept in `wip/tried/tap-motions.json`; don't put them in a body as they are.

**5. Drawers and microwave doors** (`l8`, partial): 7 of 9 and 6 of 7, no falls. The drawer misses are 1:16 and 26:22, not looked at. 20 visits were planned. **Not played:** drawer 49:26; microwave doors 11:20, 31:3 and 38:28 (layout:style).

**6. Does the single-reach bench tell the truth?** Partial, and it looks too strict: kitchen 37 style 19 missed on the bench and held as a whole visit, because a visit may try again. The planned check on 20 visits wasn't done.

## Known misses

| Where | Why |
|---|---|
| layouts 31 and 55 (tall stacks), kitchen 28 style 20 | no gap below the door for the finger; pulling the handle rarely works |
| kitchen 43, styles 13 and 26 | the right arm catches on a tall neighbour. Bringing it up folded opened one of the two doors (style 13); see `wip/tried/cabinet-folded-rise.json` |
| kitchen 26, styles 3 and 46 | falls, not understood |
| kitchen 32 style 46 | falls at the start, then picks the wrong hinge side |
| kitchen 40 style 3 | `l9` ran out of time; not looked at |
| kitchen 20 style 25 | the finger slips off; not replayed with the last versions |

## Not done, in the order to do it

1. Play `wip/body` on the cabinet visits that were listed and not played: 26:3, 26:46, 20:25, 43:13 and 7:22 first, then 7:9 and 26:26 (scene 1001).
2. Look at the falls in kitchen 26, and at its high doors (scene 1001).
3. Try the folded rise as the normal rise, and drop it if fewer than 3 different doors need it. Check the other special cases the same way.
4. Freeze a body by digest, then play the closed third: 60 pairs against the champion (`tools/split.py`, scene 4000, 15 each of cabinet, tap, drawer, microwave door).
5. Only then write `candidate/`. The target was 10 points in 100 over the champion without more falls. **It is untested.**

## Files

- `results/tuning-visits.csv`: every whole visit. `results/bench-reaches.csv`: every saved single reach.
- `results/starts-scene2000.csv`: the scan of starts. `results/cabinet-doors-scene3000.jsonl`: door sizes.
- `tools/reach.py` replays one reach with several motions, `tools/sweep.py` runs it over many doors, `tools/sizes.py` measures doors, `tools/split.py` holds the split, `tools/visits.py` collects visits.
