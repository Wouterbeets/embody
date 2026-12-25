# A few real tries, spent on correcting the simulator, beat every other use of them

**Passed.** On 12 hidden realities drawn after the plan was frozen, the G1 that corrected its simulator from its mismatches walked better than all three rivals at 10 real tries,
in every one of the 12. Three tries already gave most of it. Everything here is simulation: "reality" is a second simulator with hidden faults.

| Body | Real tries | Score | Exam walks with a fall |
|---|---:|---:|---:|
| untouched | 0 | 0.611 | 26% |
| practised in random worlds | 0 | 0.738 | 10% |
| the same for 32 generations longer | 0 | 0.725 | 11% |
| changed directly on reality | 3 / 10 / 30 | 0.739 / 0.738 / 0.736 | 10 / 8 / 9% |
| best of a library of 8, picked on reality | 3 / 10 / 30 | 0.726 / 0.733 / 0.742 | 9 / 7 / 9% |
| **simulator corrected from mismatches** | **3 / 10 / 30** | **0.786 / 0.796 / 0.806** | **5 / 6 / 3%** |
| ceiling: 32 generations of practice in reality itself (6,144 tries) | unlimited | 0.839 | 0% |

48 walks per body and reality. Each reality counts once in the statistics.

**The rule at 10 tries** (at least 0.03 better, p < 0.05, no more falls, against each rival):

| Against | Gain | se | p | Better in |
|---|---:|---:|---:|---:|
| random worlds, longer | +0.071 | 0.015 | 0.0002 | 12 of 12 |
| direct | +0.059 | 0.010 | 0.0002 | 12 of 12 |
| pick | +0.064 | 0.016 | 0.0002 | 12 of 12 |

Against the shorter random practice, which turned out a little better than the longer one, the gain is +0.058, also 12 of 12.

## How few tries?

Three close 54% of the gap between the longer random practice and the ceiling, 10 close 63%, 30 close 71%. The step from 3 to 30 is small next to the step from 0 to 3.
The tries after the third also bring more practice, so their own worth is smaller still.

## What it learned was how to act, not what was wrong

- **The corrected numbers are mostly not the true ones.** Their error, in units of the first guess's spread, went from 0.72 to 0.53 after one try and then up to 0.63. Delay and damping never improved.
  Reality had faults the simulator can't express, so its settings bent to imitate them. In rehearsal without such faults, 3 tries brought the error to about 0.15 on the one reality that was followed closely.
- **The predictions did become right.** The score it bet on before each batch missed by 0.11 at the first try, then 0.05, 0.03 and 0.02.
- **The mismatches have to come from the same reality** ([swap.py](swap.py), added after the result). Bodies calibrated on another of the 12 realities scored 0.700, against 0.795 for the right one, and lower in all 12.
  That is below random practice (0.738), so the gain isn't a general benefit of the extra practice. It also means that a body fitted to one robot should not be copied to another.

## Falls

- The final realities were gentler than the development ones: random practice alone hardly fell in 9 of 12. So the test says less about falls than about score.
- Nearly all remaining falls are in reality 9 (motors that weaken with heat, plus wrong joint encoders). Calibration cut them from 96% to 69% with 10 tries and 40% with 30, but it fell in 21 of its 30 tries there.
  The ceiling body falls in 2%, so a good walk existed and was not found.
- Falls while learning, mean per reality in 30 tries: calibrate 1.8, direct 2.4, pick 2.8.

## Changes made on the way, and limits

- In rehearsal, fitting 40 ms windows alone kept promising safe walks that ended in falls. The learner now also keeps only worlds in which its whole tries go as they went. On the two development realities where both versions ran, that took
  the score at 3 tries from 0.59 to 0.70 and from 0.53 to 0.73. The comparison planned for the 12 final realities (`windows`) was started and stopped, so this rests on two cases.
- The random worlds and the first guess use the true ranges of the faults that the simulator has settings for. A real robot offers no such list.
- The robot senses its own speed and height with little noise. A real G1 has to estimate them.
- One body, flat commands, 7 s tries, one run per method. `direct` and `pick` are simple versions, and only the step size of `direct` was tuned.
- The machine was interrupted once, in reality 5. That method was started again from its beginning, as planned, on the same processor type. The frozen files are unchanged ([FROZEN.txt](FROZEN.txt)).

**Files.** [runs/analysis.txt](runs/analysis.txt): all tables by reality. [runs/truth.txt](runs/truth.txt): what each reality hid. [runs/swap.txt](runs/swap.txt). `python analyse.py runs final` rebuilds the tables.
