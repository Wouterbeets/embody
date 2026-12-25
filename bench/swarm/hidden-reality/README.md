# Hidden reality: how few real tries does a robot need?

**Result: passed.** Three to ten real tries beat every other use of them. See [REPORT.md](REPORT.md). The plan and pass rule are in [PLAN.md](PLAN.md), hashed in `FROZEN.txt` before the final realities were drawn.

**Second test, partial.** With only the senses a real G1 carries, the rule held on the 9 of 12 realities that were run before the work was stopped. See [real-senses/REPORT.md](real-senses/REPORT.md), which has the next step.

One simulator plays reality. It has hidden faults: weak motors, late commands, a load, slippery floor, sticky joints, and quirks that the
learner's simulator has no setting for. The learner has its own simulator, which is wrong, and may practise there as much as it likes. It gets 30 real tries at most.
After each batch it compares what it predicted with what it sensed, corrects its simulator, practises there, and spends the next tries.

The body is the 29-motor Unitree G1 with the walking network from `../loop/rounds/Q06-g1-tune-the-net`. One try is 1 s of standing and two walking commands of 3 s;
a fall ends it and the rest scores nothing. Methods may change 116 numbers: each joint's offset, output scale and two gains.

| File | What it does |
|---|---|
| `sim.c`, `sim.py` | the simulator, used on both sides with different numbers |
| `reality.py` | the hidden side, in its own process: hands out sensor logs and counts tries |
| `beliefs.py` | the 20 numbers the learner can set, and its first guess about them |
| `calibrate.py` | corrects those numbers from the mismatches |
| `train.py` | practice: one evolution strategy, the same for every method |
| `learn.py` | the ways to spend real tries: calibrate, change the body on reality directly, pick from a library |
| `rehearsal/` | logs on development realities, used to build the method |

**Seen in rehearsal** (development reality 8, one run, 48 walks per score, so only a hint): the untouched body scored 0.29 with half its walks ending in a fall
(20 walks, before the heat quirk was softened; this reality has none).
After 20 generations of practice in randomised worlds, without a real try: 0.685. After calibrating on 3, 10 and 30 real tries: 0.825, 0.819, 0.846, without a fall.
Calibration got 16 or more extra generations of practice, so this does not yet show what the real tries were worth.
