# unitree_g1_hard under the harness

29-DOF G1, 500 Hz, body derating and IMU drift, a telemetry format change at 30 s, 60 s per run. The body is embody's own two residents (tuner and motor loop) moved into one `propose()`. The mind is **scripted**: it writes the new telemetry mapping. Uptime %, seeds 501 / 502. In lockstep the world waits for every action and for the mind.

| Condition | llm_only | evo_only | dual_stack |
|---|---|---|---|
| Published, embody, real time | 65.0 / 57.5 | 50.0 / 47.23 | 85.0 / 75.0 |
| No harness, lockstep, repair after 0 s | | | 92.31 / 87.5 |
| No harness, lockstep, repair after 5 s | | | 85.0 / 82.5 |
| No harness, lockstep, repair after 10 s | | | 77.5 / 75.0 |
| base, lockstep, instant mind | 70.0 / 63.25 | 50.03 / 47.23 | 90.85 / 90.0 |
| pick, lockstep, instant mind | 70.0 / 63.25 | 50.03 / 47.23 | 90.85 / 90.0 |

pick gives exactly the base numbers here: the bet is "the clock moves on", so none of its new parts are used.

Newer real-time runs of every version, on an idle machine, are in the [README](../../README.md). They replace the ones here.

**In real time** (base, SCHED_RR, on a machine shared with other jobs, so noisy):

| Bet and mind delay | dual_stack | Note |
|---|---|---|
| clock, instant | 50.04 / 39.98 | 31 wakes |
| clock, 10 s | 29.92 / 27.1 | |
| next numbered line, instant | 87.5 / 75.0 | repeat: 38.35 / 44.76 |
| next numbered line, 10 s | 55.0 / 50.79 | repeat: 55.41 / 37.5 |
| live mind (an agent answering through a relay) | 50.0 / 67.5 | |

Honest bets on base, lockstep, dual_stack:

| Bet | Uptime | Wakes |
|---|---|---|
| status is ok next tick | 90.85 / 90.0 | 4 to 5 |
| status is ok within 50 ticks | 50.92 | 18: one action, then 49 ticks of silence |
| exact pitch next tick | 50.04 | 12,753 misses, and the repair was never promoted |

## Failures by primitive
- **wake / swap**: the harness stops reading the world while the mind thinks. The robot falls, and the world's queued lines are then handled one by one, late.
- **expect**: exact equality cannot hold a sensor reading. Ranges (pick) fix that, but not for this robot's format after 30 s, where values are nested (`telemetry.imu.euler`). `control` adds dotted paths.
- **within**: one action, then silence. `steer` (pick) fixes it.
- **clock bets in real time**: any skipped tick is a miss. Bet `{"t": {"min": t + 1}}`, or number the lines.
