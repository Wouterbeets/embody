# What happened in Kitchens 48 and 60

First visits, unchanged body, one try each. The scores are in [`../receipts`](../receipts): Kitchen 48 held 8 of 8 in 859 of its 900 seconds, with 2 falls. Kitchen 60 held 6 of 8 with no falls and ran out of time on the cabinet.

## Kitchen 60: the cabinet with two doors

- The task needs both doors at least 90% open at once.
- The body made 15 attempts in 731 seconds: `cab_pair` once, `cab_pair_in` once, then `cab_pair_rest` 13 times in a row.
- The hands last touched the cabinet at 281 seconds, during `cab_pair_in`. All 13 `cab_pair_rest` attempts, over the last 600 seconds, touched neither door.
- Each of those attempts still reached its own targets to within about 2 cm at the end, so the arm went where it was told. Nothing told the body that it was touching nothing.
- **Probable cause in the body:** `cab_pair_rest` is the second step, for when one door is already open. In `_choose()` in `tasks.py`, once the eye reports that door open, only second-step motions are offered, and there is just one for this kind of cabinet. When it misses, there is nothing else to try. This is read from the code and the order of attempts; the body does not log what its eye reported.

## Kitchen 48: the tap, 482 seconds

- 12 attempts, 11 misses. `faucet_right` missed 8 times out of 8, and `faucet_low` succeeded on its second go.
- It had found the tap: the right index finger touched the lever on nearly every attempt. It didn't turn it far enough.
- The task needs the lever past 0.40 rad.

## Kitchen 48: the microwave, 160 seconds and both falls

- At 584 seconds, with a hand pressed on the microwave, the foot forces tripled within one tick. The robot was then thrown about 2 m, over the island, and fell.
- That looks like a contact fault in the simulator, not a step the body took. The body reported a physics fault at the same moment.
- It got up behind a stool, spent about 15 seconds stuck against it, then walked back and opened the door on a later attempt.

## Replays (not scored)

Afterwards, [`replay.py`](replay.py) ran the frozen `visit.py` on just the failing scene, with the same placement seed, and logged the joint angles.

| Scene | In the visit | Replayed alone | Joint angles in the replay |
|---|---|---|---|
| 60, cabinet | not held in 731 s | held in 87 s | first attempt left the doors at 91% and 59%; `cab_pair_rest` then finished the second door |
| 48, tap | held in 482 s | held in 18 s | lever counted at 0.41 rad, just past the 0.40 needed |

In the replay, `cab_pair_rest` worked on a second door that already stood 59% open. In the visit it never touched a door, so that door may have been shut or elsewhere. That is a guess.

So neither scene is beyond the body, and one visit per kitchen says little about a single task: the same scene can take 18 or 482 seconds. The visits themselves did not log joint angles, so how far the doors and the lever got there is not known. A replay starts the body fresh, without what it learned from the earlier tasks, and that may matter too.

## What to try next in the body

1. Give the half-open cabinet a second motion, or let the first step run again after `cab_pair_rest` misses twice.
2. Count an attempt that touches nothing as evidence against that motion or that position.
3. Push the tap lever well past the point where it counts.
