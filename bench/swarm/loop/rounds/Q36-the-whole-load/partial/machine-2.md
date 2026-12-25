# Q36: what helper 2 left when the project stopped (25 December 2026, about 08:55 UTC)

All numbers are on practice trials, the pool the searches learned from. None is a fresh test.

**Finished** (`../rescued-round-a/`): round a, all 25 generations. The save step failed, so the settings were read from memory and measured again with the
round a code on search.py's 60 final trials. The per-try logs are lost. take_bowl-2: 59 of 60. take_bowl-3: 58 of 60. take_plate-3: 43 of 60.

**Cut off, round d** (glass grip, hand up to 1 cm off, 25 generations planned). `d-take_cup-N.json` holds the search's centre at the stop, measured on 60 trials with `--doubt 1`.

| Search | Last generation (from 0) | Success |
|---|---|---|
| take_cup-8 | 8 | 42 of 60 |
| take_cup-9 | 8 | 35 of 60 |
| take_cup-10 | 7 | 0 of 60 (mean score 0.52) |
| take_cup-11 | 8 | 26 of 60 |

**Stopped earlier because the round was out of date.** Round a: take_cup-3, take_cup-4, take_bowl-4. Round c: move_bowl-1, move_plate-1, move_plate-2, move_cup-2, move_cup-4;
their last centres are in `../now/`, not measured again. Progress of every generation is in the `log-*.txt` files.
