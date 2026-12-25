# Wrist cameras at the wall cabinet: not built, because perfect aim would hardly help

A wrist camera can only correct where the hand aims. So the robot was first given perfect aim, straight from the simulator. It opened **8 of 12** cabinets, against **7 of 12** with its own head camera. The [rule written before these visits](PREREG.md) asked for 3 more, so no camera was built.

| Kitchen | Own eye | Its aim error, cm (right, deep, up) | Perfect aim |
|---:|---|---|---|
| 14 | not opened | -1.0, 0.1, 0.7 | not opened |
| 20 | 46 s | -0.2, -1.3, -1.2 | 101 s |
| 28 | not opened | -0.9, -0.3, 0.7 | not opened |
| 32 | 37 s | -0.1, -1.3, -1.0 | 38 s |
| 34 | 46 s | -0.2, 1.2, -0.7 | 46 s |
| 37 | 45 s | -0.4, -2.0, -1.0 | 131 s |
| 40 | 52 s | 0.3, -0.4, -0.2 | 52 s |
| **43** | **not opened** | 0.1, 2.6, -1.3 | **31 s** |
| 49 | not opened, 1 fall | 9.2, -0.5, -0.5 | not opened |
| 55 | 56 s | -2.3, 2.4, 9.6 | 56 s |
| 56 | not opened | 0.0, -0.9, 0.2 | not opened |
| 58 | 39 s | -0.1, 0.9, -0.4 | 37 s |

- **The eye is good enough.** Nine of the twelve first reaches were aimed within about 2 cm.
- **One kitchen turns on aim.** In 43 the eye put the door 2.6 cm too deep and the hand missed.
- **The other four misses are not aim.** Kitchens 14, 28, 49 and 56 stay shut with perfect aim too.
- **Kitchen 49's 9 cm** is two handle offsets: the eye had the right handle and put the door on the wrong side of it. Correcting that did not open it.

## Moving the aim on purpose

One pull was replayed with the aim moved. A cross means that fewer than all doors ended past 81 degrees. One replay per cell; `again` is the same aim after a little more standing still.

| Improved pull, kitchen | exact | again | right 2 | left 2 | right 4 | left 4 | deeper 2 | short 2 | deeper 4 | short 4 |
|---:|---|---|---|---|---|---|---|---|---|---|
| 34 | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |
| 37 | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |
| 20 | ok | ok | ok | ok | x | x | ok | ok | ok | ok |
| 49 | x | x | x | ok | x | ok | x | x | x | ok |
| 14 | ok | ok | x | x | x | x | x | ok | x | x |
| 56 | x | x | x | x | x | x | x | x | x | x |

The first version of the pull failed when aimed 1 to 2 cm short in kitchens 34, 37 and 20 and worked when aimed deeper. The improved one, by the cabinet round, feels the door's front first, and that mattered most.

## Limits

- **One visit per arm and kitchen**, on a door pull that was still being worked on (commit d528721). The finished one may differ.
- **Perfect aim was applied to the door as it hangs shut**, and it also told the robot whether there are one or two doors. A camera could do other things that this does not test, such as watching the hand slip while it pulls.
- **Joint angles were exact.** With imprecise arm joints wrist cameras help at the sink (`../../sensors-wrist`), and they might here too.
- **The replays stopped early.** Kitchens 28, 32, 43, 55 and 58 were not replayed with the improved pull and 40 only in part, because the visits had settled the question.

## Files

`watch.py`: a visit that logs door angles, `--tell` gives the body the handles. `whole.sh` plays both arms, `eyes.py` prints the aim error, `w.py` the result. `shift_bench.py` is the cabinet round's `pullbench.py` with a `shift` per replay; `mk.py`, `drive.sh` and `sum.py` run it. `exact.patch` is the only change to the body. `runs/whole.jsonl` has the visits and `runs/shifted.jsonl` the replays, the first pull's included.
