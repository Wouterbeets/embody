# The planner learns about hills, and to run

**Status: stopped on request while still improving.** The body is finished and scored. The last search was cut off, and no exam was run.

**Result.** `candidate/` scores **0.730** on 160 fresh practice trials of robo12 version 5 in the real kit (seeds 1000 x family + 800 to 819). The champion (`78a31f52640d3ddb`) scores 0.457 on the same trials:
+0.274 ± 0.014, better in 151 of 160. The brief asked for +0.15. The champion's trials were played in the compiled loop, which matched the kit to 0.00006 on every trial where both were run (24, 24 and 4).

| 160 trials | score | weak knee | shove | payload | ice | tilted sensor | new firmware | two at once | strange | falls | slide | effort |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| champion | 0.457 | .427 | .464 | .502 | .430 | .497 | .505 | .432 | .396 | 1.30 | 0.259 | 0.151 |
| **candidate** | **0.730** | .645 | .773 | .790 | .679 | .817 | .817 | .712 | .609 | 0.45 | 0.260 | 0.155 |

| steepest place of the route | below 1 degree (62) | 1 to 4 (47) | above 4 (51) |
|---|---|---|---|
| champion | 0.611 | 0.405 | 0.316 |
| **candidate** | **0.784** | **0.722** | **0.674** |

No family is worse. Slide and effort rise by 0.001 and 0.004, so guards and ceilings hold on these trials.

**What was done, and what each part was worth** (112 search trials each, in the quick simulator; the step before is the baseline)

| part | gain |
|---|---|
| Heights counted from the standing sole instead of the told height, plus a felt slope, without using it | +0.015 ± 0.011 |
| Footholds and swing at the height the slope says (`UP`), with a quicker slope estimate | +0.12 ± 0.017 against the champion |
| Feet that reach 4 cm below the expected ground (`DROP`) | +0.055 ± 0.014 |
| Balance on a slanted plane (`PLANE`) | +0.010 ± 0.012, not certain |
| Sole tilted with the ground (`TILT`) | -0.015 ± 0.014 |
| Friction limits tilted with the ground (`NORMAL`) | -0.009 ± 0.012 |
| Higher foot after a stubbed toe (`STUB`) | +0.001 ± 0.002 |
| Age of a reading taken from the message's own number (`STAMP`) | +0.004 ± 0.008; falls with strange troubles 1.4 to 0.9, on 10 trials |
| Slower after every fall (`CARE` 0.92) | -0.001 ± 0.003, slightly fewer falls |
| Running (`FLY`), then searches on level ground and on hills | from about 0.62 to 0.76 |

*Feeling the slope.* The lie of the loaded sole and the height between two footprints give the slope to 0.9 degrees on average over 40 trials, and to 1.2 where the ground is steeper than 3 degrees (4.0 there on average).

*What limited the pace.* Not the knee and not step length by itself: the hip motors were at full torque in 48% of ticks, only to swing the legs in a walk's rhythm. In the last 70 ms of a step the standing leg carried nothing anyway.
So the standing foot is now released early and both feet are in the air for part of each step. The first version ran at 2.1 m/s with a fifth less effort and half the slide of the walk. The final one makes 2.9 m/s on level ground, where the walk stopped near 2.4.
Full marks need 3.5. At 3.6 m/s the swinging foot landed about 0.2 m short of where the plan wanted it, with the hips saturated again.

**Read with care**
- `STAMP` uses the counter `t` or `seq` that every message carries. If a message has none, the body falls back on measuring its delay with its ankles. A future track may want to remove the counter.
- The final numbers are a level-ground search's, with the asked pace cut by 8%. That cut was chosen among four variants on 96 trials (0.762 there), so 0.730 on the untouched 160 is the number to quote.
- The quick simulator knows only soles and a coarser step. It is for searching. Every score in the first two tables is from the exact physics.
- The slowest tick was 0.47 ms in four trials (C code only; budget 2 ms).
- The two sealed files were not read, and no seed of 1,000,000 or more was played.

**Unfinished, in this order**
1. Freeze the exam of `candidate/` on robo12-v5.
2. Search the final numbers on hills. `found/tuned.json` never had that: its last 64 generations saw level ground only. Start from it with `tools/evolve.py OUT.json ../found/tuned.json --slide .30 --effort .175 --hold AGE,TAU,AHEAD,CARE`, about 85 s a generation on 4 cores.
3. Falls: edges that go down (10 of 33 falls of an earlier version were within 1 m of an edge), ice, and a dry hip joint, which the body doesn't recognise.
4. Swing torque: a more folded leg or a longer flight, to get from 2.9 to 3.5 m/s.
5. A table of ranges for the new numbers, like Q22's `NUMBERS.md`. `tools/ranges.py` still lacks their descriptions.

**Files.** `candidate/` the body. `found/tuned.json` its numbers; `found/search-level.json` and `found/search.json` the full state of the level and the hill search, both can be continued. `results/` both sets of 160 trials.
`tools/`: `fast.py` and `fast.c` (compiled loop), `check.py` (against the kit), `feel.py` (slope error), `sweep.py` (one change at a time), `pace.py` (level speed), `evolve.py` (search), `compare.py` (final table), `keep.py`, `export.py`, `kit.py`.
