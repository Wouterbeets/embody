# Q26 plan: find and press the microwave's start button

Written before any trial was scored in this round.

**Split of the practice pool** (exam and held-out kitchens are never loaded)
- Tuning kitchens: 1, 3, 8, 11, 13, 16, 20, 26, 28, 32, 34, 38, 40, 44, 49, 50, 56, 58.
- Test kitchens, played only when the candidate is frozen: 14, 19, 22, 25, 31, 37, 43, 46, 52, 55. Not used by the champion's makers (1 to 10) nor in Q13.
- Scene seeds: 1000 for the test (what `play.py` gives practice seeds 0 to 33). Every test trial is played twice, by the candidate and by the champion.

**Ideas, one at a time**
1. *Low microwaves.* The search only accepts a button within 45 cm of 1.464 m. In kitchen 13 the button is at 0.999 m, 1.5 cm too low, so it is refused
   and the robot walks to the guess it began with. The brief's "ghost 64 cm to the side" is that guess, not a sighting. Fix the gate. Drop if 13 is still never seen.
2. *A place that can't be reached.* After two blocked walks to a guess, look around again instead of walking there.
3. *Feel for the button.* A touch without a click says "beside the finger". Keep a map of touched places on the microwave's front, across attempts, and
   touch the nearest untouched place next, sideways first. Drop if the finger can't hold a 1.5 cm step.
4. *Fit the microwave.* Use handle, stop button and front together to place the start button. Drop if the eye's errors are shared by all three.
5. *High buttons.* Another stance and posture for buttons above about 1.4 m, found on a bench without a kitchen.

**Success.** 8 of 10 test kitchens held, in both plays or on average, no more falls than the champion.
**Stop.** Target met, or three ideas in a row that bring nothing.

## Frozen for the test, 2026-12-24, before any test kitchen was loaded

Candidate `626b0f41779fc89d` (`loop.py`'s hash of `candidate/`). Ideas 1, 3, 4 and 5 are in it; idea 2 was not needed. In the tuning kitchens it has held every
trial finished so far (9 of 9, scene 1000). Test: the ten kitchens above, scene 1000, 150 s, two plays each, candidate and champion, `tools/trials.py`.
Whatever comes out is reported; the candidate is not changed afterwards.
