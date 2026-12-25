# Q28: teach it to empty a dishwasher

**The robot can do the job, but our sentences did not clearly beat the model's own advice.** Pull the rack, take a plate, put it on the counter: with 480 practice tries per stage, all three groups
end at 82 to 88 whole jobs in 100. The skill put together from the best motions does **99 of 100 fresh trials, with no fall and no dropped plate**. Any advice helps early: after 96 tries per stage the untaught
robot finishes 0 jobs in 100, with its own advice 36, with our sentences 70.

| | Question (rule written first: p < 0.025 and 10 points) | Difference | p | Call |
|---|---|---|---|---|
| 1 | One sentence per stage against own advice, each stage alone, whole search | +1.5 | 0.20 | **not shown** |
| 2 | The same, whole job after 480 tries per stage | +6.0 | 0.47 | **not shown** |

Mean successes in 100 fresh trials after 48 / 96 / 240 / 480 practice tries, eight searches each. The whole job has its eight runs at 480 in brackets.

| Group | Pull the rack | Take the plate | Put it down | Whole job, after 96 / 480 |
|---|---|---|---|---|
| no teacher | 58 / 93 / 100 / 100 | 18 / 45 / 90 / 98 | 0 / 0 / 24 / **94** | 0 / 87 (100, 100, 0, 100, 100, 97, 100, 100) |
| own advice | 100 / 100 / 100 / 100 | 84 / 91 / 100 / 99 | 57 / 58 / 62 / 62 | 36 / 82 (48, 59, 96, 83, 100, 100, 97, 76) |
| **told** one sentence | 100 / 100 / 100 / 100 | 96 / 100 / 99 / 100 | 57 / 58 / 61 / 62 | **70** / 88 (97, 95, 73, 73, 97, 93, 97, 82) |

Whole job after 480 tries, 800 trials per group: falls 0 / 4 / 2, plates dropped 83 / 109 / 67, trials the physics broke 0 / 2 / 2 (no teacher / own / told).
Every search and comparison is in [results.txt](results.txt). Clips: [the whole job](clips/whole-job.mp4), and [own advice beside our sentences](clips/taught-or-not.mp4) after 96 tries.

## What it says (nothing below was tested by a rule set first)

- **Tries a sentence saved.** Against silence: the pull works from 48 tries instead of 240, the plate from 96 instead of 480. Against the model's own advice: none on the pull, about 144 on the plate, none on the putting down.
  The plan's own count (480 less what `told` needed to reach the end of `own`) gives 432, 384 and never, but it flatters the sentence, because `own` was also there early.
- **Advice made the last stage quick to start and then held it back.** All 16 readers, told or not, turned the palm down and set limits that shut out palm up. The limits were lifted after 240 tries, but by then the search had settled, and none crossed over. They stopped at 62. Seven of eight untaught searches found
  palm up, carrying the plate like a waiter, and reached 100. Practised alone, palm down put down at most 4 of the 35 heaviest plates; palm up put down all 35. We had nearly used "palm up, like a waiter" as a bad tip.
- **Many dropped plates were the fault of the stage before.** In the whole job the same palm-down motions went from about 62 to 82 and 88. Stage three was practised from our hand-made grip, 4.8 cm below the rim. The searches learned
  to grip deeper, mostly 5 to 7 cm, and then heavy plates often stayed in the hand. Our sentence says "well below its rim", which may be why `told` leads by 34 after 96 tries (p = 0.045, not a call).

## The tip test: 48 tries with the tip beside 48 without

| Rule | Good tips thrown away | Bad tips let through |
|---|---|---|
| Keep it unless it adds falls (the brief's) | 0 of 12 | **12 of 12** |
| Keep it unless it adds falls or lowers the score (ours, also written first) | 4 of 12 | **2 of 12** |

The falls rule is no test here, because the robot hardly ever falls: it kept "hold it only by the very edge", which took successes from 100 to 0. With the score rule, the four good tips thrown away were all our sentence for putting the plate down,
given to a robot already in training. In 100 other trials it did worse in three of those four, so the test was right and our label was wrong. The two bad ones let through were the knee tip on robots it did not harm (100 before and after).
On the 48 first readings, which all helped, both rules threw away two, each for a single fall.

## A real teacher

Three clips of failures, one question each, are in [clips](clips/README.md). No answer has come yet, so there is no such group. Nobody else wrote one.

## The finished skill

[skill.json](skill.json) holds three motions, each with what must be true before and after it. [skill.py](skill.py) checks those conditions as it plays and stops where one fails. To patch a stage, change its numbers and run
`python skill.py check`. Each motion is the one with the best last 48 practice tries of the 24 for its stage. They come from `own`, `own` and `alone`: no motion from `told` was picked. The check used 100 seeds nothing else had used, and was added after the plan.

## Limits

- One simulated robot, one plate per job, and no person has taught it yet. We wrote the sentences and knew the scene.
- Only friction holds the plate (no welds; without friction it slips out). The hand's closed shape and the order of moves are ours. The body is told where the bar and the plate are.
- The point about the grip rests on comparing runs, not on a test that changes only the grip. One more search round, with stage three practised from the learned grip, would settle it.
- All machines stopped for two hours. Jobs that were cut off were run again from the start with the same seeds.
- The runs here are shortened. `mass.py` and `skill.py make` need the raw ones, which `run.py` makes again.
