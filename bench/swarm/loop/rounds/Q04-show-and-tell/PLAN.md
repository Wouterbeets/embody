# Q04 plan: showing and telling

Written before any reading was collected and before any arm ran. Numbers from building the world are marked as such.

**Question.** Does a person's showing and telling, turned into search terms by a model in the slow loop, get a search out of a hole that
it does not leave alone?

**World.** `kit/lowrack/`: G1 in front of a low rack; hand to a point 0.25 to 0.45 m high, 0.40 to 0.60 m ahead of the ankles; within 4 cm for
one second; stand again. Height, distance, side, 0 to 2 kg in the hand and friction (0.5 to 1.1) come from the seed. The rack does not collide.

**Two choices the brief left open.**
- Standing earns its half only in proportion to the reach. Paid on its own, doing nothing would score 0.5.
- A plain PD stand falls over in one second, even upright, so every arm gets the same small balance reflex at the ankles.

**Search.** The same for all: CMA-ES, 12 candidates by 4 trials a generation, 21 numbers (three key poses of six angles, three times), first step
20 degrees, 1,920 episodes. 20 rather than 10 because it did better in the untaught practice runs: the baseline gets its best setting. The same replicate number gives the same dice in every arm.

| Arm | Gets |
|---|---|
| alone | an upright start |
| shown | arm angles of two poses, 3 degrees of noise; legs not shown |
| told | the right words, through a fresh reader |
| both | both |
| told_wrong | "Lock your knees and bend at the waist", through a fresh reader |
| no_words (added) | a fresh reader and no teacher |

`no_words` is there because the reader already knows how people pick things up. If it does as well as `told`, the credit belongs to the model
and not to the teacher.

**Readers.** Five fresh Opus 5.6 readers at medium effort per arm with words; note in `PROMPT.md`. No reading is dropped or repaired, unless
the file can't be parsed, which will be reported. Advice fades to nothing over the first half of the search.

**The lesson.** Words: "Squat, don't bend. Push your hips back. Keep your weight on your heels while you reach." Poses: `demo.py`, from geometry.

**Measure.** Success (held, stood, never fell) on 100 fresh trials at 240, 480, 960, 1440 and 1920 episodes. Every replicate is reported.
Main comparison: success at 1,920 episodes, told against alone and both against alone, exact permutation test over replicates (5 against 5).
A search is **stuck** if at 1,920 episodes it succeeds in fewer than 25 of 100 trials with less than 45 degrees of knee bend at the lowest point.

**The hole, in practice runs while building.** Three untaught searches of 1,440 episodes (first step 10, 10 and 20 degrees) all ended with locked knees
(-5 to 1 degrees) and the trunk 84 to 88 degrees over: 0, 1 and 4 successes in 24. One search from a hand-placed squat had 13 of 24 after 960
episodes, so the task can be done with this body. The `alone` arm tests the hole properly. If it is not stuck in at least 3 of 5 replicates, the task gets harder
once and everything is run again.

**Guesses.** alone stuck in 4 of 5. told and both well above alone. shown between, near alone: the arm was not the problem. told_wrong like alone at
the end, slower at first. no_words close to told.

**What would make me drop the idea.** told and both no better than alone at 1,920 episodes.
