# Q09: can a mind repair senses the body can't read?

**Partial: stopped on request before the six old families were scored for 25 of the 40 repaired bodies.** Everything about the new families is complete.

**Result.** The target was missed. After one wake, 33 of 40 minds had their own variant back within 0.05 of no trouble. But the repair rarely covered every form they hadn't seen, and never for
telemetry that is unknown from the first message. For quaternions and silent units, one longer rule without a mind did as well as or better than the minds on every sealed form. The plan named
that as the reason to drop the idea for those two. A mind was worth its price for **missing senses**, where that rule fell short.

Gap to the same body on the same trials without trouble, averaged over minds (in brackets: minds within 0.05). Without any repair the gap is -0.41 to -0.52 on the woken variant and -0.29 to -0.37 on sealed ones.

| Family | Reader | Woken variant | Sealed 1 | Sealed 2 | Sealed 3 | Tokens per wake |
|---|---|---|---|---|---|---|
| missing_field | rule + mind | -0.007 (5/5) | -0.035 (3/5) | -0.214 (1/5) | -0.017 (4/5) | 233k |
| | hard-coded + mind | +0.008 (5/5) | -0.020 (3/5) | -0.430 (0/5) | +0.007 (4/5) | 142k |
| | rival, no mind | -0.061 | -0.087 | -0.402 | -0.164 | 0 |
| quaternion | rule + mind | +0.000 (5/5) | -0.001 (5/5) | -0.082 (3/5) | -0.029 (4/5) | 185k |
| | hard-coded + mind | -0.025 (4/5) | +0.000 (5/5) | -0.081 (3/5) | -0.203 (0/5) | 155k |
| | rival, no mind | -0.004 | -0.010 | +0.005 | -0.002 | 0 |
| silent_units | rule + mind | -0.030 (3/5) | -0.023 (4/5) | -0.042 (3/5) | -0.032 (4/5) | 239k |
| | hard-coded + mind | -0.022 (4/5) | -0.030 (3/5) | -0.041 (3/5) | -0.001 (5/5) | 208k |
| | rival, no mind | +0.010 | +0.000 | +0.006 | -0.001 | 0 |
| new_from_start | rule + mind | -0.082 (3/5) | -0.340 (0/5) | -0.502 (0/5) | -0.240 (0/5) | 167k |
| | hard-coded + mind | -0.104 (4/5) | -0.305 (0/5) | -0.502 (0/5) | -0.242 (0/5) | 134k |
| | rival, no mind | -0.187 | -0.350 | -0.503 | -0.242 | 0 |

**How tested.** 5 independent minds per row, 40 in all (Opus 5.6, medium effort), each given one failure, two logs and the body, never the world's code. Per body: 8 fresh trials of the woken
variant and 4 of each sealed one, on the same seeds as the run without trouble. Clean means: 0.523, 0.350, 0.504, 0.243. Four trials are few; read a single cell as good to about 0.05. The rival's rows
average its three open variants. [analyse.py](analyse.py) prints this table from [results/final.json](results/final.json).

**Wakes until it works**, by the bet (8 fresh trials, a different set from the table): 28 of 40 after one wake (hard-coded 16 of 20, rule 12 of 20), 6 more after two and 2 more after three. One missed
three times; three missed once and weren't woken again. Mean 183k tokens for a first wake, 178k for a later one, 9.5 million in all. Starting from the hard-coded reader was cheaper and won its own variant more often;
starting from the rule carried over better to unseen quaternion and missing forms.

**Old families** (4 trials each, 24 per body). 15 of 40 first repairs were scored: 13 lose at most 0.003 in every family; 2, both silent units on the rule, lose more than 0.02 on `weak_knee` and `shove`, up to 0.12 on average in the
worse one. The rival loses 0.129 on `imu_bias`, all of it in one of four trials, and is otherwise within 0.001. **Not scored: the other 25, and every later repair.**

**What a mind couldn't fix, and what it lacked**
- *New from the start.* The logs only show a limp robot, so units, joint order and left or right leave no trace. Two readers hung on an unseen form. The minds asked for a log in which the robot moves.
- *Two joint angles missing inside a renamed format* (sealed 2). Readers tried to pair every quantity, so a wrong number filled the gap. One of ten got within 0.05.
- *Checking its own work.* A mind could replay two logs but not walk. Misses were often one false alarm in a trial that wasn't logged.

**Caveats**
- I wrote the families, the sealed forms and the rival, and tuned the rival with the simulator on open variants. That flatters it.
- Mind, variant and log differ together: only three open variants per family, so five minds aren't five variants.
- I couldn't read the minds' tool calls. A watcher on the public clone saw no file opened, but two minds reported seeing other runs' command lines in a process list. They said they used nothing.
- My time limit cut off three first wakes. I scored the finished edits afterwards instead of the half-done ones. Two unattended wakes changed nothing. The third mind of run 9243f91f also changed the steering, so its later scores aren't about reading alone. Wakes lost to usage limits were restarted with fresh minds.
- Scoring is pinned to kit commit 94fafd4. The current kit fails a body that thinks over 120 s per trial. With several trials at once, 14 of these bodies went past 120 s of wall time at least once, so rescore them before reuse.

**Candidate.** [candidate/](candidate/) is one mind's quaternion repair on the rule, after one wake (run 6c5fb886). It is within 0.02 on its own and all sealed quaternion forms, and loses at most 0.001 on the old families. It fixes
quaternions only and isn't proposed as champion: its scores on other new families weren't measured.

**Next step.** (1) Score the missing old families: `score.py final STORE BODY VARIANT old`, about a minute per body. (2) Put the rival's quaternion and unit reading and the best missing-sense repair (run 7d724266) in one body, after
finding the rival's `imu_bias` fall on 20 fresh seeds. (3) For new formats at the start, let the body make small test moves and log them, then wake the mind. All repaired bodies are in [results/bodies](results/bodies).
