# Q10 report: regrowing the G1's controller from notes

**Regrown bodies did as well as patched ones, and all 16 beat the champion they came from.** The best body gains +0.050 over that champion on 60 trials drawn after it was picked, and +0.028 over the champion that took its place
meanwhile (Q06's tuned network). Nothing was frozen and no exam was spent.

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

## The hand-in

[candidate/](candidate/) is the highest of the 16, from the `code` arm. Being picked as the best flatters a score, so it was replayed on 60 new trials:

| 60 new trials | plain | push | payload | slippery | weak leg | mean | falls |
|---|---:|---:|---:|---:|---:|---:|---:|
| first champion | 0.911 | 0.893 | 0.926 | 0.853 | 0.909 | 0.898 | 5 |
| Q05's candidate | 0.913 | 0.901 | 0.927 | 0.851 | 0.901 | 0.899 | 3 |
| first champion + waist damping only | 0.934 | 0.906 | 0.943 | 0.902 | 0.930 | 0.923 | 5 |
| present champion (Q06's network) | 0.928 | 0.910 | 0.939 | 0.899 | 0.928 | 0.921 | 5 |
| best body grown from notes alone | 0.945 | 0.935 | 0.957 | 0.940 | 0.939 | 0.943 | 3 |
| **candidate** | 0.949 | 0.935 | 0.968 | 0.931 | 0.960 | **0.948** | 4 |
| candidate with Q06's network | 0.952 | 0.936 | 0.969 | 0.931 | 0.966 | **0.951** | 6 |

Candidate minus present champion: **+0.028**, standard error 0.003, better in every family. Swapping in Q06's network adds +0.002 ± 0.003, so the two gains hardly add up. All falls but two came before commands start.

**What it does.** Get-up network, then walking network, as before. New: the waist damps the pelvis' yaw wobble at 500 Hz, the command and the ankles correct the measured speed, the gait clock runs a little faster, and after its feet have slid it changes
speed gently. **Half the gain is the waist alone:** one line added to the first champion gives +0.025 ± 0.003. All 16 bodies found it, in every arm.

## What the notes left out, and what they got wrong

This is the useful list. [notes-given.md](notes-given.md) is what the growers read, [notes.md](notes.md) the corrected version.

1. **Yaw wobble.** No card had split the steady error into forward, sideways and turn. Every grower did it from the logs and found the largest loss.
2. **A ban that was too wide.** Three failed settings became "every outer loop made things worse". Bodies with the notes shied away from speed feedback and scored 0.933 against 0.939 on plain, push and weak leg (p 0.08).
3. **Ice needs its own rules.** Remember a slide, then brake and reverse gently.
4. **What the notes were worth:** turning over and pushing harder when stuck. No body without notes or code had it, and three of those four lay on the floor for a whole payload trial. Notes also gave +0.017 on ice (p 0.03) and no fall after 7 s in 480 trials, against 11 without.

Points 2 and 4 compare arms after the scores were known, so read their p-values as leads.

## Other findings

- **Q05's gain did not hold:** -0.003 against the first champion on these 120 trials, though it falls less (4 against 11). Its early handover can bounce straight back; the notes' warning about that was put to use by all eight bodies that read it.
- **The timetable can be learned.** Three bodies time their steps to the change of command every 3 s. The candidate doesn't use that. Drawing the times at random would close it.
- **The score looks only at the pelvis,** and the gyro has no noise. The torso takes up the wobble unpunished, so check the waist gain on a noisy gyro before a real robot, and with a head camera in mind.

## How far to trust the comparison

- **All growers were cut off after 20 minutes** when the account's usage limit ran out. A fresh grower finished each body from its files and trial records, so every body is the work of two minds. All arms were hit at the same moment. All used
  their 60 trials; none needed the 60 minutes.
- **Leaks: none found.** For the first 20 minutes, a reader checked the growers' 207 tool calls, 139 of them by pattern search. After that every file opened outside the growers' folders was logged: none was theirs. 13 growers listed a parent folder and saw names only;
  two reused the same scratch file name, 44 s apart at the closest. No body had to be left out, so there is no second table.
- The notes were written by an editor who had read the champion's code. The interface description, given to all arms, says exactly how the networks are fed. That is much of the champion's knowledge, so `none` is not a start from zero.

## Next

1. Examine the candidate, with or without Q06's network, against the present champion.
2. Search the candidate's dozen gains the way Q06 searched the network: they were set by hand on a few seeds.
3. The first half second after a large change of command and getting up on ice are what is left.

**Files.** [PLAN.md](PLAN.md), [PROMPT.md](PROMPT.md), [INTERFACE.md](INTERFACE.md), [CONTINUE.md](CONTINUE.md); [tools/](tools/) grows, meters, scores and analyses; [results/](results/) has every trial.
