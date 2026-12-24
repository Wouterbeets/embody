# Q04: showing and telling

**Teaching got the robot out of the hole. But the model already knew the squat without a teacher, and "bad" advice worked just as well.**

Successes in 100 fresh trials (reach, hold one second, stand up, never fall), after 1,920 practice episodes. Five searches per arm.

| Arm | Each search | Mean | Against alone | Stuck |
|---|---|---|---|---|
| alone | 0, 0, 0, 10, 10 | 4 | | 4 of 5 |
| shown: two arm poses | 0, 13, 11, 8, 46 | 16 | p = 0.17 | 4 of 5 |
| told: "squat, don't bend..." | 29, 34, 35, 54, 20 | 34 | p = 0.008 | 0 of 5 |
| shown and told | 49, 22, 39, 27, 45 | 36 | p = 0.008 | 0 of 5 |
| told wrong: "lock your knees..." | 28, 54, 51, 24, 70 | 45 | p = 0.008 | 1 of 5 |
| no words: a reader, no teacher (added) | 49, 35, 15, 27, 52 | 36 | p = 0.008 | 0 of 5 |

Exact two-sided permutation tests, not corrected for five comparisons; 0.008 is the smallest value five against five can give.
All five budgets are in `results.txt`. [clip.mp4](clip.mp4) shows `alone-0` next to `both-0` on one rack where the taught one succeeds; that one
succeeds on 49 of 100 and the untaught one on none.

## What it says

- **The hole is real.** Four of five untaught searches kept their knees locked and leaned over 72 to 98 degrees. Two of them only swung past the
  point and never held it.
- **Words beat showing the arm.** Arm poses alone left the knees nearly straight in every search. Leg advice changed the legs in every search.
  Both together did better than words alone early (18 against 7 at 480 episodes, p = 0.048), and no better at the end (36 against 34).
- **The teacher added nothing the model lacked.** Readers with no teacher proposed a squat all five times. `told` minus `no_words` is -1, p = 0.93.
  So this experiment supports a model in the slow loop. It does not yet show that a person's words add to it.
- **The "wrong" advice was not wrong for this robot.** With locked knees, ankles pushed back and a balance reflex, it bends to 90 degrees and
  reaches the rack; four of the five searches never fell in 100 trials. Those searches kept that posture and improved on it. They did not recover to a squat, so this arm can't show whether
  the robot recovers from bad advice.

A likely reading: any confident, whole-body starting point gets past the hole, because the untaught search takes small steps from standing.
No arm started from a random far pose, so this is a guess.

## Limits

- **The score helps dig the hole.** Partial credit goes to the closest approach at any moment, so swinging past earns marks (`swing.txt`).
  Credit for the best full second would be fairer. The untaught arm might then do better.
- Not finished learning: successes jump between budgets, and the step size had only halved by the end. 1,920 episodes rank the arms, they don't give a ceiling.
- Falls come from single searches: one `told` (40 of 100), one `no_words` (39) and one `told_wrong` (19). The rest fell 0 to 7 times.
- The rack does not collide. Every arm has the same ankle balance reflex, because a plain PD stand falls over within a second even upright.
- The words go in as a start, limits and rewards together. Which one does the work was not separated.
- "Showing" was computed from geometry, not recorded from a person.

## Changes from the brief

Standing pays only in proportion to the reach (otherwise doing nothing scores 0.5). `no_words` was added. "Stuck" means under 25 of 100 with
less than 45 degrees of knee bend. These were fixed in `PLAN.md` before any arm ran. The machine stopped once midway; unfinished searches were started
again from the same seeds. There is no `candidate/`: this world has no champion.

## Next

1. **Teach something the model can't guess**: a left knee that must not bend past 60 degrees, a rack that slides, a hidden handle. Then `told` against
   `no_words` measures the person. This is the test the idea needs.
2. Add an arm that starts from a random far pose, and pay for the best full second.
3. Record a real person guiding the whole body, legs included.

## Run it

`python run.py` (about 100 minutes on 4 cores; `pip install mujoco==4.2.0 mujoco-menagerie==2026.12.10 numpy cma`), then `python analyse.py`.
