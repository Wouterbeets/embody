# A live mind on the tap: stopped early, not solved

**Partial result. In 44 wakes over four practice kitchens, the mind did not get a single tap on.** The same method had fixed the knob drawer in two wakes ([../knob-mind](../knob-mind/)). The work was stopped on 25 December before the plan was finished. The body it left is `unfinished-body/`. **Do not use it:** it has not been tested, and it did worse than its start in two practice kitchens.

## Practice

Tap only, seed 977, one bet: held within 60 simulated s. A miss wakes the mind. Up to 600 s per scene. Harness main 5443542, minds Opus 5.6 at medium effort.

| Scene | Kitchen | Champion before (90 to 150 s limits) | This run | Wakes |
|---|---:|---|---|---:|
| 1 | 13 | off, 2 of 2 tries | off after 600 s | 9 |
| 2 | 40 | off, 2 of 2 | cut off at 120 s by a machine pause | 2 |
| 3 | 40 | as above | off after 600 s, 2 falls | 9 |
| 4 | 13 | as above | off after 600 s, 1 fall | 9 |
| 5 | 28 | **on**, 25.0 s and 133.5 s | off after 600 s, 3 falls | 9 |
| 6 | 20 | **on**, 82.9 s and 54.9 s | off when stopped by hand | 6 |

The champion's tries are from `loop/rounds/Q13-kitchen-track`. The pause came in the middle, so a second mind took over from the first one's journal at scene 3.

## Test

The start body (`../knob-mind/body`), 150 s limit, two runs per kitchen, receipts in `test/start/`: **16 of 20 on.**

| Kitchen | 19 | 22 | 25 | 31 | 32 | 37 | 43 | 44 | 46 | 49 |
|---|---|---|---|---|---|---|---|---|---|---|
| Run 1 | off | 15.5 s | 16.4 s | 60.6 s | 20.4 s | 17.3 s | 37.9 s | 29.4 s | 132.1 s | 22.1 s |
| Run 2 | off | 15.5 s | 18.9 s | 21.7 s | 21.6 s | 17.3 s | 37.9 s | off | off | 22.3 s |

So the tap was already mostly solved outside a few kitchens. The mind's body was **not** run on these, on Kitchen 36, or on the drawers, so there is no before and after.

## What the mind learned

These are its own readings from logs and pictures. Nobody has checked them against the simulator. Its [journal](practice/journal.md) corrects itself often, so read a scene to its end.

- Kitchen 28: a push of 26 to 39 N on the front of the thin pin, 1 cm below its top, tipped it about 1 rad away from the robot. It stayed there and the task did not count as done.
- Kitchens 13 and 40: no direction it managed to test opened the tap.
- What usually spoiled a try was the body around the hand: the chest or forearm lying on the worktop edge, the idle hand pressed into the cabinet, the hips moving back when the trunk bows, or the feet turning.
- The eye's place for the tap is off by 1 to 3 cm, more than a thin pin forgives. Feeling the pin's front, top and side first placed it to a few millimetres.

## Why it probably went differently from the drawer (my reading)

- The knob had one visible cause: the drawer came ajar and was pushed shut again. Here the log never says which way the tap turns, so each wake tested one guess.
- The body kept changing on hard taps, with nothing checking that easy ones still worked. New untried moves went first and used up the time in Kitchens 28 and 20.

## Next step

1. Start again from `../knob-mind/body`, not from `unfinished-body/`.
2. After every edit, rerun two taps the body can already do, such as Kitchens 22 and 37 (about 17 s each), and refuse the edit if either fails.
3. Take over the pieces that stand alone, one at a time: the three touches, the safer way out over a basin, and the idle hand further back.
4. Then practise on Kitchens 19, 13 and 40, and run the test above (Kitchen 19 would then need replacing in it).

## Files

[PLAN.md](PLAN.md) was written first. [BRIEF.md](BRIEF.md) is what the mind was told. `trials.sh` runs the test. `practice/mind.patch` is the change against `../knob-mind/body`, and `practice/tools/` holds the scripts the minds wrote for themselves.
