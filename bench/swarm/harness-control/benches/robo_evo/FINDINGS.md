# robo_evo under the harness

500 Hz planar walker, body drift plus a telemetry format change at 30 s, 60 s per run. The body is embody's tuner and gait in one `propose()`. **Scripted** mind, one repair allowed, as in the original. Uptime %, seeds 401 / 402.

| Condition | llm_only | evo_only | dual_stack |
|---|---|---|---|
| Published, embody, real time | 61.95 / 69.96 | 66.41 / 64.06 | 92.49 / 87.48 |
| No harness, lockstep | 89.99 / 72.46 | 66.43 / 66.82 | 100 / 100 |
| base, lockstep | 74.97 / 53.88 | 66.43 / 66.82 | 100 / 79.97 |
| base, lockstep, live mind | | | 100 / 79.97 |
| base, lockstep, format change noticed by a missed bet | | | 81.57 / 84.98 |
| No harness, real time | | | 100 / 100 |
| base, real time, instant mind | | | about 33 |
| base, real time, 4.5 s mind | | | 33.2 / 32.58 |
| base, real time, 10 s mind | | | 44.29 / 62.45 |
| same three, world drops stale lines itself | | | 63.91 / 87.48, 52.44 / 70.74, 72.46 / 79.37 |

Newer real-time runs of every version, on an idle machine, are in the [README](../../README.md). They replace the ones here.

Real-time runs were made on a machine shared with other jobs.

## Failures by primitive
- **swap**: a promoted body is a new process, so the gait restarts from nothing in the middle of a step. That is the whole gap to the no-harness runs: resetting tuner and gait without the harness gives exactly the harness numbers, resetting only the tuner costs nothing. The gait lives in a compiled child process, so handing over a saved value would not be enough. Fix: let a body keep a helper process across a swap.
- **wake**: the world is not read while the mind works (238 to 301 wakes with an instant mind in real time, about a third of the uptime).
- **max wakes**: false wakes and real ones share one budget.
