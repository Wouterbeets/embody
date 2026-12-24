# water_plant: 150 of 150 in the benchmark's four sensor setups

An Allegro hand on a Franka arm picks a spray bottle off the table, holds its nozzle by the plant and keeps the trigger pulled
for 0.6 s. Pulling the trigger anywhere else ends the episode as a failure, so the index finger must stay off it during the carry.

| success %, 150 episodes each | no touch | touch |
|---|---:|---:|
| exact object poses | 100 | 100 |
| camera-like poses (15 Hz, 66 ms late, 3 mm / 2 deg bias, jitter) | 100 | 100 |
| our harder test: camera-like, and the bottle is unseen while the hand is on it (`covered`) | 98.7 | 98.7 |
| harder still: `covered` with 3 times the camera error | 88.0 | 88.0 |

No errors. The median win takes 8.8 s of the 20 s allowed. Best published score: 88.7 (pi0.5).
**This is not a like-for-like win.** The published policies work from camera images. This body is handed object poses.
It never reads `obs['hinges']`, which was exact in every tier when these ran.
150 of 150 puts the true rate above about 97.5% (95% confidence). The columns share seeds, so they are not independent scenes.

**Two freezes.** The first body (`history/04`, scores in `results/first-freeze/`) ran once on the standard confirm seeds: 100 in all four benchmark setups.
It scored 0 of 40 on `covered` practice seeds, because it never saw the bottle rise. The second body (`body.py`, `FROZEN.sha256`, committed first) fixes that.
The table is the second body, run once on new seeds 4000000 to 4000149. The runner labels those files `dev` because the seeds were given by hand.

## What touch was worth: nothing here

Win, length and bets matched with and without touch in all 150 `covered` episodes, and in 149 of 150 at 3 times the error.
A finger that stops short of its command already says "I am holding something", and the same signal on the index finger says the trigger is pushing back.

## What each step was worth

| change | practice result |
|---|---|
| 00 first lift: fingertip poses solved with the wrong fingertip point | lifts, bottle twists out of the grip |
| 01 thumb set between the two gripping fingers, index aimed under the trigger | about half the pulls work |
| 02 trigger pulled at 0.6 rad/s and deeper, retry after a skid | 20/20 exact, 90/100 camera |
| 03 wrist 2 cm lower, so the index pad reaches below the trigger's top edge | 99/100 camera |
| 04 squeeze harder if the trigger stops just short | 120/120 camera with randomised dynamics |
| 05 hidden bottle is taken to be where the grip last held it | `covered` 0/40 to 40/40 |

Taking parts out of the first frozen body (50 practice seeds, camera): wrist 2 cm higher 96. Faster pull, no squeeze, no lower aim and
trigger not watched each stayed at 100. Hand geometry did the work. The retries only matter when the geometry is off.

## Failures that remain

- `covered`, 2 of 150: the trigger stops at 0.32 to 0.33 rad and 0.34 is needed. The fingertip has bottomed out on the bottle,
  so squeezing harder cannot help. It should back out and pull again from higher up.
- 3 times the error, 18 of 150: 15 loop between "above" and "lowered" and never close. 3 stop just short of a full pull, as above.
- The body only handles a bottle lying as the benchmark places it. After a drop that rolls it, it has no other grasp.

## Lessons for another hand

- `obs[...]['tips']` is the last finger joint, not the pad. The pad is 2.9 cm further along (4.3 cm for the thumb).
- Solve the hand pose from fingertip targets in the object's frame, offline. It replaced hand tuning.
- Put the thumb between the opposing fingers, or the object pivots about one of them.
- Pull a damped trigger slowly, and touch it below its edge. A fingertip that starts level with the edge rides over it.
- Bet on "the object rose", but keep a belief of where it is in the hand for when it cannot be seen.
