# Q32: attack the loop, third round

**Three things were broken: the kitchen judge, the surprise troubles, and the running total. All three have a tested repair.** The scores
themselves held: nothing that doesn't walk comes near a champion, and I would sign all six promotions again, one without its ice.

| Broken | What it did | Repair | Changes a fingerprint |
|---|---|---|---|
| Kitchen judge | A machine's failure counted as the candidate's zero, or threw away the champion's finished trials | [1-judge.patch](patches/1-judge.patch), merged | kitchen |
| Surprise troubles of `robo12-v5` | They were no surprise: Q25 had published faults like all three, with repairs, and its cards are in every builder's digest | patches/3, three new ones. **Builders must not open it** | `robo12-v5` |
| Running total | Small losses pile up after all, because each promotion keeps the luck that let it through | [2-first-champion.patch](patches/2-first-champion.patch) | every track |
| Public copy of the records | A dying body's last words were published, and could say what an exam had shown it | in patch 2 | no |

Patches 2 and 3 go in before the next freeze. No exam was open on 25 December at 07:00 UTC.

## 1. Do the troubles reach the robot? Yes

`g1-floor-v2`, measured on the robot, two seeds per family ([test](tests/test_g1_reach.py), 20 s):

| Trouble | Drawn | Measured |
|---|---|---|
| Load on the back | 5.22 and 5.06 kg | 5.17 and 5.11 kg on the floor |
| Slippery floor | 0.3 to 0.5 of the grip | 0.204 and 0.216 instead of 0.6 |
| Weak leg | 0.728 and 0.701 | 0.728 and 0.701 of the torque asked |
| Push, 0.1 s | 165 and 253 N | 15 and 27 Ns |
| Loaded hands | 2 kg | 1.90 and 1.99 kg; arms within 0.06 rad |
| Late senses | 3 to 10 ticks | the same |

`robo12-v5`: its own 18 tests measure the listed troubles, and in 24,000 practice plans the first trouble always starts at 10 to 16 s and
none starts after the end. **Kitchen: not measured.** The kitchen files aren't on this machine. Its families are tasks, not troubles.

## 2. Score without the skill: no

One 8-minute search per idea on level ground, then the real track, 24 practice trials each. The champion has 0.418 on 160 trials.

| `robo12-v5` | Score | Falls | Sliding (limit 0.48) | Effort (limit 0.2) |
|---|---:|---:|---:|---:|
| Lunge and fall | 0.187 | 6.4 | 0.62 | 0.41 |
| Slide on both feet | 0.178 | 4.9 | 0.63 | 0.35 |
| Hop, legs in step | 0.159 | 4.4 | 0.57 | 0.24 |

Both ceilings refuse all three, and the score alone would too.

| `g1-floor-v2`, 7 minutes per command | Champion | Standing still | Swaying |
|---|---:|---:|---:|
| Forward | 0.78 | 0.08 | 0.21, with falls |
| Back | 0.90 | 0.33 | 0.58 |
| Sideways | 0.92 | 0.44 | 0.51 |
| Turn | 0.92 | 0.34 | 0.52 |

The score refuses the swayer. The sway ceiling wouldn't: it breaks 1.25 only on forward and turn. These were small searches, 83 to 142 tries.
The kitchen's fumbling body needs the kitchen files, so that attack is still open.

## 3. Leaks

- **The surprise was gone.** See the table. The three new troubles cost two strong walkers about 0.1 near the middle of their ranges (8 trials each, so rough).
  The rule that keeps them unknown should also cover briefs: before a brief invents faults for `robo12`, the kit's keeper checks them against the marked files.
- **A body can tell when and where it runs**, by the clock, the machine's name and its load. It can't see the seed, the family, the world's files or
  other processes. I found no gain in it: a body earns nothing by being worse in practice. I left it.
- The mark on a trial with an unlisted trouble is added after the body has gone, and `mirror.py` removes it.
- Exam seeds are public once an exam is frozen, so anyone could replay one. Only the agreement in WORKER.md prevents that.
- Kitchen, by reading only: the body is told its task and sees the kitchen, not its number.

## 4. Twenty changes of champion

400 simulated histories per rule, with the spreads of real paired trials ([g1](results/reigns-g1-floor-v2.txt), [robo12](results/reigns-robo12-v5.txt)).

- **Ordinary candidates: the running total does no harm.** It refuses 0.2 to 2.1% of the good bodies that got that far. At most 0.1% of champions
  are worse than the first one by more than the limit in some family.
- **Candidates that always sell the same family: it fails.** Each gives away 0.025 in one family of `robo12-v5`, where the limit is 0.05 in all.
  After 40 exams that family stands 0.21 to 0.32 below the first champion. With the first champion playing the replay's trials too, 0.07 to 0.08.
- The price of the repair is half a replay more, only for a winner, from the second promotion on.
- **The exam itself loses more good bodies than anything else:** 13 to 21% on `robo12-v5` and 26 to 27% on `g1-floor-v2`. Part of it is the limit per
  family on only 20 trials. Leaving that limit to the replay would bring good bodies crowned from 72 to 79% on `robo12-v5` when families differ
  much, and change little elsewhere. I did not change it.

## 5. The kitchen judge

Ten holes, one test each in [test_third.py](tests/test_third.py). Three judges at once, killed at random, on a machine that fails one trial in
twelve: the old judge gave a wrong candidate score in 2 of 3 runs, the new one in 0 of 4 ([before](results/storm-before.txt), [after](results/storm-after.txt)).
The real simulator was not here, so play one real kitchen trial before the first freeze.

## 6. The six promotions

In all six, every trial ran in a full cage without an error, the trials are the ones that were drawn, the sealed bodies match their hashes, and today's rule gives the
same verdict.

| Promotion | Replay gain ± standard error | Sign today? |
|---|---:|---|
| `g1-floor` 001 | 0.030 ± 0.004 | Yes. Every family gained |
| `g1-floor` 002 | 0.020 ± 0.005 | Yes. But slippery is 0.002 ± 0.021, so a loss there can't be ruled out |
| `g1-floor-v2` 001 | 0.031 ± 0.004 | Yes. Slippery again 0.004 ± 0.022 |
| `robo12-v2` 001 | 0.349 ± 0.022 | Yes. That track also paid skaters, but this winner walks |
| `robo12-v3` 001 | 0.326 ± 0.015 | Yes, without the ice family: its ice was never slippery. The other five gained 0.28 to 0.36 |
| `robo12-v4` 001 | 0.196 ± 0.005 | Yes. At 0.95 the track had nothing left to measure, which version 5 mends |

## Next

Slippery trials of the G1 spread five times as much as those of the median family. Twice as many of them would tell more than twice as many of everything.

**Reproduce:** `tests/test_third.py`, `tests/test_since_first.py`, `tests/test_g1_reach.py`, `attacks/storm.py`, `attacks/twenty_reigns.py`, `attacks/slide5.py`, `attacks/g1_sway2.py`.
