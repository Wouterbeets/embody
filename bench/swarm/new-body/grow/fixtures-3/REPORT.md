# fixtures-3: the sink's lever and the coffee button

Times are UTC on 24 Dec 2026. Opus 5.6, 4 CPU cores, no GPU. The seal was kept: no old body, no G1 policies or motion data, no held-out kitchen.

"Stand-in eye" is the true place with a random error added. "Real eye" is `grow/eye/` (weights of 20:30) on the head camera and lidar.
"Frozen" is a kitchen exported to plain MuJoCo. "Runner" is the scoring runner, `visit_senses.py --senses lidar`.
Every visit starts on the floor and counts only when success held for 500 ticks.

| Clock | Milestone |
|---|---|
| 16:45 | Start, from the skills of `grow/fixtures/` |
| 17:02 | Faucet as handed over: 1 of 10 in 24 s, 7 falls (stand-in eye, frozen, kitchens 1-5 and 7-11) |
| 17:27 | Faucet regrown: 7 of 10 in kitchens 13-17 and 19-23 before anything was tuned on them, 1 fall (stand-in eye, frozen, 40 s) |
| 17:45 | 14 of 16, no falls, median 14 s (stand-in eye, frozen, 45 s; by now practised in all of these kitchens). Missed: 13 and 14 |
| 20:28 | The lidar never reached the eye in the runner (wrong path inside the jail). Fixed in `retina.py`, `_map()` |
| 20:33 | **Faucet holds in the runner with the real eye**: kitchens 2 and 4, first try, 11.6 and 12.6 s. Version `v1/` |
