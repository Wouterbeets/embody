# Can local search and a sleeping mind share a service?

Yes, with **zero kernel changes**. On 301–303, each arm received the same
538,849 arrivals. Means over seeds; misses, wakes and USD are totals:

| Arm | Normal | Drift | Shock | Fault | Overall | p95 ms | Misses | Wakes | USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| llm_only | 1.0000 | .8626 | .4743 | .7737 | .7620 | 38.7 | 128266 | 9 | .16327 |
| evo_only | .9882 | .9922 | .7913 | .6475 | .8418 | 36 | 85257 | 0 | 0 |
| dual_stack | .9882 | .9922 | .7913 | .8137 | .8873 | 38 | 60735 | 4 | .10650 |

Dual won all three, but the causal story is narrower. Exploration cost
1.2 points in normal operation. LLM-only left total caps at 18 on two
shocks (knee 14) and never reached the recovery threshold there. Fixed
caps with scripted failover actually scored .8374 overall. Evolution reached
the shock threshold in 37/21/24 windows with or without the mind. Dual's
one capacity wake changed only the unused fallback. Both live minds fixed
all three routes in nine windows. Repeating the same seeds without `--live`
reproduced **every dual phase metric** for free. Install a failover reflex
for this known incident; test the model on unfamiliar repairs before
claiming a premium. Three seeds and one model draw per wake are a pilot.

From the repo root, with `self`, Python 3.10+ and Go on PATH:

```sh
python3 -B -m unittest discover -s bench/evo_slot -v
python3 -B bench/evo_slot/run.py --out /tmp/script.json
python3 -B bench/evo_slot/summary.py bench/evo_slot/live.json
```

The first two commands use scripted minds. The last reads the saved experiment.
For a **paid** repeat with OpenCode and Bedrock credentials:

```sh
python3 -B bench/evo_slot/run.py --live --seeds 301 302 303 --out /tmp/repeat.json
```

`run.py` builds the actual checkout, boots a fresh body per arm and seed,
and checks the wake/sleep counts against its event log. `agent.py` sets up
the commands, reads `embody state --raw` on a real warm wake and gives
Sonnet the delayed incident sample. The model selects a constrained policy,
not arbitrary code. The adapter validates the answer, renders the revised
dispatch reflex, calls `embody apply`, then `embody sleep`. The scripted
mind does exactly that with a simple failover rule and unchanged caps.
The rule is a useful control: this fault needs a route edit, but it does
**not** establish that a language model is necessary to make one.

## What runs

`service.py` is a discrete-time simulation, not a network benchmark. It
draws arrivals and lognormal work independently of control, even for requests
it will reject. Each millisecond, three bounded FIFOs admit requests, feed
workers up to the selected concurrency caps and share a contention penalty
based on total active workers. Cap reductions do not cancel running jobs.
Queues and workers survive window boundaries. Each of four unannounced
segments lasts 120 × 240 ms:

1. Similar loads and service distributions.
2. Demand shifts toward pool 0 as service work rises continuously.
3. Pool 1 becomes busiest and the shared concurrency knee drops from 19 to 14.
4. One seeded east endpoint returns errors for **every** arrival before
   admission. Caps cannot change that. West is available only after an
   upstream failure, and only the mind can rewire dispatch. Both LLM arms
   have that same restriction.

All arms start at `[5,5,5]` on east. `llm_only` uses dispatch alone;
`evo_only` adds `learn` and disables the mind; `dual_stack` has both, with
the model's caps acting as defaults. The same alert rule asks for help on
upstream errors or 14 consecutive samples below .78 (35-window cooldown
for capacity alarms). At most two capacity alarms and three total wakes;
25 seconds per OpenCode call. A failed call leaves the previous policy in
force and is recorded, never silently replaced by the scripted policy.
OpenCode costs are estimates, not invoices. A missing cost is unknown.

The world waits at an alarm for the mind to finish, then enforces a fixed
six-window deployment delay in simulation time. This controls for network
jitter; actual seconds for inference and apply are reported separately.
It does **not** test a service continuing to take traffic during inference.
Scripts and live models see no phase, future arrivals or seed in the sample.
Development used seeds 7–9. Live outputs are stochastic even on paired inputs.

## Why no kernel change

`control.py` runs a synchronous resident JSONL `(1+1)` evolutionary search
on `# owns: tune`. A child holds, changes one cap, transfers capacity toward
loss or explores a reduction. Fitness ages; sustained degradation invalidates
old comparisons, and broad collapse triggers multiplicative backoff. This
is a service heuristic plus selection, not Hydra's swarm or a proven optimum.
Synchronous delivery makes the exposure boundary reproducible. Async would
require measuring actual dwell time; it buys little for a three-integer update.

`# after: tune` consumes the selected frame. A version issued at t is t+1,
valid through t+1 inclusive; dispatch clamps to 2–10 or falls back to the
installed defaults with version zero. The real-loop test deliberately latches
a stale frame with `# every: 4` and checks that only two exposures survive.
The lease protects stale data, not a blocked synchronous process.

The world echoes actual version, route map, caps, window, sample count and
outcomes three ticks later. Only arrivals in the middle 160 ms train search:
one deadline of washout and one of follow-up. This keeps each measured
request under a single frame; indirect backlog effects can persist. Search
matches the issued version and vector once, expires pending entries, and
resets fitness across route changes. The progress bets are liveness checks,
never fitness. Neither the clock units of a lease, the safe cap envelope,
nor which requests saw an act can be inferred from winning a slot.

## Reading the results

All offered requests count in the final score, including window edges and
rejects. A miss is any failure to complete within 40 ms, including rejects
and upstream errors. Subtract those two disjoint counts for pure timeouts.
p95 is nearest-rank latency **among successes**; high loss can make it look
better. Recovery is the start offset of the first five-window block with
pooled score ≥.80 within a phase, or null. It can precede route repair or
be transient. `repair` is the first actual switch relative to fault onset.
Multiply offsets by .24 for simulated seconds. Summary rows average scores
and p95s across seeds and sum counts, costs and wall seconds. `live.json`
retains per-phase counts, per-wake evidence, choices and usage.
