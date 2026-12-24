# Q16: teaching what the model can't guess

**One sentence about a hidden fact helped a lot on two of three robots and not at all on the third. By the rule we wrote down first, neither pooled
question is a yes.** The bad-knee robot, called by its own earlier rule, is a yes: 32 successes in 100 with the sentence, 8 with the model's own advice.

| | Question | Difference | p | Call (needs p < 0.025 and 10 points) |
|---|---|---|---|---|
| 1 | Person against model alone, rack and handle | +11.5 | 0.072 | **not shown** |
| 2 | Person against model with its own logs, all three | +10.5 | 0.036 | **not shown** |
| | Person against model alone, bad knee (own rule: p < 0.05) | +24.6 | 0.002 | **yes** |

Successes in 100 fresh trials at the last budget. Mean, then each search.

| Arm | Knee gives way past 60 degrees | Rack rolls unless entered from the side | Handle jams unless pushed down first |
|---|---|---|---|
| alone | 15 (20, 12, 0, 9, 44, 15, 0, 19) | 17 (37, 0, 0, 33, 16) | 0 (0, 0, 0, 0, 0) |
| own advice | 8 (23, 1, 0, 0, 16, 21, 0, 0) | 13 (26, 12, 15, 0, 11) | 0 (0, 0, 0, 0, 0) |
| own + two looks at the logs | 12 (0, 2, 0, 28, 8, 40, 14, 0) | 8 (0, 10, 10, 20, 1) | 17 (0, 10, 0, 36, 38) |
| **told** one sentence | **32** (33, 36, 21, 31, 30, 65, 9, 33) | **8** (0, 13, 0, 28, 0) | **28** (44, 10, 34, 22, 28) |
| shown by hand | 53 (55, 55, 56, 61, 40) | 24 (5, 39, 7, 51, 16) | 44 (55, 71, 12, 70, 11) |
| told and shown | 38 (53, 24, 33, 29, 49) | 20 (22, 22, 9, 31, 16) | 52 (49, 66, 12, 72, 63) |
| false sentence | 1 (0, 7, 0, 0, 0) | 18 (25, 0, 0, 41, 25) | 0 (0, 0, 0, 0, 0) |
| as far, no meaning | 12 (34, 0, 0, 0, 24) | 9 (20, 15, 12, 0, 0) | 5 (23, 0, 0, 0, 0) |

Episodes: 1,920 for knee, 960 for the others. Every budget and pair is in [results.txt](results.txt). [clip.mp4](clip.mp4): one knee trial that the taught search
passes; that search passes 33 of 100, and the untaught one on the left 0.

## What it says (below the two calls, nothing here was tested by a rule set first)

- **What a sentence was worth.** Handle: `told` averaged 35 of 100 at 144 episodes, the first check. `own` was still at 0 after 960, so at least 816 episodes.
  The logs arm ended at 17 after 960: again 816. Knee: `told` passed the final mean of `own` and of `logs` by 480 of 1,920 episodes: 1,440. Rack: nothing.
- **The model never proposed these facts unasked.** Without a teacher its readers chose a deep squat, a straight reach and a plain pull, in every search.
- **Its own logs revealed two of the three.** After two looks, 3 of 5 handle readers pushed down first; those searches ended at 10, 36 and 38, the other two at 0.
  In knee, the five readers who started the knees at 66 degrees or less ended at 2 to 40; the three who started at 88 or more ended at 0. No rack reader found the side.
- **Knowing is not doing.** All five told rack readers swung the arm out first, as asked. In 45 to 82 of 100 trials the hand then neither worked nor
  rolled the rack: it did not hold the point. The untaught searches sometimes came in sideways by luck, and that did as well.
- **Showing gave the highest mean, or close to it, everywhere.** But the shown motions already worked when noise-free (6 of 10, 16 of 30, 6 of 10), so `shown` begins near an answer.
- **Meaning mattered, not just a push.** The same size of change without meaning gave 12, 9 and 5. A false sentence kept knee and handle at about 0.

## Limits

- One simulated robot and one sentence per fact, written by us, who knew the fact. Five or eight searches per arm.
- The knee robot has two bad knees, not one. The rack and the handle are rules about where the hand is; nothing pushes back on it.
- The knee demonstration came from an earlier search, the rack's from tuning. No person moved a robot.
- When this plan was written, 16 of the 24 knee results were known (8 alone, 5 own, 3 told); no logs result was. The knee rule is older than all of them.
- A saving bug lost some searches, and cleared claims made some run twice. All ran again from the same seeds; see `PLAN.md`.
- `handle-shown-2` and `handle-both-2` are identical by nature: they share a start and dice, and the extra limits touched only four candidates in the first half, none of which counted.

**Next:** give the rack robot an arm motion it can steer (hand position rather than joint angles), then repeat the same sentence. That separates a sentence that fails from a body that can't obey.

**Again:** `python run.py --share DIR` (hours on 4 cores), `python analyse.py`, `python entry.py`. Raw logs are kept outside the repository.
