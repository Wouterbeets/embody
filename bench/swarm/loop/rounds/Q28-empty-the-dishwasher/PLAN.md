# Q28 plan: teach it to empty a dishwasher

**Question.** Q23 found that one sentence is worth hundreds of episodes, in worlds where nothing pushed back. Does that hold when the robot must pull a real rack, hold a real plate and put it down,
with one sentence per stage? And can a short test tell a good tip from a bad one? Written and pushed before any reading was made and before any scored search.

**The world** (`washer.py`). A G1 with its own three-finger hands. A rack on a dry rail with a stop (20 cm), three loose plates in slots, a solid counter at 0.9 m that hangs over the back of the rack.
Friction 0.6 to 1.0, plate 0.22 to 0.38 kg, rail 8 to 16 N, left or right hand, bar 49 to 55 cm ahead. Only friction holds a plate: no welds, no adhesion (`test_q28.py`; with the friction taken away the plate slips out).

**The body** (`hands.py`). Q23's whole-body solver, now also with the direction of the hand. The search sets 8 or 9 numbers per stage (`stages.py`). The order of the moves in a stage is ours, and so is the closed hand's shape,
which was tuned beforehand to hold a plate straight. So the search does not invent the job; it finds how deep, how turned, how far and how fast.

**Checked by hand** (40 trials from standing): pull 40, lift 40, put 28. Palm up, the put worked 0 times in 18, palm down 18 in 18, on three trials with six small variations each.

**Practice searches, and what they changed.** Without a teacher and from the plain start, pull and lift reached 30 of 30 within 240 episodes, put 18 at 240 and 23 at 480. A second put search had 0 at 240 and 30 at 480,
**palm up**: far over the counter, with the hand hardly moving back. So our sentence names one way that works, not the only one.
So an untaught robot gets there, and what a sentence can save is at most a few hundred episodes. We therefore look early: 48, 96, 240 and 480 episodes, and 480 is the end. The world was not changed.

**Groups.** For each stage: `alone` (plain start), `own` (a fresh reader, no teacher), `told` (a fresh reader and one sentence). Eight searches each, 72 in all. 48 readings, by Opus 5.6 readers at medium effort who see only their note.
Nothing is repaired unless it can't be parsed. `lift` and `put` begin where the hand-made motion ends the stage before, in the same 240 practice and 100 fresh trials for all groups.
The sentences are in `teach.py`.

**The whole job.** Search r of the three stages of a group are joined and played from standing in 100 other fresh trials. Now each stage begins where the group's own last stage ended. A stage that fails ends the trial.

**The rule for calling it.** Exact two-sided permutation tests, eight against eight, shuffled only within a stage. Two questions, so p < 0.025 each, and at least 10 successes in 100.
1. **Is a sentence per stage worth something?** `told` against `own`, successes averaged over the four checks, three stages together.
2. **Does it show in the whole job?** `told` against `own`, whole job done after 480 episodes per stage.

Behind by as much means it hurts. Anything else: not shown. No searches are added. All else is reported without a verdict. A sentence's worth in episodes: 480 less what `told` needed to reach the final mean of `own`.

**The tip test.** 48 practice trials with the tip beside the same 48 without it. The rule from the brief: keep the tip unless it adds falls. A second rule, ours: keep it unless it adds falls or lowers the mean score.
- Six tips given to a robot in training (the `own` searches 0 to 3, after 96 episodes): the three sentences, and three bad ones that sound right (`BAD`): bend the knees more, hold the plate by the very edge, put it down close by at the edge of the counter. A fresh reader turns each into
  settings: 24 readings.
- Each of the 48 first readings, beside the plain start.
- The truth: the successes of both in the 100 fresh trials. "Good" and "bad" are our labels from before; if the fresh trials disagree, both are reported.
Counted: good tips thrown away and bad ones let through. No verdict; four tests per tip are too few.

**A real teacher.** Clips of failures with one question each go to a person. If an answer comes, it goes through the tip test and gets an arm of its own, reported apart. Nobody else writes one.

**Known limits.** We wrote the sentences and know the scene. A trial that breaks the physics engine (about 1 in 40 hand-made puts) counts as a failure and is reported. The body is told where bar and plate are.

**Guesses.** 1: yes, mostly from lift and put at 48 and 96 episodes. 2: not shown, since all groups should be near the ceiling by 480. Tips: the falls rule lets the last two through, because they drop plates and don't cause falls; the second rule catches both.

**Changed after the first push, before any scored search.** That push said the second put practice search was stopped unread. It had finished, and is now reported above. It showed that palm up can work, so the third bad tip,
"palm up like a waiter", was replaced. The 48 first readings don't mention the bad tips. `run.py` and the calling rule are as pushed.
