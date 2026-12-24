# Plan for the final test (frozen; hashes in `FROZEN.txt`)

**Question.** With a handful of real tries, does correcting the simulator from its mismatches beat the obvious other uses of those tries, and how many does it need?

**Realities.** 12 fresh ones. Their seeds come from the operating system's random source after the code, the starting bodies and this plan are hashed.
Each has weak motors, late commands, a load, slippery floor, sticky and damped joints, plus two quirks the learner's simulator has no setting for: one of
the four met in development (torque lag, motors that weaken with heat, soft floor, backlash) and one never met there (torque droop at speed, sloping floor, wrong joint encoders, late senses).

**Methods.** All start from the same body, the result of 100 generations of practice in randomised worlds, and use the same trainer.

| Method | Real tries | Extra practice |
|---|---|---|
| untouched | 0 | none; the walking network as it was |
| randomised | 0 | none |
| randomised, longer | 0 | 32 generations in randomised worlds |
| calibrate | 3, 10, 30 | 8 generations after tries 1, 3, 10 and 30, in the corrected simulator |
| direct | 3, 10, 30 | none; changes the body on reality |
| pick | 3, 10, 30 | 8 bodies practised beforehand for 8 generations, each in another guessed world |
| ceiling | unlimited | 32 generations in the hidden reality itself |

The randomised worlds follow the same distribution as the hidden ones for everything the simulator has a setting for. That is generous to randomised practice, and to the first guess of `calibrate`.
A learner sees sensor logs only. It scores its tries by its own sensors.

**Exam.** 48 walks per body, the same 48 for all methods on one reality. Score: how well the walk follows its commands, 0 to 1; after a fall the rest of the walk is worth nothing. Falls are also counted, both in the exam and during learning.
The unit of the statistics is a reality, not a walk.

**Pass rule, at 10 real tries.** `calibrate` passes if, over the 12 realities, all of this holds against each of `randomised, longer`, `direct` and `pick` at 10 tries:
1. its mean score is at least 0.03 higher;
2. an exact one-sided sign-flip test on the 12 paired differences gives p < 0.05;
3. it falls no more often in the exam (at most 0.02 above).

Reported either way, without a pass mark: the same comparisons at 3 and 30 tries; the share of the gap from `randomised, longer` to `ceiling` that is closed; falls while learning;
how good the bets were (predicted against sensed score, before each batch); and the 20 corrected numbers against the truth.

`calibrate` corrects its simulator twice. First from 40 ms windows: restart from the sensed state, predict, compare. Then from whole tries: it doubts the fitted numbers, replays its tries in 48
nearby worlds, and practises in the 8 where they go as they really went. The second step was added in rehearsal, after windows alone kept promising safe walks that ended in falls.
`windows`, the version without it, runs after the main methods on the same realities as a comparison, without a pass mark and only if time allows.

**Fixed in advance.** One machine, one run per method and reality, no repeats. A crashed method is resumed from its last finished file; if it can't finish, that reality counts as a score of 0 for it. No reality is dropped.
If time forces a stop, only complete realities in the drawn order count, and the report says so.
