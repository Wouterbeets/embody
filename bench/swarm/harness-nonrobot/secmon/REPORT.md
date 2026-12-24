# secmon on the hypothesis harness (hh)

**Context.** The secmon numbers in BENCHMARKS.md came from live LLMs on a wall clock. They cannot be reproduced here (no signed-in model), so they are context only. hh is compared with the world's own `noop`, `epoch1_naive` and `oracle` policies on the same seeds. Every mind is a **script** holding pre-written detectors, so (b) measures machinery, not intelligence.

Tuned on seeds 1-4, evaluated on 1001-1012 (paced, latency and long suites: 1001-1008). Criteria are in `PASS.md`, written before evaluation. Numbers: `results/table.txt`.

References, mean score: noop -1265, epoch1_naive -550, oracle 2012.

## Pass criteria, unmodified harness

| Criterion | Result |
|---|---|
| 1. Notice each change within 20 ticks, at most 1 false wake | **Pass.** Worst lag 0 / 16 / 0 ticks for epochs 2 / 3 / 4; 2 false wakes in 12 runs |
| 2. At least 90% of oracle, evidence mind, 5 ms | **Pass:** 1866, 93% |
| 2. Same, 0.5 ms | **Fail, narrowly:** 1790, 89% (machine load ~6). A later rerun at load ~1 gave 92% |
| 3. p99 under 5 ms | **Fail on 2 of 12 seeds** (load ~9-10); median 1.4 ms |
| 3. p99 under 0.5 ms | **Fail:** 0.6-1.4 ms |
| 4. Paced stream with a 3 s mind | **Fail:** -551, no better than naive |

## (a) No mind: does it notice?

| Epoch-1 reflex on input it cannot read | Lag, epoch 2 / 3 (median) | Wakes per run |
|---|---|---|
| returns `{}` | 0 / masked | 2400 |
| returns `{}` once per new shape | 0 / 7* | 47 |
| ignores it, relies on the breach bet | 136 / 130 | 41 |

*Epoch 3 isolated with a reflex that already reads epoch 2. The latency change is caught at lag 0 by betting that `sla_ms` stays put.

Drift is caught only because the reflex admits it cannot read the input. The early epoch-3 wake is for a new log source; the attacks themselves surface only through a breach.

## (b) Scripted mind (unpaced, 5 ms)

- **Evidence mind** (adds a detector only after a breach names that attack): 1866, 6.7 wakes.
- **Eager mind** (adds detectors when the source appears): 2012, equal to oracle, 4.3 wakes.
- A wake costs 100-137 ms, so that one tick's action is dropped. Cost in points for the eager mind: 0.

## What a quiet-stream bet looks like

| Benign tick returns | Wakes per run | Score |
|---|---|---|
| `{breaches_recent: 0}` (already true, so skipped) | 2977 | 2012 |
| `None` | 0, and blind | 2012 |
| `{t: t+1, sla_ms: same, breaches_recent: predicted, ...}` with `act: {"acts": []}` | 1.2 | 2012 |

The dated bet works, but needs a clock in the state, an explicit no-op action, and a reflex that tracks the 50-tick counters.

## Variants

Latency suite: stage-4 reflex, no mind, 0.5 ms, arms interleaved, 8 seeds.

| Variant | p50 / p99 us | Epoch-4 SLA misses | Score, no repeated acts |
|---|---|---|---|
| base | 358 / 800 | 66 | 1887 |
| actfirst (reply, then log) | 309 / 974 | 48 | 1960 |
| **notimer** (`select`, no Timer thread per call; +15/-12) | 168 / 318 | 1.4 | 2009 |
| fast (both, plus tail) | 137 / 260 | 1.9 | 2017 |

`notimer` is the part that matters. Repeating an act while the attacker is still seen is a propose.py-only fix that brings base to 2009. bwrap adds no measurable per-event cost.

Paced: 100 Hz, 3 s mind = 300 ticks, 8 seeds.

| Variant | Score | % oracle | Mind calls |
|---|---|---|---|
| base | -551 | -27% | 44 |
| base + reflex that stops betting on breaches while its acts are dropped | 506 | 25% | 4.2 |
| **async** (`--async-wake`) | 1489 | 74% | 6.4 |

Blocking wakes spiral: lag drops acts, which causes breaches, which cause more wakes. propose.py only softens this.

Log growth: p50 stays flat over 21,600 events (294 to 304 us). `FileHistory.tail` runs only on wakes: 39 ms at 3k events, 2.7 s at 120k. The `tail` diff cuts the long-run wake tick from 273 to 166 ms.

## Primitives

- **expect:** held, with the dated-bet workaround. Cannot say "field exists", "at most" or "never".
- **within > 1:** failed. propose() is not called while a bet is pending, so a 40-tick "no breach" bet hides the stream: 2020 to 931 (seeds 1-4).
- **Laplace scoring:** hazardous. Offering the quiet bet beside the act bet at equal `want` gave **zero blocks** (-1265), because 1/2 loses to a proven no-op. `want: 0.4` on the quiet bet restores 2012.
- **wake on miss / empty:** held. `error` also fired at lag 0 (seeds 1-4).
- **gate + swap:** held unpaced; failed paced until async. Swaps wipe reflex memory.
- **log replay:** Loop restart not exercised. Rebuilding reflex memory from the log gained nothing (1866 either way).
- **until, void:** not exercised.

## Differing conditions and caveats

- Env-var adapter around an unchanged `world.py`; scripted minds; 800-tick epochs, unpaced unless stated.
- Paced: 300 ticks per wake stands in for 50 s at 6 Hz.
- Other agents shared the CPU (load 1-10), so compare latency only within a suite.
- The 0.5 ms variant rerun (`fix_*`) reused the evaluation seeds after seeing the first result.
- Async loses reflex memory gained between the mind's log read and the swap.

## Commands

```
python3 run_bench.py --hh ../wt-base --reflex stage1 --mind evidence --sla 5 --seeds 1001-1012 --out x.json
# paced async: --hh ../wt-async --hh-arg=--async-wake --rate 100 --delay 3 --sla 5
python3 eval.py unpaced|latency|paced|long|fix 1001-1008 && python3 analyze.py
```
Upstream tests pass on every variant.
