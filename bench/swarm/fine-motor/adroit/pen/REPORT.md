# Adroit pen

150 fresh seeds per row, 4000000 to 4000149, because the first body had already been looked at on the usual ones. Body frozen first.
"Any" is the environment's own success, "held" more than 20 of 200 steps in the goal, "end" in the goal at the last step.

| eyes | start | any | held | end | dropped |
|---|---|---:|---:|---:|---:|
| exact | standard | 100.0 | 100.0 | 100.0 | 0 |
| exact | 2 mm and 2 deg off | 100.0 | 100.0 | 100.0 | 0 |
| camera | standard | 99.3 | 98.7 | 98.0 | 0 |
| camera | 2 mm and 2 deg off | 100.0 | 100.0 | 100.0 | 0 |

Offsets are the spread per axis. Motor noise of 0.05 gives the same picture (`steady.json`, made by `steady.py`). Touch on or off is identical, because the body
does not read it. Median first success: 0.3 s. Best published without demonstrations: reaches 90 (DAPG paper, reinforcement learning from scratch, from state).

**The first body was a memory, not a skill.** It also scored 100.0, by playing practised moves back from the one start the benchmark
has. On the same new seeds, exact eyes:

| start | any: first / now | end: first / now | dropped: first / now |
|---|---:|---:|---:|
| standard | 100.0 / 100.0 | 75.3 / 100.0 | 10.0 / 0 |
| 0.5 mm and 0.5 deg off | 78.7 / 100.0 | 26.7 / 100.0 | 30.7 / 0 |
| 2 mm and 2 deg off | 50.7 / 100.0 | 9.3 / 100.0 | 52.7 / 0 |
| standard, motor noise 0.05 | 53.3 / 100.0 | 5.3 / 100.0 | 68.7 / 0 |

The benchmark's score cannot tell the two apart.

**How the new one learned.** `train.py`: reinforcement learning (PPO) from scratch, no demonstrations and no benchmark seed, 35 million steps in
about 95 minutes on 4 cores. The mind chose what to see, what to pay for and what to disturb. The fingers' reflex is a trained network, not written by hand.
Half the pupils see the late, blurred camera, starts are shifted, motors are noisy, some start from another hand's present grip, and letting go ends the pay.

**What mattered** (150 development seeds, camera, shifted start, share in the goal at the end):
all of it 100, without knowing the picture's age 98.7, without the second way to bet (aim past the goal) 100, so that one is not earning its place.
With the pen seen only at the start 15.3: watching it is the skill.

**Where it breaks** (development, exact eyes, end): start 5 mm and 5 deg off 80, 5 mm and 10 deg off 69. Motor noise of 0.2 still 97.
Pen weight, size and friction never varied, so nothing here says it can turn another pen.

**History.** 01 and 02 pick and play remembered moves (made by `history/practice.py`). 03 is 02 as first confirmed, with its scores (`history/03-*`).
