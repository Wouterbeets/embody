# Hydra x hypothesis-harness

**Pass criterion** (CRITERION.md, written before any hh run on seeds 101-105): Tier 1, 128 organs, mean >= cut + 0.25, the bench's `wall_proven` rule. cut re-ran at 0.3955, so the bar is **0.6455**. No mind; wakes are only counted.

## Reference (published tournament, this machine)
The repo publishes no evaluation table, only joint dev scores. All four match to 3 decimals: XCS .331, SPSA .566, Thompson .397, field .296. Eval, 128 organs, Tier 1 / Tier 2: cut .396/.235, monolithic .195/.175, periodic .417/.417, oracle 1/1, es_spsa .862/.273, swarm .907/.624. `wall_proven`=1 in both tiers.

## Tier 1, seeds 101-105, 128 organs
| reflex | chooses | base | recency | forget | ledger | recency-forget |
|---|---|---|---|---|---|---|
| pair_self (one bet) | no | **.929** | | | | |
| spsa (port, one bet) | no | **.862** | | | | |
| pair_prior (want = plausibility) | want does | **.928** | | | | |
| family: bank / tracker / mirror per organ | yes | .593 | **.916** | **.909** | **.913** | **.912** |
| grid: 14 gains per niche | yes | .417 | .634 | .643 | .609 | **.663** |
| gridnear: 17 gains, want by nearness | yes | .377 | .533 | .596 | .595 | **.715** |
| pair: two roots, equal want | yes | .416 | .586 | **.724** | **.757** | **.833** |
| bank: frozen + neutral | yes | .364 | | | | |

Bold passes. Per-seed values and paired bootstrap CIs: `results/summary_eval.json`. 16 and 64 organs agree within .02.

**Unmodified hh passes, but only by bypassing its choice rule.** pair_self inverts the public payoff law inside propose.py and keeps its own gain memory; the ledger only records. That is the ledger's job moved into the reflex. It beats swarm on Tier 1 (.929 vs .907).

**The choice rule fails the drift.** base/grid by phase: 1.000 / .166 / .281 / .202. About 100 calibration keeps need about 100 misses to outweigh. recency-forget/grid: 1.000 / .613 / .542 / .486.

**Smallest change:** `recency` (+6/-1 lines) is enough when rivals are models (family). Choosing among raw gains needs both discounts: recency alone (.634) and forget alone (.643) narrowly miss. The old cut ledger is no better than plain discounting on grid (.609). Even so, no choosing variant beats pair_self.

## Encoding and cost
- **One state per organ, subject = organ: works.**
- **Composite act, one bet: cheap but blind.** One model scores the same (.929), but "all 128 keep" held on 27% of ticks, and choosing among whole-body bets fails (.364).

| path, 128 organs | per tick | log |
|---|---|---|
| in-process Loop, one bet / 14 bets | 0.9 / 2.8 ms | none |
| real stdio + bwrap + jsonl, per organ | 52 ms | 182 MB per run |
| real stdio, composite | 2.1 ms | 40 MB |
| published swarm / cut (Go) | 0.026 / 0.007 ms | none |

The full stdio path **is usable offline**: 128 x 3,200 took 167 s (seed 101). Ceiling ~19 Hz. **The table above was run in-process**; six paired stdio runs matched in-process exactly on score, wakes and kept rate.

## Primitives
- **Exact-match `expect`: held, with a trap.** `choose` drops a bet whose expectation already holds, so `{"kept": true}` is refused after every success (.530 vs .928, one dev seed). Adding the next tick number fixes it.
- **`want`: held** as a prior (pair_prior .928 vs pair .416).
- **Laplace lifetime score: failed** under drift and reversal.
- **Wake on miss: failed as a signal.** The best reflex would wake 12,493 times per run, on 2,345 of 3,200 ticks, 3,558 of them in the no-wake phase. `surprise-wake` at 10 bits: 329 (57 in the last phase), same score. Default is 0 bits, since upstream tests require a wake on the first miss.
- **Log replay: held.** Rebuilt scores equal live ones in every stdio run, including one on recency-forget.
- **`within`:** only a one-seed probe. While a bet is pending the organ gets a null act, so >1 costs control here.
- **`until`, `void`, gate and swap: not exercised.** Calibration is shown once, at t=0, so a body swap would erase the reflex's gains.

## Tier 2 (dev seeds, 64 organs; not run on evaluation seeds)
Nothing approaches cut + .25 (~.48): base pair_self .323, spsa .275, family .243, grid .231. recency-forget hurts grid (.170). Shared four-organ reward breaks payoff inversion and per-organ credit. Swarm's link fitting was not ported.

## Differing conditions and caveats
- Reflexes are Python and written by me, not by a mind; spsa's random stream differs.
- Reference runs needed one environment change: installed `self` 1.4.0 fails the repo's version check, so I removed that check in a private copy and skipped TestHydraLedger, which I did not run. World, arms and seeds are untouched.
- Constants were tuned on 31/47/59 at 64 organs. Base grid used 13 points; 17 was .002 better on dev.
- Upstream tests pass on all five variants.

## Commands (from `out/`)
```
sh bridge/build.sh COPY_OF_EMBODY_SCIENCE        # builds the world server
python3 bridge/run_ref.py --out results/ref_eval.json
python3 run_bench.py --hh PATH --reflex grid,family --out F.json    # add --organs, --seeds, --tier2, --stdio
python3 stats.py
```
`bridge/` scripts use absolute paths.
