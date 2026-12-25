# With only a real G1's senses, a few tries still pay off (partial: 9 of 12 realities)

**Partial result.** The test was stopped early because the whole project was wrapped up, not because of what it showed. The first 9 realities, in drawn order, are complete. The last 3 were never started.
On those 9 the pass rule holds, but the planned test was 12, so this is not a final verdict.

The robot no longer senses its speed, height or foot load. It estimates them from joint encoders, gyro, attitude and accelerometer ([PLAN.md](PLAN.md)). All of it is simulation.

| Body | Real tries | Score | Exam walks with a fall |
|---|---:|---:|---:|
| untouched | 0 | 0.391 | 46% |
| practised in random worlds | 0 | 0.626 | 12% |
| the same for 32 generations longer | 0 | 0.631 | 14% |
| changed directly on reality | 3 / 10 / 30 | 0.634 / 0.626 / 0.639 | 7 / 9 / 10% |
| best of a library of 8 | 3 / 10 / 30 | 0.626 / 0.622 / 0.669 | 10 / 9 / 3% |
| **simulator corrected from mismatches** | **3 / 10 / 30** | **0.749 / 0.756 / 0.750** | **1 / 0 / 1%** |
| ceiling: 32 generations of practice in reality itself | unlimited | 0.813 | 0% |

| At 10 tries, against | Gain | se | p | Better in |
|---|---:|---:|---:|---:|
| random worlds, longer | +0.125 | 0.054 | 0.014 | 7 of 9 |
| direct | +0.130 | 0.046 | 0.010 | 7 of 9 |
| pick | +0.134 | 0.052 | 0.006 | 8 of 9 |

- **Three tries are enough.** They close 65% of the gap from the longer random practice to the ceiling; 10 close 69% and 30 close 66%, so more tries added nothing measurable.
- **It isn't a sure win.** At 10 tries it scored 0.03 below plain random practice in two realities (1 and 9). Both have wrong joint encoders, which also spoil the robot's estimate of its own speed.
  In the third reality with that fault (7) it gained 0.22. Two cases are a lead, not a finding.
- **The gain is uneven.** Most of it comes from three realities (4, 7 and 8) where random practice scored below 0.5.
- **It fell less while learning:** 0.3 falls per reality in 30 tries, against 3.2 for direct and 2.2 for pick.
- **Its first prediction was far off, then good:** the mean miss was 0.26 before the first try, then 0.07, 0.06 and 0.03.

The scores are not comparable with the [first test](../REPORT.md) line by line: the 9 realities here are other ones, and the starting bodies were practised again.

**Next step.** Run the last 3 realities, on one machine: `for s in $(tail -3 SEEDS.txt); do python experiment.py final $s runs none,pick,direct,calibrate,ceiling; done`, about 20 minutes each on 4 cores. Then `python analyse.py runs final` and `python swap.py runs`.
After that: let the learner fit joint encoder errors, the fault it handled worst, and test that on new realities.

**Other limits** are those of the first report: known fault ranges, flat commands, one run per method, simple rivals. The sensor errors are guesses, not measured on a G1.

**Files.** [runs/analysis.txt](runs/analysis.txt): every reality, sorted by seed as text and not in drawn order. [runs/](runs/): all results and bodies. [FROZEN.txt](FROZEN.txt): hashes, still valid. [rehearsal/](rehearsal/): development logs.
