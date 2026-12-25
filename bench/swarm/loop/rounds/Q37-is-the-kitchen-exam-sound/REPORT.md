# Q37: is the kitchen exam sound? (partial, stopped on request on 25 December)

**So far: no free wins and no lucky crowns, but only a small part of the trials was played. Don't open the exam yet.** Two repairs come with it as one
[patch](patches/kitchen-log-and-scene.patch). It is not installed, and its scene name has not run on the real simulator.

| Question | Answer so far | How sure |
|---|---|---|
| Does today's judge finish real trials? | 18 of 18 champion trials, no errors, at most 861 s against a limit of 3,600 | **Partial**: 40 were planned, two or more bodies were running beside it, and the first few trials came before the check for unsound starts |
| Does the jail close? | Yes: no network, no simulator, no host files, no other processes | One real trial with a [probe](tools/probe_servo.py) |
| Is a killed trial blamed on the machine? | Yes, twice, by accident, when memory ran out | Both died early on. Killing one half-way and resuming was **not tested** |
| Same trial, same result? | 3 trials played twice: two within a second, but one drawer held at 14 s was never touched the second time | **Open**, see below |
| Can a task be done from the start? | No: 0 of 238 practice scenes (34 kitchens, 7 tasks, one scene each), also after 3 s with a limp robot | Done. It covers scene 1000 only |
| Same physics as the plain benchmark? | Friction, weights, joints and motor limits: unchanged in all 238. Contact settings differ | Done |
| What does a fumbling body score? | 0 of 14 | **Partial**: 2 or 3 trials per family, 30 were planned. This rules out little |
| Does the rule crown an equal body? | 5.5% win the first exam, 0.5% also pass the replay | Simulated, from 31 pairs |

## Findings

1. **A body can put a file of the judge's into its own log.** The judge follows links that the body leaves in its folder. In the real trial the probe's log held the machine's own `/etc/hostname`.
   The body can't read the file, but logs are shared. A half-written archive, or the champion's temporary one, can also break the trial. Repaired, with [four tests](tests/test_sound.py) that fail on today's kit and pass on the patched one.
2. **A trial's scene mark only repeats the seed.** RoboCasa picks its objects from the files it finds, so a machine without some of them could build another scene from the same seed, and the judge would not notice.
   This comes from reading the code. I did not play it. The patch names a scene by what was built.
3. **One wall accident can refuse a candidate.** The limit on invalid ticks is a mean of +5 per trial. Two fumblers were thrown or pushed through a wall, sank 20 cm and collected 22,397 and 27,602 invalid ticks. One such trial adds about 150 to the mean of an exam.
   It never happened in 179 earlier trials of champion-like bodies. Proposal, not built: count at most 500 invalid ticks per trial.
4. **Contact settings.** The judge uses pyramidal friction cones, impedance ratio 1 instead of 20, another solver, and no air. The first, second and last are robosuite's own settings for this robot. The effect on grip was not measured.

## The exam's strength

From the luck in 31 pairs (28 of them from Q13), 200 simulated exams per line ([all lines](results/sure.txt)):

| True gain | Wins the exam | Also passes the replay |
|---|---|---|
| 0 (first exam of a reign) | 5.5% | 0.5% |
| 0 (second, fifth) | 1%, 0% | 0%, 0% |
| +0.057 | 50% | 37% |
| +0.086 | 82% | 75% |
| +0.114 | 96% | 92% |

So a body must be about 0.06 better to win half its exams, and about 0.07 to be crowned half the time. With 4 to 11 pairs per family these numbers are rough.
The simulation draws every scene independently, while a real exam has only 16 kitchens, so it is somewhat too sure of itself.

## Next, in this order

1. **Play `Easy` 1000 five times** with the judge and with `tools/many.py`. Champion held at 14 s once and walked about without touching the drawer once. It may be luck or my recorder. Until that is known, don't trust `results/second/`.
2. Finish the plan: `judge_trials.py` up to 8 per family, `many.py` for the second play and for `fumbler` and `blindfold` (built, never played), then `pairs.py` and `how_sure.py`. That is several hours on one machine. Results that exist are kept.
3. Kill a trial half-way and play it again. Compare one seed on two machines with the patch. Measure what the new start check costs with three trials at once. The check was asked for, but no scene was passed over in my trials, so that path is **not tested** here.
4. Install the patch before the exam is frozen: it changes the fingerprint.

**Mistakes of mine.** An early fumbler walked the wrong way and a second one stood still because of a fault in its code; those trials are not counted, except the sunk one in finding 3. Too many programs at once ran the machine out of memory seven times; three trials of 3 GB each fit in 16 GB, with little beside them.
