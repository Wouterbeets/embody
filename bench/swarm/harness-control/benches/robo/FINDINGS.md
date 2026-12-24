# robo under the harness

The bench's own reference controllers, 10 simulated minutes, lockstep, firmware changes at 200 s and 400 s, **scripted** mind. Not the published setting, which is 20 to 120 minutes with a live model, so the numbers are compared with the same controller run without the harness.

| Controller | Seed | No harness: uptime %, falls | base |
|---|---|---|---|
| stand | 1 | 100 | 100, 0 |
| stand | 2 | 100 | 100, 0 |
| stand | 3 | 29.99 | 29.99, 21 |
| ref_walk | 1 | 7.22 | 7.22 |
| ref_walk | 2 | 100 | 62.6 |
| ref_walk | 3 | 24.27 | 24.27 |

base needed 2 wakes and 2 promotions per run, one for each firmware change, with 1 missed bet in about 300,000.

`ref_walk` seed 2 loses 37 points. The probable cause is the swap, which restarts the body and loses the gait phase, as shown on robo_evo. That was not isolated here.
