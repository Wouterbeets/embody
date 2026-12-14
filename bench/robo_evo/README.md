# Warm repair on a 500 Hz humanoid

From the repository root, with Go, `cc`, `self` on PATH and Python 3.11+
with NumPy and MuJoCo (tested with 4.0.1):

```sh
python -m unittest discover -s bench/robo_evo -v
python bench/robo_evo/run.py --seconds 10 --out /tmp/smoke.json
python bench/robo_evo/run.py --live --seeds 401 402 --out /tmp/paired.json
```

The smoke test uses a known mapping and dev seed 7. Only `--live` calls
OpenCode (standalone, Sonnet-5 on Bedrock, profile `services`, `eu-west-3`).
Allow one wake per enabled arm per seed. Use `--arms evo_only` for the
unattended learner. The runner builds this checkout and `ref_walk.c` in a
temporary directory, runs three isolated bodies concurrently, then advances
to the next seed. No server required. `live.json` records the measured runs.

## Protocol

`physics.py` uses `robo.world.LiveHumanoid` directly over Embody's stdio
protocol, replacing the Unix socket server. Each tick publishes an observation,
accepts commands until the next 2 ms boundary and advances two 1 ms steps.
The first response primes the clock. The world keeps stepping during inference
and apply. A command can be held for three additional ticks before zeroing;
the original 100 ms watchdog still measures command freshness. `free` exempts
motor acts from per-act event persistence. Both reflexes bet on advancing
world time; gait quality comes from measured outcomes, not bet precision.

The scored run lasts 60 seconds. Compress tech reset to 1.5 s. Use separate
seeded sensor and reset noise streams so divergent falls cannot shift sensor
draws. Start with the stock seeded weak knee. Switch to IMU offsets at 7 s,
payload at 17 s, ice at 23 s, shove at 26 s and firmware 2 at 30 s (ice ends).
Short smoke runs move firmware to halfway. No schedule enters the body.
Timing, model responses and trajectories are not deterministic.

All arms reset the same C gait on downtime. A has no slot. B and C additionally
estimate abrupt IMU changes against integrated gyro and recalibrate from the
nominal stand at startup. A one-parent search perturbs shared knee torque
scale by four points and selects on forward velocity minus absolute corrected
tilt over 250 distinct echoes of the candidate. Incomplete blocks are discarded
on lost samples. This heuristic can reward a fast fall. Each frame is valid
for four ticks including its origin. Bad versions, expiry or invalid numbers
give nominal control. Pitch/roll corrections are capped at 0.17/0.12 rad,
knee scale at 0.88–1.12 and motor signals at ±1.

Loss of the flat joint stream gives zero torque. A and C request a single
warm wake. The model sees a real packet from `embody state --raw` and supplies
a path map. Validate shapes and numeric values, embed the map as data in
the motor resident, apply and sleep. `repair_tick` is first decoded new-format
reply, even if down. No fallback to the smoke mapping on live failures.

## Reading the data

* `windows`: one second per row, start tick, upright, versioned and usable
  sample counts, mean accepted trims, first/last version, end x and cumulative
  falls. `recovered` counts tech resets followed by a full upright second.
* `max_x` includes sliding. `progress_m` is signed route progress from the
  stock world. The reference gait has no waypoint planner.
* `latency_ms` is p95/p99 from packet write to decoded reply. `step_us` is
  p95/p99 inside Embody's step trace. Both exclude startup. `late` counts
  replies over 2 ms; `missing` counts observations without replies by shutdown.
  These do not measure hard real-time scheduling jitter. Even zero torques
  can be fresh. Costs are OpenCode event totals, not invoice reconciliation.
