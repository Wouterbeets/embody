# Q23: a body that can do what it is told

**It was the body, not the sentence.** With a hand it can steer, the robot that is told "come in from the side" gets 83 successes in 100 on the rolling rack, averaged over the
search. With the model's own advice it gets 19. Two more corrections did not add anything, and a lesson card did not clearly beat repeating the sentence on a moved rack.

| | Question (rule written first: p < 0.0167 and 10 points) | Difference | p | Call |
|---|---|---|---|---|
| 1 | Strict rack: one sentence against own advice, whole search | +64.4 | 0.0002 | **yes** |
| 2 | Three sentences against one, at the end, strict rack and handle | -2.2 | 0.54 | **not shown** |
| 3 | Moved rack: lesson card against the sentence alone, whole search | +3.1 | 0.091 | **not shown** |

Mean successes in 100 fresh trials after 240 / 480 / 960 practice episodes, then each of the eight searches at 960.

| Group | Strict rack | Handle | Moved strict rack | Q16's rack |
|---|---|---|---|---|
| alone | 0 / 5 / 43 (87, 0, 83, 86, 0, 0, 86, 0) | 0 / 0 / 5 (0, 0, 0, 1, 0, 42, 0, 0) | | |
| own advice | 6 / 9 / 41 (77, 83, 0, 0, 86, 0, 0, 83) | 0 / 0 / 0 (all 0) | 0 / 0 / 9 (0, 0, 71, 0, 0, 0, 0, 0) | 20 / 64 / 86 (88, 85, 88, 91, 88, 87, 88, 76) |
| **told** one sentence | **80 / 85 / 84** (85, 84, 76, 88, 85, 84, 86, 83) | **46 / 45 / 43** (39, 34, 33, 42, 43, 54, 50, 49) | **62 / 72 / 68** (70, 57, 67, 68, 73, 73, 73, 67) | **75 / 85 / 86** (85, 89, 89, 87, 86, 85, 88, 82) |
| false sentence | 0 / 0 / 0 (all 0) | 0 / 0 / 0 (all 0) | | |
| told, then corrected | 80 / 68 / 78 (77, 51, 83, 87, 86, 85, 85, 69) | 46 / 44 / 44 (35, 57, 41, 23, 46, 62, 46, 46) | | |
| card of the lesson | | | 72 / 70 / 71 (69, 78, 68, 78, 65, 74, 65, 70) | |

Every comparison is in [results.txt](results.txt). [clip.mp4](clip.mp4): the first strict-rack search of `own` and of `told`, after 240 episodes each, on the first fresh trial.

## What it says (below the three calls, nothing here was tested by a rule set first)

- **Episodes a sentence saved: 720 of 960** on the strict rack, the handle and the moved rack. `told` passed the final mean of `own` at the first check. On Q16's rack, 0:
  both end at 86, though `told` led by 56 points at 240.
- **The steerable body made Q16's rack easy.** There the joint-angle body ended at 8 when told and 13 with own advice. The same sentence and the same rack now give 86, and so does no teacher.
  The sentence still matters early and where the rule is strict. Untaught searches find the side by luck: half of them on the strict rack, one in eight on the moved one.
- **On the handle the sentence is needed.** Only one untaught search in 16 ended above 1. The steerable body raised `told` from 28 to 43, at the same number of episodes.
- **A teacher's wrong tip costs something.** Our balance sentence was "Bend your knees a bit more, and go down slower". For this body it is bad advice: more knee bend went with more falls
  (0.63 correlation on the racks, 0.86 on the handle, over all checks above 20 successes). After it, falls on the strict rack rose from 8 to 27 in 100 at the 480 check, and
  most searches recovered later. On the handle they ended at 44, against 17 without the corrections. Success on the handle stayed the same, because fewer trials jammed.
- **The lesson transfers.** Told only the sentence, the robot already gets 62 on a rack 10 cm further and 20 cm higher after 240 episodes. The card gave 72 there, then nothing extra.
- **A false sentence stops the search from finding the answer.** All 16 ended at 0, also on the rack where luck gave the untaught searches four hits in eight.

## Limits

- One simulated robot. The rack and the handle are rules about where the hand is; nothing pushes back on it. No person taught a robot.
- We wrote the sentences and the follow-ups, and we knew the facts. We chose the bad balance tip, so call 2 tests these corrections, not correcting in general.
- The brief asked for four sentences. The fixed rule never needed a third correction (fewer than 5% of trials fell short), so `turns` had three. It also restarts the search's step size at each one.
- The strict rack was added before the plan was frozen, because untaught practice searches often solved Q16's rack.
- The joint-angle body was not run again. Its numbers are Q16's five searches per group, beside ours without a test. The knee robot was only checked by hand.
- The knee and fall figures are correlations across finished motions, not a test.
- `run.py` got one import line after the start, before any search had run. So it and `PLAN.md` no longer match `PREREG-SHA256SUMS.txt`; the plan says why.
- The machines stopped for three hours. Searches cut off then ran again from the same seeds.

**Next:** let the teacher's tips be checked before they are used: try each sentence on a few dozen episodes and drop it if falls rise.

**Again:** `python run.py --share DIR` (about 5 hours on 16 cores; it pauses for readings), `python analyse.py`, `film.py`. Raw logs are kept outside the repository.
