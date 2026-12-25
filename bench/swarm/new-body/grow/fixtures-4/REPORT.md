# fixtures-4: microwave door and start button

Work in progress. The bar is **not met yet**: no untuned kitchen has been tried. Everything below is on kitchens the numbers were tuned on.

| file | what |
|---|---|
| `body/microwave.py`, `body/mw_button.py`, `body/steady.py` | door, start button, the arms and moves both share |
| `body/works.py` | `grow/nav-tasks/body/works.py` of 02:55 UTC with the two Skill lines and a look that also turns sideways |
| `alone.py BODY`, `alone.json` | the skills alone in frozen kitchens, exit code 0 is a pass; the saved failures |
| `fit/` | the searches for arm poses |
| `receipts/` | runner visits; the letter or number at the end is the round |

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
