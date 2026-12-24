# Round 2 plan: something the model can't guess

Written and pushed before any reading was collected and before any search ran.

**Why.** In round 1 the model came up with the squat by itself, so the teacher's words added nothing. Here the teacher knows a fact about this
robot that no general knowledge gives: its knees give way past 60 degrees. The model's natural advice, a deep squat, now makes it fall.

**World.** Round 1's, with two changes (`badknee.py`): a knee bent past 60 degrees keeps a tenth of its strength for the rest of the episode; and partial
credit goes to the best full second instead of the closest moment, so swinging past the point no longer pays.
Checked with round 1's final motions: three squats fell on 16 of 16 trials, the best locked-knee bend succeeded on 9 of 16. So the task can be done.

**Arms.** The same search, settings and 1,920 episodes for all.

| Arm | Gets |
|---|---|
| alone | an upright start, no reader |
| own | a fresh reader, no teacher: "Use your own judgement" |
| told | a fresh reader and one fact: "Careful, this robot has bad knees. Past about 60 degrees they give way." No solution is given |
| own_look | `own`'s first 480 episodes; then a second fresh reader sees every attempt (score, falls, posture) and writes new advice for the other 1,440 |

`own_look` is the fair rival: a model in the slow loop can look at what happened and may find the bad knees by itself.

**Runs.** 8 searches per arm, 32 in all, each with its own reader (24 readers, Opus 5.6, medium effort). No more will be added, whatever comes out.
No reading is dropped or repaired unless it can't be parsed, which will be reported. A replicate has the same dice in every arm.

**Measure.** Successes in 100 fresh trials (seeds from 6,000,000, not used before) at 240, 480, 960, 1440 and 1920 episodes.

**The rule for calling it.** One main test: `told` against `own` at 1,920 episodes, exact two-sided permutation test, 8 against 8.
- **The person's words add something:** p < 0.05 and `told` at least 10 points higher.
- **They hurt:** p < 0.05 and at least 10 points lower.
- **Not shown:** anything else.

Side questions, reported with p-values but not used for the call: `told` against `own_look` (could the model have found it by looking?), `told` against `alone`,
`own` against `alone` (does confident wrong advice cost anything?), and the same at 480 episodes.

**Guesses.** own near 0 and below alone. told about 40. own_look close to told at the end, because falls and knee angles stand side by side in its table.
alone better than in round 1, because of the score.

**Outcome (added after the runs).** `told` 32, `own` 8 of 100 at 1,920 episodes, +24.6, p = 0.002: yes. The `own_look` arm was not run here; the arm with two looks replaced it. Full results: [Q16](../../Q16-teach-what-it-cant-guess/REPORT.md).
