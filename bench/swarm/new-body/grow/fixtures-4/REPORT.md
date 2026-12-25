# fixtures-4: microwave door and start button

**Partial: stopped on request on 25 December, 08:45 UTC. The bar (8 of 10 untuned kitchens, no falls, for each task) is not met and not fully measured.**
The door has 5 usable untuned kitchens: 3 held, 1 did not in 120 s, 1 fell 7 times in 90 s and was then cut off. The start button has no untuned kitchen.

| file | what |
|---|---|
| `body/` | **the version to use**: door, button, shared arms and moves, `works.py` of merge-2. The door file is the one in body-v12 |
| `next/` | newer `microwave.py` and `steady.py`. **Unfinished: never run in the scoring runner, worse in kitchen 10, not tried with the button** |
| `alone.py BODY`, `alone.json` | the skills alone in frozen kitchens, exit code 0 is a pass; 8 saved failures. The kitchens are made with `export_scene.py` |
| `tools/` | try the door from a shifted stance (`offs.sh`, `stand.py`), run visits (`duo.sh`, `real.sh`, `sum.sh`), read them. Paths point to `/root/w` |
| `fit/` | the searches for arm poses |
| `receipts/` | runner visits; the letter or number at the end is the round. `events/` has the body's own logs of round u1 |

## 25 December, 08:45 UTC: final state

### Scoring runner, trained eye, from the floor, one task a visit, `body/` (round u1, senses tactile, lidar, wrist)

| kitchen | tuned on? | result |
|---|---|---|
| 3 | yes | held, 21.5 s |
| 10 | yes | held, 27.3 s |
| 13 | no | held, 45.3 s |
| 16 | no | held, 26.1 s (9 invalid ticks) |
| 20 | no | held, 77.5 s |
| 14 | no | **not held** in 120 s (13 invalid ticks) |
| 19 | no | **7 falls**, not held when cut off at 90 s |
| 22, 25, 26 | no | no result: stopped while loading (22, 26) or at about 10 s (25) |
| 28, 31 | no | never started |

No falls except in 19. The untuned test was started and stopped several times before this round, at 13 and 14, to repair the door or the body. The table shows only the last round.
13, 14, 16, 19, 20 and 25 have now been looked at and no longer count as untuned. 22 and 26 were loaded, and nothing of them was read.

**Correction.** During the day I reported kitchen 20 as "not open after 70 s when cut off". Its visit had in fact finished, and it held.

### Earlier rounds, tuned kitchens, versions differ

| task | held | not held |
|---|---|---|
| door, m1 | 2 (20.9 s), 38 (18.3 s) | 7 |
| door, m2 | 1 (17.7 s), 32 (47.1 s) | 10; 34 (3 falls) |
| door, m3 | 7 (43.9 s), 9 (18.7 s), 10 (31.9 s) | 3 |
| door, m4 to m7 | 7 (32.0 s), 2 (28.1 s), 38 (27.2 s) | 3 (m7, 40 s allowed; also open in m4 when stopped) |
| button, m1 and m2 | 1 (9.9 s), 43 (10.6 s), 7 (23.4 s) | none |

Rounds m4 to m6 also have visits to 3 that were stopped or killed without a result, and m2 one to 7 that was killed because I ran out of memory.

### Reported by the merging thread, not run by me

Among eight tasks in a row, body-v12, the door held in 1, 2, 3, 4, 5, 11, 32, 38, 46 and 49. It missed in 25, 34 and 44.

### Frozen kitchens, stand-in eye, robot already standing, `body/`

Door: 33 of 36 over 12 tuned kitchens and 3 eye errors, 0 falls; all 3 misses are in kitchen 10. Button (03:51 UTC): 22 of 24, 0 falls.

### The unfinished version, `next/`: frozen kitchens only, stand-in eye almost exact

What is new: stands 2.5 cm closer; bends at the waist by how far the feet really are from the bar; goes down for lower bars; closes the fingers without a head start; keeps the elbows in on the way up (`steady.py`).

One try at each of three distances (1.5 cm closer, 2 cm and 4.5 cm further back), **with the stance at 0.335. `next/` has 0.345**, so there these are 2.5 cm closer, 1 cm and 3.5 cm further back:

| kitchen | held |
|---|---|
| 1, 2, 3, 7, 9 | 15 of 15 |
| 5, 44 | 4 of 6; both misses are falls within 1.5 s at the closest distance |
| 10 | **0 of 3** (door reached 18, 22 and 57 %) |

At 0.345, exactly the files in `next/`, one try each at 2 and 5 cm further back unless said:

| kitchen | held |
|---|---|
| 25 | 2 of 2, although it misses in the runner; so the frozen copy does not show that miss |
| 20 | 1 of 2, the other a fall |
| 14 | 0 of 2, one fall |
| 19 | 0 of 2, one fall |
| 10 | 0 of 3 (1, 3.5 and 5 cm). `OUT=0.025` or `PITCH=0.9` hold at 5 cm only, 1 of 3 each |
| 44 | 1 of 3 (0 cm holds; 5 and 7 cm further back do not) |

### What was learned

- **The feet end 0 to 7 cm further back than where the walk was sent.** In kitchens 14 and 20 it was 5 to 7 cm. The fingers then do not reach round a thin bar. This is the main difference I found between frozen and runner results, and it explains kitchen 3 best.
- **44:** the bar is 15 cm long. The fingers hold the smooth bracket under it and slide off. Higher up, the right finger lands on the start button.
- **19:** a counter stands right of the robot; the right elbow hits it on the way up and the robot falls. With elbows in, kitchen 7 with an added counter 30 cm to the right held (1 try; it fell before). Kitchen 19 itself still fails, so **this is not a proven cure**.

### Next steps

1. Decide on kitchen 10: `next/` must hold there before it replaces `body/`. The gentler finger closing is not the cause (0 of 3 with the old 1.5 cm head start too). Go back one change at a time: stance, `SAME`, `STOOP`.
2. **An empty grip is not noticed.** In 44 every retry closes on nothing and going deeper pushes the door shut. Compare the gap with the bar's thickness in `_again`, and start a fresh grip at another height instead of going deeper.
3. 25, from the merging thread: the door is really at 0.56 rad while the body believes 0.42, and the left hand shuts it on the way round. Not examined by me. Logs: `grow/nav-tasks/results/logs/kitchen-25-microwave-alone-v12.jsonl` and `...-door-angle.tsv`.
4. 34: a wall stands exactly where the robot has to stand. Needs another stance or the other hand.
5. Then the runner: 44, 3 and 10, the button once with the new `steady.py`, and the untuned test for door and button on 22, 26, 28, 31, 50 and 52.

**Seal.** Nothing from the science branch, `loop/`, `kitchen-setup/`, `sensors/hands/` or `sensors/wrist/` was read. No exam or held-out kitchen was opened. Nothing was pushed from this thread.

# Earlier reports, as written at the time

## 25 December, 03:51 UTC

**In the scoring runner, trained eye, from the floor, inside the merged body (one task a visit).** Rounds m1 and m2, whose versions differ:

| task | held | not held |
|---|---|---|
| OpenMicrowave | 1 (17.7 s), 2, 32 (47.1 s), 38 | 7 (m1: handle never found), 10 (m2: bar slipped, 90 s), 34 (m2: 3 falls, 90 s) |
| TurnOnMicrowave | 1, 7 (23.4 s), 43 | |

The m2 visit to kitchen 7 does not count: my other tests used up the memory and it was killed after 10 s. It is running again.
The door numbers changed after m2 (below), so none of these visits is with the version in `body/`.

**Door in frozen kitchens, stand-in eye, standing at the stance, version in `body/`.** One try each.

| kitchens | error of the eye (right, into, up) m | held | falls |
|---|---|---|---|
| 10, 2, 3 | none; -.033, .004, -.016; -.03 each | 8 of 9 (10 without error fails) | 1 |
| 1, 7, 9 | none; .03 each; -.03 each | 8 of 9 (1 at +.03 fails) | 0 |
| low: 32, 38, 43, 46 | none; .03, .04, .03 | 8 of 8 | 0 |

**Start button, same setting, 12 kitchens, errors of 3-4 cm:** 22 of 24, 0 falls.

**What fixed kitchen 10.** Pressing the bar with 8 N instead of 11, 1.5 cm more room, and diving behind the leaf from 0.26 rad instead of 0.30. A knuckle of the right hand met the leaf's edge and levered the finger off the bar.
**What fixed 7 and 9** (door stopped at 85 %): 7 cm of weight to the left foot during the sweep. Turning the waist or the hand further brought almost nothing.

**Known misses.** 34: a wall 0.37 m right of the bar, exactly where the robot has to stand; it falls there. 10 and 1 with the errors above.
**Next.** Kitchens 7, 10, 3 and 9 in the runner with this version, then the untuned ten.

## 25 December, 01:35 UTC

**Door in the scoring runner, trained eye, from the floor.** It has held for 500 ticks in kitchens 1, 2, 3, 7 and 10 (23-51 s, no falls in those visits).
These are tuning kitchens, and it took reruns: kitchen 7 failed once and kitchen 10 twice (one of these with 2 falls) before the version that held.
So it is 5 of 5 kitchens on the last version tried in each, 5 of 8 visits in all. The versions differ between visits. The early visits had no lidar and older eye weights.

**Door in frozen kitchens, stand-in eye, standing at the stance.** All on tuning kitchens.

| set | eye error (right, into, up) m | held | falls |
|---|---|---|---|
| kitchens 1-5, 7-11, 2 seeds (24 Dec 17:18, older version) | random, sigma .02 | 19 of 20 | 0 |
| high: 1, 2, 7, 10, 1 seed, 30 s | none | 4 of 4 | 0 |
| same | -.03, -.03, -.03 | 3 of 4 | 1 (kitchen 10) |
| low: 32, 38, 43, 46, 1 seed, 45 s | none | 2 of 4 (32 and 43 fail) | 0 |
| same | -.03, -.03, -.03 | 4 of 4 | 0 |
| same | .03, .04, .03 | 4 of 4 | 0 |

**Not shown yet.** Low microwaves from the floor, or in the runner. Any untuned kitchen (declared for the test, unopened: 13, 14, 16, 19, 20, 22, 25, 26, 28, 31). The start button.

**What fixed the low microwaves.** `PITCH` 1.0 -> 1.25: with flatter fingers the right wrist met the chest (100-130 N) at about 0.25 rad.
The settings were picked on the same four kitchens the table shows, after about 15 variants with one seed each, so expect less elsewhere.

**Void runs.** `PRESS=24` and `LEAN=0` were passed on the command line for the low door, but `LOW_DOOR` overwrites both in `start()`.
Those runs say nothing about pressing or leaning.

**Seal.** Nothing from the science branch, `loop/`, `kitchen-setup/`, `sensors/hands/` or `sensors/wrist/` was read. No exam or held-out kitchen was opened.
