# Results of the new body, 25 December 2026

Work was stopped on request at 08:45 UTC. Finished results come first, then what was cut off or never run.

**In one line:** a body regrown from notes alone, with better sensors, learned all eight kitchen tasks in 21 hours without a GPU, and held all eight in one visit in 7 of 12 practice kitchens (version 11). **It has not been compared with the previous body**: the ten held-out kitchens were never opened by it.

## How it was tested

Scoring runner of the kitchen bench, with extra senses added (`kitchen/visit_senses.py`), seed 777, eight tasks in the official order. The robot starts on the floor for every task, and a task counts when it holds for 500 ticks. A missed task blocks all later ones. The body used its own trained eye, touch, lidar and wrist cameras, and read its own position from the simulator, as the previous body did. **Each visit was capped at 300 simulated seconds; the official limit is 900.** One visit per kitchen. Every kitchen below was free for practice, and most were used to tune one skill or more, so these are not fresh scores.

## Version 11, all visits that ran to their end

Seconds for each task. A dash was never reached.

| Kitchen | Held | Drawer open | closed | Faucet | Coffee | Microwave door | button | Cabinet | Counter to sink | Total | Falls |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | **8** | 13.0 | 10.8 | 43.2 | 10.8 | 19.3 | 8.7 | 42.4 | 65.3 | 213 | 0 |
| 4 | **8** | 20.2 | 10.2 | 10.6 | 12.3 | 19.1 | 13.1 | 19.5 | 22.6 | 128 | 0 |
| 5 | **8** | 12.2 | 10.8 | 11.6 | 11.7 | 20.2 | 16.9 | 41.5 | 15.2 | 140 | 0 |
| 8 | **8** | 13.3 | 9.8 | 136.2 | 10.6 | 41.1 | 10.4 | 42.2 | 16.5 | 280 | 1 |
| 10 | **8** | 12.3 | 9.8 | 13.4 | 116.7 | 23.1 | 30.6 | 42.5 | 48.8 | 297 | 0 |
| 11 | **8** | 12.3 | 10.2 | 12.0 | 74.4 | 39.3 | 9.9 | 42.2 | 17.1 | 218 | 1 |
| 46 | **8** | 13.7 | 10.1 | 16.6 | 10.5 | 20.2 | 12.2 | 18.5 | 16.3 | 118 | 0 |
| 16 | 6 | 20.5 | 10.4 | 11.2 | 10.5 | 225.1 | 9.8 | missed | – | 300 | 1 |
| 28 | 6 | 20.2 | 12.3 | 28.5 | 13.4 | 45.5 | 8.0 | missed | – | 300 | 0 |
| 31 | 6 | 12.4 | 11.5 | 12.1 | 12.4 | 20.0 | 8.0 | missed | – | 300 | 3 |
| 49 | 6 | 13.6 | 9.5 | 12.8 | 17.1 | 19.7 | 10.0 | missed | – | 300 | 0 |
| 19 | 4 | 13.7 | 10.3 | 10.8 | 10.5 | missed | – | – | – | 300 | 17 |

**84 of 96 tasks; all eight in 7 of 12 kitchens; 23 falls, 17 of them at one microwave door.** The first four tasks held in all twelve. What stopped the other five: the cabinet four times, the microwave door once. Kitchen 16 had only 12 s left for its cabinet.

## Version 12 (in `body/`): version 11 with a new microwave door

Finished: kitchen 43 held all eight in 126 s (no falls), kitchen 9 held all eight in 217 s (one fall). Bench on the plain floor 49 of 49.

**Cut off, neither pass nor miss:** 38 (6 held at 190 s, at the cabinet since 97 s), 50 (5 held at 150 s, two misses at the microwave button), 13 (3 held at 91 s), 7 (2 held at 30 s), 14 (1 held at 30 s). **Never run:** 20, 22, 26, 37, 40, 52.

## Earlier versions, all eight tasks

Kitchen 1 held all eight twice (134.6 and 148 s, no falls), 3 once (180.5 s, one fall), 32 once (156.6 s, no falls, after an earlier version had stopped at six). 34 held four and was stopped at about 130 s after two falls at the microwave door. 25 and 44 held the first four and stopped at the same door.

## Skills alone, where kitchens were still fresh

| Skill | Kitchens it had not been tuned on | Version |
|---|---|---|
| Open drawer | 7 of 8 first visits | final or close to it |
| Faucet | 8 of 10 | version 3, one 45 s visit each |
| Coffee | 9 of 10 | version 3, one 45 s visit each |
| First four tasks in a row | 3 of 3 (kitchens 55, 56, 58) | body version 9 |
| Microwave door | 3 held of 5 (one missed in 120 s, one fell 7 times and was cut off) | version 12 |
| Microwave button | never tried | |
| Cabinet | 4 of 10 on its grower's own bench, with a stand-in eye, early version | reworked since |
| Counter to sink | 10 of 10 in plain kitchens, positions given | first day |

Details and exceptions are in each `grow/*/REPORT.md`.

## Can a fresh agent patch it?

Once, yes: an agent that had never seen the code found and mended a saved coffee failure in 10.5 minutes, with small changes in two files; its two regression checks held (`patch-drill-1/`). One drill is an example, not a rate.

## Corrections to keep in mind

- Results with the trained eye in the scoring runner before 24 December, 20:45 UTC, were made **without lidar**: the runner gave the body a wrong file path.
- Kitchens 15, 17, 21, 23, 45 and 47 were used to shape some skills before they were closed as exam kitchens. This body can't take that exam.
- A second walker and a third training of the eye were tried in the body and not kept.

## The previous body, for the comparison that was not run

54 of 80 tasks in the ten held-out kitchens 6, 12, 18, 24, 30, 36, 42, 48, 54 and 60, all eight in four of them, with 900 s and the head camera only. Its kitchens and time limit differ from the table above, so **the two numbers must not be compared**.

## Next steps, in order

1. **Cabinet** (blocks 16, 28, 31, 49, and probably 38). In 49 the hand makes its full sweep with almost no force on it, so the door is probably not behind the hand. `grow/fixtures-2/body/cabinet.py` is newer than the one in `body/` and pushes the door on to its stop. In the scoring runner, cabinet alone, that newest file held 40 (21 s) and 46 (66 s) and missed 13, no falls. It was not run in the other kitchens, so it may have made something worse; it is therefore not in `body/`.
2. **Microwave door** (19, 25, 34, 44). After an empty grip it goes deeper and pushes the door shut, and in 25 the left hand shuts it on its way round. In 19 an elbow meets a counter and the robot falls. `grow/fixtures-4/next/` is an unfinished attempt and worse in kitchen 10.
3. **Slow searches and presses:** coffee in 10 and 11 (75 to 117 s), faucet with a short lever in 8, 14, 28 and 40, button in 44 and 50.
4. Freeze the body, then run the ten held-out kitchens **once**, by the rules in README, "The final comparison": all senses on for the main score, then the head camera only. A visit takes 30 to 100 minutes, two at a time on 16 GB.

## Where things are

- `body/`: version 12. Version 11 is in this folder's git history (commit "New body version 11").
- `checks/v11/`, `checks/v12/`: receipts and the body's own logs of the visits above; `cut-off` is in the name of partial ones. `checks/eight-tasks/`: logs of earlier versions.
- `grow/`: every grown part with its report; training code where there was any.
- `kitchen/`: the runner with extra senses, and the previous body's receipts.
- `briefs/kitchen-runs.md`: how to run a visit on a fresh machine.
