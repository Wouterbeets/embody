# fixtures-4: microwave door and start button

Work in progress. The bar is **not met yet**. Code as it stands: `wip/body/`. Receipts: `receipts/`.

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
