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

## Live mind in real time

An agent (Opus 5.6, medium effort) answered each wake through the mailbox (`loop/kit/mindbox.py`), blind to the bench source. It fixed the format change on the first try in 4 of 4 runs. Harness main `73aac72` with `--live`, idle 4-core machine.

| Seed | Answer took | Uptime % | Before / after the format change |
|---|---|---|---|
| 501 | 7.5 s | 60.0 | 65.0 / 55.0 |
| 502 | 8.6 s | 72.5 | 77.7 / 67.3 |
| 501 | 6.5 s | 67.5 | 75.0 / 60.0 |
| 502 | 13.9 s | 57.5 | 75.0 / 40.0 |

The harness itself adds about 0.15 s to load and swap the new body. The mailbox is not the slow part: it is polled ten times a second. The prompt is: 41 KB, mostly the last 12 steps in full, against at most 2.8 KB of robot state in the published bench. In the slowest run it overflowed the agent's tool output and cost an extra call.

## Where the gap to 80% comes from

1. **The machine, by far the most.** Embody's own runtime, on this machine, with a scripted mind that answers in 5 s, scores 31.4 and 30.2 (32.2 and 30.0 with this folder's world adapter, 31.7 at the commit that published the 80%). Its answers take 2.8 to 4.9 ms at the 95th percentile here, against 0.63 ms where it was published, and a tick lasts 2 ms.
2. **Late answers, even without a harness.** With the body wired straight to the world, about 3% of answers still miss their tick here. Published: about 0.1%. In lockstep, 12 runs each and a 5 s repair, uptime is 81.9 with 0.1% late, 78.5 with 3% and 70.2 with 10%.
3. **The mind's speed.** In lockstep each extra 2.5 s without a fix costs 5 to 7.5 points.
4. **The harness: 2 to 3 points, within the noise.** Main scores 70.8 (72.5 when the body also takes its tuning back after the swap), the bare wiring 73.3 on 6 runs. Running the body in a second process accounts for most of the delay: 0.8 ms bare, 0.9 with the harness, 0.5 without the second process.

Not comparable with the published run: the machine, the mind (Opus 5.6 through a mailbox, not Sonnet 5 called directly), and in the embody rows here, a scripted mind and one arm at a time instead of three at once. Two runs per cell for embody, so read its score as "about 30".

Rerun: `live_mail.sh` for the live runs, `direct.py` without a harness, `embody_wall.py` for embody's runtime (needs `embody`, and `self` built from its `science` branch, because `main` no longer has the Go version), `late.py` for the late answers.

## A shorter wake prompt

Two of the wakes above were frozen and answered again by 16 fresh agents, half with the harness's prompt (38 to 41 KB) and half with one that holds only the newest steps that fit in 8,000 characters (9 to 10 KB). Mean answer time falls from 9.6 to 7.3 s and the slowest from 15.3 to 8.5 s. All 16 fixes were right. Data: `results/prompt_trials.json`. The change is a pull request on the harness.

Full real-time runs with the short prompt, a fresh agent per wake: uptime 72.5, 67.5, 77.5 and 67.5 (mean 71.3), answers in 7.0, 9.6, 9.5 and 4.3 s, against a mean of 64.4 with the long prompt. The ranges overlap: no worse, probably a little better.

It costs time when the history matters. On a made-up 29-joint robot with one slowly drifting encoder (`drift_trials/`), 4 answers per prompt, every fix held for the next 100 steps. Answers took 26.3 s on average with the short prompt and 13.9 s with the long one. All agents opened the wake packet, and three of the four with the short prompt also built and simulated a feedback term. Data: `results/drift_trials.json`.
