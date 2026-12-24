# unitree_g1 on hh (29 motors, 500 Hz, 6 ms latency, slew clamp, back-EMF, 5 s fall cool-down)

Same adapter, runner, mind and rules as `../floor_to_sprint/FINDINGS.md` (read that first; the primitive findings there apply here too).
No camera image, no `retina`; the overhead markers are the bench's own noisy telemetry. Harness v0 only. The mind had `metis.md`, as the original
`metis` arm did. I read `world.py` (telemetry, latency, slew, cool-down code) to write the adapter, but not the XML, `model.py` or the permutation.
As a language model I also know the public G1 in general terms, as the original mind did; joint families were inferred from the
telemetry's own ratings and stops. The adapter copies the bench folder to the jail's /tmp because the bench writes its scene XML next to the assets
(`--world-overlay` failed here: this bwrap is too old for `--overlay-src`, and hh reported it only as `steps=0`, exit summary normal).

## Results (lockstep, simulated-time watchdog, 60 s simulated per seed)
| v0 + body | seed | `stand` cleared at | max hold s (stage ends at 3) | uptime % | falls/recov. | wear % | kept/missed | fresh cmd % | p50/p99 ms per tick | log MB |
|---|---|---|---|---|---|---|---|---|---|---|
| r1, 60 s | 1 | **30.46 s** | 3.0 | 26.05 | 3/2 | 11.6 | 30035/28 | 100.0 | 2.356/9.695 | 174 |
| r1, 60 s | 2 | did not stand | 1.71 | 9.97 | 3/2 | 11.5 | 30032/34 | 100.0 | 2.415/10.282 | 172 |
| r1, 60 s | 3 | **24.76 s** | 3.0 | 25.06 | 2/1 | 7.8 | 30038/25 | 100.0 | 2.097/8.78 | 175 |
| r1, 60 s | 4 | **19.26 s** | 3.0 | 18.38 | 2/2 | 7.7 | 30040/31 | 100.0 | 1.752/6.921 | 174 |

3 of 4 seeds cleared `stand`; seed 2 **did not stand** (best 1.71 s in four get-ups). Every seed fell at least twice and got itself up again without a wake or
a reset. Parameters tuned on seed 1; seeds 2 and 3 were used to make the identification independent of motor numbers, and all four were rehearsed once
in-process with the same frozen parameters (the harness runs reproduced the rehearsals tick for tick). `body/s2_getup` (r2) adds only the "sitting counts as fallen" check
and was not run through hh; the table is `body/s2_getup_r1`.

Published, real time, one live run of 131 min each, seed 1: `fresh` stand at 121.8 min (longest stand 3.24 s, 44 falls, wear 152.9 %);
`metis` stand at 121.8 min (longest 100.12 s, 5 falls, wear 20.7 %); `tree` 0.60 s in 72 min.
**The times are not comparable**: here all practice was offline, on seed 1, with fresh supine restarts: up to ~220 robot-min of parameter
search (an upper bound: episodes that fell ended early) plus ~20 robot-min of rehearsal, i.e. more robot time than the published runs.
`max_stand_hold_s` stops counting at 3.0 because the bench leaves the `stand` stage there. The longest continuous stand seen was about 9 s (rehearsal);
the balance is **not** rock solid, the robot falls and gets up again. Walking was not attempted.

## System identification
Families from rating + stops (hip and shoulder rolls have mirrored stops, which gives their side away); sides from one pulse per motor in 13.6 s:
big joints by which marker leaves its place, ankles and wrists (which hardly move a marker) by which leg's or arm's *known* joints feel the
reaction in `dq`; waist roll/pitch from chest IMU against pelvis IMU. Against the truth, after freezing: **25/29 fully right on all 4 seeds, side
right on 29/29**; the 4 wrist pitch/yaw motors were told apart by side only (their pulses are within marker noise) and I did not claim more.
Bets here were poor judges: 17 of 29 pulses lost their first claim on seed 1: 11 because the guess was the wrong side, 6 because the
threshold was wrong, although the map built from the same data was right. The reflex cannot see the size of a miss, only the mind can.

## What the pulses paid for later
Tuning alone stalled for up to ~65 robot-min on a chattering stance. The pulse log gave the effective inertia of each joint (tau/ddq: ankle
0.016 kg m2), hence the largest damping that 6 ms latency + 2 ms sampling tolerates (~1.0 N m s/rad; I was using 1.5). Fixing that, using the
heading from the hip axis (the kip-up yaws ~55 deg), and lowering trunk feedback (28 Hz pelvis limit cycle at 13 rad/s) gave the first 3 s stand.

## Primitives, only what is new against the 18-motor body
1. **expect**: one-step joint prediction rms 0.0021 rad; exact match 1.9 % per joint, 0 % for 29; tolerance +-0.005 -> 208 false misses/s,
   +-0.008 -> 2/s, +-0.010 -> 0.1/s. The tolerance has to grow with the number of joints in the bet, so a conjunction needs per-key tolerances.
2. **until + hold after a fall**: `until {down}` already true at placement = instant miss, and the body offered the same bet again: 777 misses
   (777 wakes in v0) in 15 s on the floor. Partly my body's bug (it had no "I fell" branch), but `choose()` refuses a bet whose `expect` already
   holds and accepts one whose `until` already holds. Fix: refuse (or do not score) a bet whose `until`/`void` holds at placement.
3. **Laplace score as memory of a strategy**: after the fall branch, `kip` ends at e.g. [5, 2]; with a single strategy the score changes
   nothing. A second get-up for the prone pose would need the score per *situation*, not per id.
4. **log**: 174 MB per simulated minute. **throughput**: p50 1.8-2.4 ms, p99 7-10 ms per tick: 0.5-0.7x real time.
5. **The slow layers survive the noise, the fast one says nothing**: `kip:*` and `hold3s` misses were all real events (falls, failed kips), none
   was noise; `balance` (`upright` every tick) missed once per lost stand. About 5-8 real misses per minute here are what a wake is for.
