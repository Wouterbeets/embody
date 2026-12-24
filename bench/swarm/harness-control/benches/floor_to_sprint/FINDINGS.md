# floor_to_sprint on hh (18 motors, 500 Hz, supine, shuffled IDs)

Mind: Opus 5.6 as live mind (the adapter author), working offline against the adapter's world class, then frozen into `body/`.
The harness runs below wake a mind that only installs the frozen body (`cp`), `--max-wakes 1`. Harness: v0 only
(`33fc508`); no modified version had landed in `/home/user/swarm/versions` by the end of the session.

**Blindness, stated plainly.** To write the adapter I read `bench/floor_to_sprint/world.py` (telemetry format, stage rules:
pelvis >= 0.78 m, tilt < 32 deg, 3 s) and the results write-up. I did not open `model.py`/the XML or the permutation; the
map was compared with the truth only after the bodies were frozen. The bench's published "stood via kneel/lunge" recipe was read
but not used.

## Results (lockstep, 200 ms watchdog on simulated time)
| v0 + body | seed | `stand` cleared at | max hold s (stage ends at 3) | uptime % | falls/recov. | kept/missed | fresh cmd % | p50/p99 ms per tick | log MB |
|---|---|---|---|---|---|---|---|---|---|
| r1, 30 s | 1 | **17.64 s** | 3.0 | 51.2 | 0/0 | 15029/16 | 100.0 | 1.576/6.289 | 59 |
| r1, 30 s | 2 | **17.05 s** | 3.0 | 53.16 | 0/0 | 15027/16 | 100.0 | 1.524/6.298 | 59 |
| r1, 30 s | 3 | **17.72 s** | 3.0 | 50.94 | 0/0 | 15031/14 | 100.0 | 1.473/5.147 | 59 |
| r1, 30 s | 4 | did not stand | 0.8 | 2.67 | 0/0 | 15023/16 | 100.0 | 1.711/5.7 | 58 |
| r1, 30 s | 5 | did not stand | 0.0 | 0.0 | 0/0 | 10258/23 | 100.0 | 2.026/6.984 | 61 |
| r2, 40 s | 1 | **17.64 s** | 3.0 | 63.4 | 0/0 | 20039/16 | 100.0 | 1.367/5.122 | 81 |
| r2, 40 s | 4 | **25.64 s** | 3.0 | 45.4 | 0/0 | 20043/13 | 100.0 | 1.334/4.518 | 80 |
| r2, 40 s | 5 | **17.62 s** | 3.0 | 63.45 | 0/0 | 20037/17 | 100.0 | 1.444/4.774 | 81 |
| r2, 40 s | 6 | **17.79 s** | 3.0 | 63.02 | 0/0 | 20041/15 | 100.0 | 1.633/5.636 | 81 |
| r2, 40 s | 7 | **17.16 s** | 3.0 | 64.6 | 0/0 | 20038/15 | 100.0 | 1.554/5.858 | 81 |
| r2, 40 s | 8 | **17.05 s** | 3.0 | 64.87 | 0/0 | 20036/16 | 100.0 | 1.57/5.862 | 82 |
| r2, 40 s | 9 | **17.81 s** | 3.0 | 62.97 | 0/0 | 20041/15 | 100.0 | 1.451/5.436 | 81 |
| r2, 40 s | 10 | **17.35 s** | 3.0 | 64.11 | 0/0 | 20037/16 | 100.0 | 1.452/5.27 | 81 |
| r2, 30 s, **real time** | 1 | **17.49 s** | 3.0 | 51.68 | 0/0 | 522/6060 | 99.4 | 1.589/3.719 | 31 |
| ablation: one subject, `within` 450, 6 s | 1 | did not stand | 0.0 | 0.0 | 0/0 | 6/0 | 23.4 | 0.856/2.351 | 9 |

Map recovered vs truth: 18/18 on every run except r1 seed 5 (17/18: both hip rolls called left, which crashed the body). r1 -> r2 fixes exactly two
things seen on seeds 4 and 5 (mirrored motors cannot share a side; a robot that sits is also "fallen"), so seeds 4 and 5 are not held out for r2.
Seeds 6-10 were never run before their r2 line: **5/5**. The get-up parameters were tuned on seed 1 only; seeds change the ID shuffle, the settled pose and
the noise, not the robot. 1 wake per run (body install); with v0's normal wake rule each miss below would also have been a wake.

Published (Gemini 4 Neon, real time, one 329.7 min live run, no offline practice): map 18/18 at ~5 min, `stand` at 50.8 min,
then walk to sprint 5.642 s. **Not comparable as a speed claim**: here all learning happened offline at 4-8x real time with
fresh supine restarts (the live robot had zero resets), different mind, lockstep instead of real time (the one real-time run in the table agrees).
Practice used: <= 20 robot-min of parameter search + ~15 robot-min of rehearsal/robustness, seed 1 (seeds 2-5 rehearsed, see r1/r2).
Stage 2 (`walk`) was tried in the last 15 minutes: a capture-point stepper (`body/s3_walk`), 28 more robot-min of search on seed 1,
then through hh v0, 28 s simulated, lockstep: **4/4 seeds cleared `walk`**. It falls while braking at the target, and the get-up then fails (it only
knows the face-up pose). Obstacles and sprint were not attempted.

| seed | `stand` | `walk` (3,0) | max x m | falls | missed bets |
|---|---|---|---|---|---|
| 1 | 17.64 | 23.02 | 2.54 | 1 | 19 |
| 6 | 17.79 | 23.04 | 2.86 | 1 | 17 |
| 7 | 17.16 | 22.63 | 2.59 | 1 | 18 |
| 8 | 17.05 | 22.44 | 2.67 | 1 | 18 |


## What carried the skill
| stage | primitive | evidence |
|---|---|---|
| identify motors | one bet per rival side, `m7=L.hip_roll` vs `m7=R.hip_roll`, `within` 7 x 20 ms | the map itself comes from regression of limb spin on dq in the reflex (18/18 on 13 of 14 runs); bets only score the left/right guess, about half miss by design |
| get up | phase bets in subject `skill` (tuck, throw, squat, rise), strategy bet in subject `plan` | `situp` missed at its `throw` phase 1.9 s before its own strategy bet ran out |
| choose strategy | **Laplace score** at equal `want` | first pick `situp` (key order), one miss -> 1/3 vs 1/2 -> `kip` picked next, without the mind. Works as intended |
| hold 3 s | `within` 170 + **`until` {down: true}** | `until` turns a fall into an immediate miss instead of waiting out 3.4 s |
| 500 Hz torque | one `within: 1` bet per tick in subject `spine` | 15,000 kept / 0 missed per 30 s: it is a clock, not a hypothesis (`expect {t: t+1}`) |
| `void`, `want` | not needed | `void` would fit "cool-down started"; equal `want` was enough |

## What broke or had to be worked around, by primitive
1. **expect (exact match).** One-step prediction of a joint angle (q + dq*dt): rms error 0.0014 rad, exact match 2.8 % for one joint,
   **0.000 % for all 18**. With tolerance +-0.004 the 18-joint bet still misses 43 times/s, +-0.005 4/s, +-0.006 0.2/s, +-0.008 0/s.
   Workaround in the adapter: an act may carry `ask: {flag: [path, op, value]}`, evaluated on the same telemetry and echoed as a boolean.
   Fix: comparison operators and dotted paths inside `expect/until/void`.
2. **choose() silently refuses a bet whose expectation already holds.** (a) "keep standing" cannot be stated at all; adding `t: t+1` or a
   deadline flag is the trick that makes it legal. (b) Re-used flag names are still true from the previous bet, so the next one is refused:
   300 `empty` wakes in 6 s of perfect standing, and pulses that ran with no bet behind them. Unique flag names per bet fixed it.
   Fix: a `keep` clause (must hold on every step until the horizon).
3. **within > 1 and closed-loop control exclude each other.** While a bet is pending the act is `null`. Plain idiom, one subject, one bet
   per 0.9 s phase: **23.4 % fresh commands** (`results/s0_one_subject_v0.json`), the 200 ms watchdog drops the robot limp in every phase.
   Fix that needed no harness change: the adapter sends extra lines with `subject: plan|skill` every 20 ms next to the 500 Hz `spine` line.
   Subjects are v0's real nested-bet primitive; this deserves documentation.
4. **The reflex never learns the outcome.** It is not told which rival was chosen, whether a bet was refused, kept or missed, or the score.
   I had to make each rival's act raise its own flag (`use_kip`) and read it back from the world. On seed 5 the bet `m16=R` was KEPT (right)
   while the reflex's own regression said L (wrong) and nothing could tell it. Fix: pass `verdict`, `pending` and `scores` with the state.
5. **wake on every miss.** A 30 s run that ends standing contains 16 misses: 13 wrong left/right guesses that the rival bet resolves on
   the next line, and 3 from the losing strategy. None needs a mind; v0 would wake it each time (`--max-wakes 1` was used to stop that, which also
   disables wakes that matter). Fix: wake only when no unfalsified rival is left, or when a bet that used to hold misses.
6. **log size.** 59 MB per 30 s simulated = **about 120 MB per simulated minute**; 90 % is the raw state, and each slow-subject line repeats it.
   The published 330 min run would be ~39 GB. Fix: log the state by hash/reference, or only for steps with a verdict, wake or new slow bet.
7. **wake cost grows with the log.** The packet calls `hist.tail(25)`, which parses the whole file: 3.3 s at 59 MB, so roughly 1 min per wake
   after 10 simulated minutes; replay on resume is 1.2 s per 59 MB. Fix: seek from the end.
8. **throughput.** p50 1.3-2.0 ms, p99 4.5-7 ms for the spine line alone on a shared 4-core box, plus the world step; the budget is 2 ms, so v0 does not hold 500 Hz.
   Measured under load: reflex round trip 1.5 ms, of which up to 1.0 ms is the `threading.Timer` created per call; log append 0.4 ms; JSON
   codec 0.2 ms. Fix: one watchdog thread or `select` timeout, keep the log file open.
   Real-time run (wall clock, lock held, seed 1): hh answered only **43.6 % of ticks** (218 Hz), yet 99.4 % of commands were fresh and the robot
   **still stood at 17.49 s**; the skill tolerates 218 Hz. The bets did not: `expect {t: t+1}` was falsified **6,060 times** by hh's own delay.
   At v0's wake rule that is 6,060 wakes about the harness, none about the robot. Tick-exact expectations need a time tolerance (`t >= ...`).
9. **mind command.** An argument longer than a file name crashes hh (`OSError: File name too long` in `_absolute_file_args`).
