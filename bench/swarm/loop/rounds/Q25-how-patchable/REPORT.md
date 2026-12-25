# Q25: how patchable is a body?

**Cutting the walker into small parts did not make it easier to repair.** Fresh agents with 15 minutes brought back 79% of the lost score in the one-piece planner and 75% in the same planner cut into ten parts with contracts.
Repair minus harm was 0.364 against 0.338: a difference of -0.026 (exact p 0.42, 95% interval about -0.08 to +0.03). By the rule set beforehand, the idea is dropped. Patches of the small-part body touched 7.5 files instead of 2.2 and changed 112 lines instead of 66.

12 repairs per body: 4 faults x 3 agents (Opus 5.6, medium), 20 practice trials each. Scored on 12 fresh trials of the fault and 5 of each case that worked ([every number](results/table.md), [leads](results/more.md), [diffs](patches/)).

| Body | Before any fault | With the fault | Share back: encoder / hot motor / battery / foot | All | Harm (mean, worst) | Repair minus harm |
|---|---:|---:|---|---:|---|---:|
| `planner`, one piece | 0.963 | 0.492 | 99 / 68 / 78 / 70% | 79% | 0.005, 0.053 | **0.364** |
| `parts`, same behaviour | 0.963 | 0.491 | 100 / 67 / 83 / 52% | 75% | 0.022, 0.094 | **0.338** |
| `rhythm`, evolved | 0.970 | 0.504 | 100 / 57 / 39 / 38% | 58% | 0.067, 0.568 | **0.175** |

Repairs took 3 to 15 minutes (mean 7) and about 143,000 tokens each, much the same for all three bodies.

## What it says (leads, no rule was set for these)

- **What the body knows mattered more than how it is cut.** The planner, which holds a model of masses and torques, was repaired better than the rhythm, though both start at 0.96 to 0.97 and fall to 0.5 (net +0.19, p 0.006; +0.17 or more without any one fault).
  Its repairers compared torque asked with torque seen and gave the solver one new limit. The rhythm's had to guess at unnamed numbers. When one guessed right, it won the whole test: 0.93 on the bald foot. The other two got 0.36.
- **The small parts broke a little more**, 0.016 on the worst case (p 0.02, one of eleven comparisons, so weak).
- **A fourth patch did not cost more than the first.** One agent, four faults in a row, two chains per body: 5.2 minutes and 70 lines for the fourth, 3.7 and 77 for the first. Against fresh repairers on the same fault, net was +0.03, 0.00, -0.03, -0.02 for places 1 to 4.
- **But one fourth patch undid the third.** The new slip detector took a sagging battery for a bald foot in 11 of 12 trials and switched the battery repair off: 0.85 became 0.57. Its author had checked the battery with one trial, and that one scored 0.86.
- **The largest harm came from a case nobody played.** The `rhythm` patch that lost 0.57 under a tilted sensor was never tried there.
- **The encoder tells nothing about a body**: all nine repairs were complete. The bald foot separates them best.

## What failed, and limits

- "Small parts" includes names, comments and a log of broken promises. The test can't separate them. The parts were cut by us, and the one-piece body is only 287 lines; a body ten times larger may answer differently.
- Repairers of one cell differ by 0.17 on average, mostly on the foot. A gain below about 0.05 for small parts would have been missed.
- Harm is the worst of six means of five trials, so it is a little too high for every body alike.
- Practice was slow in wave 2 (battery and foot), because scoring ran beside it. It hit all bodies alike. Two groups of agents were cut off and replaced unscored. Details are in [PLAN.md](PLAN.md).
- The track's `ice` case does nothing, so it was left out.

## Best patched body

[candidate/](candidate/) is `parts` after all four repairs: 0.96, 0.79, 0.89 and 0.83 on the four faults (untouched: 0.49 on average) and 0.941 on the cases that worked (0.948). It was the best of four chains on the same trials, so expect slightly less.
The one-piece chain in the same order is nearly equal (0.858 against 0.867). It has faced version 3 only, not the late senses of version 4.

## For the board

`patchability.py board` prints one line per body. I propose three figures beside each champion's score: **share back, worst harm, score before the fault**. Not one net figure, because net rewards a body that had more to lose.
Drop the encoder and add a harder sealed fault in its place. A figure from 12 repairs costs about 1.7 million tokens and half an hour of scoring on four cores, and is good to about 0.05. So measure it when a champion changes, and don't let it decide an exam.
The faults are public now. Whoever tunes a body for the board needs new ones.

**Next agent, first:** give the loop one regression command that plays every earlier case, at least five trials each, after every patch. It would have caught both large harms. What breaks: practice budgets, since 10 cases x 5 is 50 trials.
In `candidate/`, the detectors in `reflexes/grip.py` and `reflexes/motors.py` are what to touch with care: each must stay silent during the other's fault. `check.py` there reports one undeclared value (`lean`, written by `motors.py`), which has no effect on the walk.

**Again:** `repair.py` hands out bodies and meters the agents; then `patchability.py draw`, `play`, `table`, `more`, `board`. Raw logs are kept outside the repository.
