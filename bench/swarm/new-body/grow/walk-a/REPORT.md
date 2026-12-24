# walk-a: walking and standing, grown from notes

Started 11:51 UTC, 24 Dec 2026. 4 cores, no GPU.

| Clock | Training so far | What |
|---|---|---|
| 12:06 | 7 min, 3.4 M decisions | Stands in the judged World for 12 s without drifting; first shuffling steps (walk 1/9) |
| 12:16 | 5 min, 3.4 M (fresh run, stronger foot-lift and contact rewards) | Real steps, walk 6/9 |
| 12:19 | 8.5 min, 5.0 M | **All nine commands tracked, walk 9/9**, mean error 0.045, no falls. Pushes 1/8 so far |
| 12:31 | 19 min, 11.7 M | Walk 9/9 (mean error 0.040), **bench pushes 6/8, equal to the previous body**: 300 N 10/10 and 400 N 8/8 from all sides standing, 500 N 3/8, 600 N 0/10, 300 N while walking 13/16. Standing 30 s creeps 0.36 m |
| 12:51 | 40 min, 23 M | **Better than the previous body: bench pushes 7/8, walk 9/9.** Standing 300 N 10/10, 400 N 8/8, 500 N 8/8, 600 N 6/10; 300 N while walking 16/16. Standing 30 s creeps 0.08 m. Sideways tracking got weaker (0.19 for 0.3 m/s) |
| 13:25 | 72 min, 42.5 M | **Final (run s6).** Walk 9/9 (mean error 0.030) and 12 of 12 further commands; bench pushes 8/8; standing 600 N 10/10, 500 N 8/8; walking 300 N 16/16; standing 30 s creeps 0.3 cm. Judged 14:32 (the machine was paused in between) |

Joined with getup-2 as `new-body/body-v1`: full bench 37/37 at 14:38. The previous body scores 35/37.
