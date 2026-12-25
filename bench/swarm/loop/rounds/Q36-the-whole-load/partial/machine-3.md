# Helper 3: what ran on this machine, 24 to 25 December 2026

All times are UTC. Nothing is running any more, and this machine holds no claims. The verdicts belong to each round's own report.

## Complete

| Round | Pool | Run here | Files |
|---|---|---|---|
| Q23, a body that can obey | 120 of 120 | 29 | `Q23-a-body-that-can-obey/runs/` |
| Q28, empty the dishwasher | 168 of 168 | 48 | `Q28-empty-the-dishwasher/runs/` |

In Q28, `first-lift_told-5` ran twice, here and on another machine. The two copies were not compared.

## Q36, the whole load: finished here

Last column: successes in 60 check trials with the final numbers. These are practice trials, not fresh ones.

| Search | Result |
|---|---|
| a, take_plate-2 | 43 of 60 |
| d, take_cup-4 | 40 of 60 |
| d, take_cup-5 | 51 of 60 |
| d, take_cup-6 | 33 of 60 |
| d, take_cup-7 | 8 of 60 |

Round d is the glass grip searched with 1 cm of error in the hand's place. Files: `Q36-the-whole-load/runs/`.

## Q36: finished but not saved

Round a, take_bowl-1 ran all 25 generations and had 59 of 60 in its last one. It left no file, so its numbers are lost.
The likely cause is a NumPy value that can't be written as JSON, which was fixed later. There is no error message to prove it.

## Q36: stopped early

Successes in the last generation. A generation tries 15 or so different settings, so this is not the score of one grip.

| Search | Last generation | Successes | Why it stopped |
|---|---|---|---|
| a, take_cup-1 | 19 of 0 to 24 | 1 of 60 | the cup can't be gripped in the rack |
| a, take_cup-2 | 18 of 0 to 24 | 0 of 60 | same |
| a, take_bowl-4 | 1 of 0 to 24 | 26 of 60 | replaced by round c |
| a, take_plate-5 | 6 of 0 to 24 | 48 of 60 | replaced by round c |
| b, take_cup-1 | 16 of 0 to 24 | 44 of 60 | the glass hangs crooked and can't be stood up |
| b, take_cup-2 | 15 of 0 to 24 | 42 of 60 | same |
| c, move_bowl-2 | 5 of 0 to 29 | 31 of 48 | bowls were solved another way |
| c, move_bowl-3 | 4 of 0 to 29 | 29 of 48 | same |
| c, move_plate-3 | 5 of 0 to 29 | 31 of 48 | a better way to hold plates was found |
| c, move_cup-0 | 6 of 0 to 29 | 13 of 48 | the grip fails when the hand is 1 cm off |
| c, move_cup-1 | 6 of 0 to 29 | 10 of 48 | same |
| c, move_cup-3 | 12 of 0 to 29 | 20 of 48 | same |

## A mistake at the stop

When take_cup-4 to 7 of round d finished, the runner began take_cup-8 to 11, whose claims another machine had released. They ran for up to two minutes, were stopped, and their claims were cleared.
`now/d-take_cup-8.json`, `-9` and `-10` were overwritten with generation 0 or 1, so the other machine's last progress for those three is gone from `now/`. `-11` is untouched (generation 8, 17 of 48).

## Logs

One log per round is in this folder. `Q28-drive.py` is the small loop that called Q28's unchanged `run.one`.
