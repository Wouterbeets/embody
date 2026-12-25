# Plan, written before any repair of this round was started

**Question.** Does one command that says what a patch broke make a chain of repairs safer, and how sure and how quick is it?

## The command

`loop.py regress TRACK BODY [--parent DIR]` plays the patch and its parent on the same trials, in every family of the track and in every fault listed in the body's or its parent's `cases.json`.
Each case is looked at after 3, 6, 12 and 24 trials:

- **broken**: the mean loss is at least 0.05 and at least 1.5 standard errors;
- **held**: one more trial that loses 0.5 would still leave the mean loss plus one standard error below 0.1;
- **not sure**: neither, after 24 trials.

A patch that changes nothing in a case therefore needs 6 trials. The rule was chosen from 48 by [rates.py](rates.py), which draws from the 336 real cells of Q25. The choice trades trials of clean patches (6, not 3) for fewer missed rare
disasters. It was made before the command played a single real trial.

**Tried on real patches.** The eight Q25 patches with the largest known harm and eight without any, on fresh trials. A disagreement is reported with both numbers.

## Does it help? Six chains

- **Body:** `rhythm`. Q25's harm was largest there (mean 0.067; 0.005 in `planner`), so a check has something to catch, and it plays twice as fast.
- **Faults** ([faults.py](faults.py), [faults.json](faults.json), sealed by this commit): `gritty_knee` (dry friction in one knee), `wind` (a steady push from one side), `side_load` (the trunk's weight moves to one side), `slow_leg` (one leg's commands come 8 ms late).
  Sizes were chosen on seeds 700 to 702 and 801 to 804 so that the untouched body loses clearly. None is an encoder.
- **Arms:** three chains `with` the command and three `without`, in pairs that share the order of faults and the first failing logs, played side by side.
  Orders: 1. knee, wind, load, leg. 2. load, leg, wind, knee. 3. leg, knee, load, wind.
- **Same budget:** 25 minutes and 240 trials per repair in both arms. The command's trials, the parent's too, count. So this asks whether the command helps an agent who could have played the same checks by hand.
- **Repairers:** fresh agents (Opus 5.6, medium), told nothing about the other arm.
- **Scoring:** seeds drawn after the last repair; 8 trials per cell; every entry against the entry before it, in every case that worked and every earlier fault. Nothing is scored while anyone practises.

**Measures.** *Harm*: per repair, the largest mean loss in any earlier case. *End*: the last body's mean over the four faults and over the six old cases. With three pairs no test can reach 0.05, so all of this is a lead.
**I drop the claim that it helps** if mean harm with the command isn't below mean harm without it, or if the ends are worse by more than 0.02.

## A long body

The `kitchen` champion (about 4,800 lines of Python in 16 files) as it is, against the same body cut into 60 files with contracts. [same_code.py](kitchen/same_code.py) shows that every function is the same code, apart from four that were split.
Repairs, scenes and scoring are fixed in a later section of this file, before they start, once it's known how long a trial takes here.

## Changes after the start

- Budget raised from 20 minutes and 160 trials to 25 and 240, for both arms, before any repairer was started.
- **Stopped early at the project owner's request.** Played: 5 of 16 old patches, 1 of 3 pairs of chains. Not played: the scoring of the chains on fresh seeds, pairs 2 and 3, and every kitchen repair.
