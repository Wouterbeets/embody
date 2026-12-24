# Q10 report: regrowing the G1's controller from notes

**Regrown bodies did as well as patched ones on average, and all 16 beat the champion they came from. The body to keep was grown from the notes alone.** On 120 trials drawn after it was picked out it scores 0.933. The first champion
scores 0.875 there, and the present one (Q06's tuned network, promoted meanwhile) 0.909. Nothing was frozen and no exam was spent.

| Arm, 4 bodies each | Got | Mean of 60 fresh trials | Lowest to highest | Payload | Slippery | Falls per trial |
|---|---|---:|---:|---:|---:|---:|
| `notes`: regrown | notes, networks | **0.937** | 0.934 to 0.940 | 0.940 | 0.937 | 0.07 |
| `code`: patched | champion's code | **0.934** | 0.922 to 0.945 | 0.939 | 0.910 | 0.15 |
| `both`: patched | code and notes | **0.933** | 0.926 to 0.937 | 0.945 | 0.931 | 0.05 |
| `none` | networks only | **0.919** | 0.905 to 0.936 | 0.856 | 0.924 | 0.10 |
| first champion, Q05's candidate | | 0.896, 0.890 | | 0.921, 0.901 | 0.876, 0.880 | 0.10, 0.02 |

- **Regrown against patched, same notes: +0.004**, standard error 0.003 over bodies, permutation p 0.14. The planned reasons to drop regrowing did not occur.
- Regrown against patched without notes: +0.003 ± 0.006. Notes against no notes: +0.009 ± 0.005, p 0.11. Notes alone against nothing: +0.018 ± 0.007, p 0.06.
- Four bodies per arm can't show differences under about 0.01. Every body is listed in [results/score.md](results/score.md); none crashed.
- **Patching did keep an old habit.** All four `code` bodies kept the champion's slow handover, which waits for a calm stand that ice may never give. The first 60 trials hardly showed it.

## The hand-in

[candidate/](candidate/) is the best body of the `notes` arm. The top body of the 60 trials came from the `code` arm and is in [candidate-patched/](candidate-patched/). Both, chosen after the first 60 trials, then played 120 new ones, 24 per family:

| 120 new trials | plain | push | payload | slippery | weak leg | mean | falls | after 7 s | trials under 0.7 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| first champion | 0.909 | 0.885 | 0.906 | 0.759 | 0.913 | 0.875 | 33 | 16 | 6 |
| present champion | 0.925 | 0.904 | 0.923 | 0.861 | 0.931 | 0.909 | 22 | 5 | 2 |
| candidate-patched | 0.946 | 0.924 | 0.953 | 0.844 | 0.960 | 0.926 | 29 | 11 | 2 |
| **candidate** | 0.942 | 0.926 | 0.941 | 0.912 | 0.945 | **0.933** | 12 | 2 | 1 |

Candidate minus present champion: **+0.024**, standard error 0.003, better in every family. It stands up 0.2 s later on average and uses 0.002 more effort; both are inside the track's limits.

**The plan named the other body, and one trial changed that.** The plan was to hand in the top body of the 60 trials. It led the first 60 of these new trials too (0.948 against 0.943). A test run of the scoring script then hit an icy trial where it hopped and fell for 15 s and scored 0.34.
I drew no conclusion from that one trial and played all four bodies on the full set of 60 it belonged to. There the patched body got 0.757 on ice and the regrown one 0.883. The difference between the two over the 120 trials is +0.008 ± 0.008, so the choice rests on the ice trials and their known cause more than on the mean.

**What it does.** Early handover with the body's speed carried over, as the notes say, but with a wide gap: given at 0.83 upright, taken back below 0.50. Mirrored retry, harder push when stuck and faster steps on ice come from the notes too. New: the waist damps the pelvis' yaw wobble at 500 Hz,
the ankles correct the measured speed, and it steps on the spot from 6.2 s so that the first command finds its feet moving.

**Half of the gain is the waist alone.** One line added to the first champion gives +0.025 ± 0.003 (60 trials, [results/replay.md](results/replay.md)), about as much as Q06's search over the network. All 16 bodies found it, in every arm. Q06's network inside the patched body adds only +0.002 ± 0.003, so the two gains hardly add up.

## What the notes left out, and what they got wrong

This is the useful list. [notes-given.md](notes-given.md) is what the growers read, [notes.md](notes.md) the corrected version.

1. **Yaw wobble.** No card had split the steady error into forward, sideways and turn. Every grower did it from the logs and found the largest loss.
2. **A ban that was too wide.** Three failed settings became "every outer loop made things worse". Bodies with the notes shied away from speed feedback and scored 0.933 against 0.939 on plain, push and weak leg (p 0.08).
3. **Ice needs its own rules.** Remember a slide, then brake and reverse gently.
4. **What the notes were worth:** turning over and pushing harder when stuck. No body without notes or code had it, and three of those four lay on the floor for a whole payload trial. Notes also gave +0.017 on ice (p 0.03) and no fall after 7 s in 480 trials, against 11 without.

Points 2 and 4 compare arms after the scores were known, so read their p-values as leads.

## Other findings

- **Q05's gain did not hold:** -0.003 ± 0.005 against the first champion on 120 fresh trials (the 60 of the first table and 60 of the second), though it falls less (4 against 11). Its early handover can bounce straight back; the notes' warning about that was put to use by all eight bodies that read it.
- **The timetable can be learned.** Three bodies time their steps to the change of command every 3 s. The candidate only knows that commands start at 7 s. Drawing the times at random would close it.
- **The score looks only at the pelvis,** and the gyro has no noise. The torso takes up the wobble unpunished, so check the waist gain on a noisy gyro before a real robot, and with a head camera in mind.

## How far to trust the comparison

- **All growers were cut off after 20 minutes** when the account's usage limit ran out. A fresh grower finished each body from its files and trial records, so every body is the work of two minds. All arms were hit at the same moment. All used
  their 60 trials; none needed the 60 minutes.
- **Leaks: none found.** For the first 20 minutes, a reader checked the growers' 207 tool calls, 139 of them by pattern search. After that every file opened outside the growers' folders was logged: none was theirs. 13 growers listed a parent folder and saw names only;
  two reused the same scratch file name, 44 s apart at the closest. No body had to be left out, so there is no second table.
- The notes were written by an editor who had read the champion's code. The interface description, given to all arms, says exactly how the networks are fed. That is much of the champion's knowledge, so `none` is not a start from zero.

## Next

1. Examine the candidate against the present champion.
2. Merge: the patched body follows better on dry floor and under a payload, the regrown one gets up and walks better on ice. The patched one's speed loop is the first thing to move over.
3. Search the candidate's dozen gains the way Q06 searched the network: they were set by hand on a few seeds.
4. **60 trials are too few to choose a body.** One bad seed in five on ice moves a family by 0.1. Compare on at least 120.

**Files.** [PLAN.md](PLAN.md), [PROMPT.md](PROMPT.md), [INTERFACE.md](INTERFACE.md), [CONTINUE.md](CONTINUE.md); [tools/](tools/) grows, meters, scores and analyses; [results/](results/) has every trial.
