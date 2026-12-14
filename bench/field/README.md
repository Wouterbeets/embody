# Does the field improve adaptation?

Run from the repository root with Go, Python 3 and `self` on PATH.

```sh
go build -tags embody_field -o /tmp/embody-field .
python3 bench/field/compare.py --binary /tmp/embody-field --seeds 16 --out /tmp/field.json
python3 bench/field/compare.py --binary /tmp/embody-field --first-seed 17 --seeds 32 --out /tmp/fresh.json
python3 bench/field/compare.py --report bench/field/fresh.json
```

Each run starts with a fresh agent, four fixed resident reflexes, the mind disabled
and no persisted weights. The harness checks that every step emits a single
complete frame and that all arms get the same schedule for each seed.
[The pilot data](pilot.json) include the binary hash and per-seed counts in
100-tick blocks. Compare the `runs` values across builds.

The report pairs arms within each seed. Negative differences favor the first
arm. Intervals use the middle 95% of 10,000 bootstrap means, resampling whole
seed pairs with replacement (RNG seed 1). The intervals describe variation
across seeds in this simulator. They do not account for task selection or
multiple comparisons.

## Task

Two independent cues each occur with probability 0.23 per tick after the initial
empty tick. A missed bet on the left or back slot reveals the corresponding cue.
The right slot chooses between bracing and cruising. A shock follows the left
cue for ticks 0–399 and the back cue for ticks 400–799, with a one-tick delay
80% of the time and two ticks otherwise. Independently, 3% of labels flip.
The next observation reports cumulative successes. Each reflex always proposes
the same action. Only the choice between the two right reflexes can change.

The score is **3 × missed shocks + unnecessary braces**. Lower is better.
This cost ratio is an evaluation choice. The field receives ordinary bet
outcomes. No cue labels or numeric input/output modulation are supplied to it.

- **Off** uses ordinary arbitration.
- **Cut** adds local learning and exploration with communication disabled.
- **Open** enables communication with the same initial conditions and noise.
- **Evolve** also tries six mutations of one sender every eight ticks.
  Selection rewards prediction of next-tick neighborhood surprise.

Two references get a strong prior about the task. **Previous left** braces on
the previous left cue. **Adaptive** chooses between the two one-tick rules
using past weighted losses discounted by 0.95 per step, breaking ties left.
The harness scores both directly on the same schedule. Previous cues and shock
outcomes can be inferred from counter changes and the action just taken.
Neither rule sees the current shock or gets told when the source changes.

## Exploratory pilot, seeds 1–16

Means per run. The final two columns give loss within the indicated blocks.

| Arm | Misses | False alarms | Total loss | Ticks 0–99 | Ticks 400–499 |
|---|---:|---:|---:|---:|---:|
| Off | 192.8 | 11.1 | 589.50 | 74.6 | 76.9 |
| Cut | 191.2 | 14.0 | 587.56 | 73.3 | 77.1 |
| Open | 179.8 | 26.0 | 565.44 | 62.4 | 76.4 |
| Evolve | 179.1 | 26.9 | 564.25 | 62.5 | 77.5 |
| Previous left | 97.2 | 83.9 | 375.44 | 21.1 | 74.3 |
| Adaptive | 45.7 | 35.1 | 172.19 | 21.9 | 27.6 |

Open beat cut on 13 seeds and lost on three. Nearly half the mean 22.12-point
gain came in the first 100 ticks. Across 800 ticks it traded 11.4 fewer misses
for 12 more false alarms. **At equal costs the advantage disappears.**

Evolve beat open on six seeds, tied on four and lost on six. The mean gain
was 1.19 points. After the switch, neither field arm came close to the adaptive
rule. This pilot gives little evidence of faster recovery from evolution.
It does not establish that the agent was stuck in a local optimum.

These seeds were used during development. Repeating them checks reproducibility.

## Fresh seeds 17–48

[The second batch](fresh.json) used the same binary and settings, including
the switch at tick 400. Each loss column is a mean over 32 paired runs.

| Arm | Misses | False alarms | Total loss | Ticks 0–99 | Ticks 400–499 |
|---|---:|---:|---:|---:|---:|
| Off | 194.4 | 9.1 | 592.31 | 76.1 | 75.3 |
| Cut | 192.0 | 13.2 | 589.34 | 72.9 | 75.3 |
| Open | 180.3 | 28.4 | 569.38 | 60.1 | 75.4 |
| Evolve | 174.8 | 35.4 | 559.69 | 62.3 | 75.2 |
| Previous left | 97.3 | 82.7 | 374.66 | 19.8 | 76.2 |
| Adaptive | 45.5 | 34.6 | 171.19 | 20.2 | 29.0 |

Open beat cut on 28 seeds and lost on four. Mean paired loss fell by 19.97
points (95% bootstrap interval for the difference −27.56 to −13.16).
Giving misses and false alarms equal cost changes that difference to +3.47
(−1.38 to +8.75).

Evolve beat open on 17 seeds, tied on six and lost on nine. Mean loss fell
by 9.69 points (−20.28 to +0.22). With equal costs the difference was +1.44
(−4.41 to +8.56). Evolution looks more promising here than in the pilot,
but both intervals include zero.

The gains came before the switch. Over the last 400 ticks, mean losses
were 291.66 for cut, 292.19 for open and 292.06 for evolve. The task-aware
adaptive rule shows that the new cue is learnable. This version of the
field shows no clear recovery advantage. A stronger follow-up would vary the
switch time, compare at equal compute budgets and measure how quickly the
agent escapes a demonstrated suboptimal policy.
