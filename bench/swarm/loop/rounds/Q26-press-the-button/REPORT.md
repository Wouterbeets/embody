# Q26: press the microwave's start button

**The target is met: in ten kitchens it had never seen, the new body pressed the button in 20 of 20 plays, each time with its first touch, without a fall.** The target was 8 of 10.
**But the champion got 19 of 20 there,** so these ten kitchens hardly tell the two apart. The gain shows in the scenes the champion loses: kitchens 13, 16, 34, 38 and 40, all used for
tuning. A kitchen exam has to say how much of that carries over.

**Hand-in:** [`candidate/`](candidate/), `626b0f41779fc89d`, built on the `kitchen` champion `3e9b927f891aec3f`. Nothing was frozen on the track and no exam was spent.

## Test: ten kitchens never used for tuning

TurnOnMicrowave, scene 1000, 150 s. The candidate was frozen and pushed before any of these kitchens was loaded.

| Kitchen | Candidate, two plays | Champion, two plays |
|---|---|---|
| 14 | 32 s, 33 s | 34 s, 37 s |
| 19 | 23 s, 23 s | 38 s, 23 s |
| 22 | 26 s, 33 s | 30 s, 30 s |
| 25 | 34 s, 33 s | 36 s, 35 s |
| 31 | 12 s, 12 s | 19 s, 18 s |
| 37 | 22 s, 22 s | 22 s, 22 s |
| 43 | 12 s, 13 s | 13 s, 13 s |
| 46 | 12 s, 12 s | 13 s, 13 s |
| 52 | 20 s, 20 s | miss, 23 s |
| 55 | 28 s, 29 s | 30 s, 34 s |
| **held** | **20 of 20**, mean 22.5 s | **19 of 20**, mean 25.4 s |

No falls and no invalid ticks in any of the 40. The machine restarted midway; two trials that had begun were played again from the start (candidate 22, champion 31). Mean track score 0.970 against 0.918; nearly all of the difference is the one miss in kitchen 52, where the champion aimed 3.5 to 4.6 cm to the side five times
and then held it in 23 s on the second play. Where both held, the candidate was 2.7 s quicker.

Tuning kitchens (1, 3, 8, 11, 13, 16, 20, 26, 28, 32, 34, 38, 40, 44, 49, 50, 56, 58), one play each: **candidate 18 of 18, champion 15 of 18** (missed 16, 38 and 40).
These are the kitchens it was built in, so they prove nothing about new ones. Both bodies fall once in kitchen 49, seconds after the start, before the task code acts.

**Scenes the champion lost in Q13** (scene 1277; same kitchens as above, so tuned on): kitchen 13 held twice in 11 s, kitchen 34 in 17 and 19 s, kitchen 40 in 36 and 27 s: **6 of 6**.
The champion had 1 of 6 in Q13 (kitchen 34, 131 s).

Other tasks in kitchen 20, scene 1000 (faucet twice):

| Task | Candidate | Champion |
|---|---|---|
| StartCoffeeMachine | 17 s | 17 s |
| OpenDrawer | 13 s | 13 s |
| OpenMicrowave | 53 s | 53 s |
| OpenCabinet | miss | miss |
| TurnOnSinkFaucet | 94 s, 88 s | 64 s, miss |

The change can't reach these tasks (see Merging), so any difference is luck: with the faucet, the two bodies had already parted at tick 50, before the task code acts.
CloseDrawer and PickPlaceCounterToSink were not played.

## What was wrong, and what changed

1. **The eye knows the direction, not the distance.** Its rays to the button are right to about 1 cm, but averaged 3D points were 2 to 4 cm off. `panel.py` keeps the rays and
   settles the depth of the microwave's front where they agree. This does most of the work: all 20 test plays needed one touch.
2. **A touch that starts nothing is news.** `feel.py` keeps a map of places touched in vain, across attempts, and presses the most probable place left. Needed once in the 38 test and tuning plays (kitchen 56),
   so its worth is shown only by the trial with the eye shifted 3 cm on purpose.
3. **The "ghost button" of kitchen 13 was the body's own first guess.** The real one was refused for being 1.5 cm too low. Buttons from 0.90 to 1.70 m now count.
4. **Kitchen 40 tips because the arm meets the fridge beside the oven.** The waist-high ring sees the fridge; the robot stands further left, raises the arm folded and turns the hand.
5. **Above 1.40 m the finger ended 2 cm low.** The knees straighten and the weight moves forward before the reach.

Planned but not needed: giving up a place after two blocked walks.

## What failed on the way

- Taking the middle of all sightings: at the picture's edge the eye calls the stop button "start". The densest spot, with edge pictures counting little, works.
- In kitchens 16 and 40 the finger was blocked three times over (housing, worktop, fridge), each seen only after the one before was solved.

## Merging with Q18 and Q20

New files `panel.py` and `feel.py` stand alone. The rest is hooks: `_button`, `_crowded`, `_squeeze` and `_feel` in `tasks.py`, the `then` step in `manip.py`, `panel()` in `vision.py`, and one entry in `skills.json`.
Everything in `tasks.py` is behind `name == "TurnOnMicrowave"`, apart from two optional skill keys that no other skill has.

## Limits, and what to change first

- Few trials: one scene per kitchen. A replay repeats nearly the same trial, so 20 plays are ten independent ones. Only a kitchen exam says what it is worth in the score.
- Buttons above 1.54 m, and less than 2 cm from a neighbour's side, were not met.
- **OpenMicrowave is unchanged.** Kitchen 40 may miss for the same reason, the arm against the fridge. Next: give the door handle the same `_crowded` stance and `panel.place("mw_handle")`.
- **First thing to try:** the same rays for cabinet handles and the tap. What breaks: a `Panel` needs a front square to the room, and three places to look from.
- `ARM_ROOM` (0.31 m) and the two stances belong together; move one and the elbow catches again.
- `tools/trials.py` repeats all of this; `tools/replay_eye.py` tests a new eye on recorded pictures in seconds.
