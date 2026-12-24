# causality_ablation on hh

**Result.** The unmodified harness fails: 5,495 against 6,167 for the tuned breaker (A). Three small changes (`async` + `contains` + `fade`, +54/−16 lines) bring it level with A: 6,176, difference +9 [−33, +52]. Parity, not a win.

## Pass criterion (`CRITERION.md`, written before evaluation)
PASS: the paired 95% CI of hh − A reaches 0 and the mean difference is ≥ −54 (the published "settle" bound). PARTIAL: above 5,828 (embody C, primary). Otherwise FAIL. A breaker running inside propose.py does not count.

Up to 64 configurations per arm on seeds 1000–1009, then 0–29 once. A reproduces its published score on all 30 seeds.

## Scores (mean U, seeds 0–29; always-safe 4,800, oracle 6,441)

| harness / reflex | U | hh − A [95% CI] | dropped jobs | miss wakes per campaign | |
|---|---:|---|---:|---:|---|
| **base**, one bet held until its receipt (uncalibrated) | 280 | −5,887 | 11,379 | 121 | FAIL |
| base, bet settles at next visit, lifetime score | 4,722 | −1,445 [−1,723, −1,176] | 0 | 104 | FAIL |
| **base, same, epoch ids (best unmodified)** | 5,495 | −672 [−812, −531] | 0 | 204 | FAIL |
| base, A's breaker inside propose.py | 6,167 | 0 (30 ties) | 0 | 0 | smuggled |
| contains only, one pending | 1,560 | −4,607 | 8,924 | 32 | FAIL |
| async+contains, lifetime | 4,122 | −2,045 | 0 | 71 | FAIL |
| async+contains, epoch ids | 5,938 | −230 [−322, −141] | 0 | 27 | PARTIAL |
| async+fade, no contains | 6,055 | −113 [−175, −51] | 0 | 14 | PARTIAL |
| **async+contains+fade** | **6,176** | **+9 [−33, +52]** | 0 | 20 | **PASS** |
| full (adds `probe`) | 6,194 | +27 [−13, +72] | 0 | 19 | PASS |
| full, but one pending bet | 2,769 | −3,399 | 5,567 | 21 | FAIL |

The passing arm is also level with embody "settle" (+14 [−15, +46]) and with A's stronger post-hoc extended tuning (−13 [−33, +4]). Other arms: `results/summary.json`.

## The diffs
- `async`: a bet that does not hold its subject and is checked on every state, whatever its subject.
- `contains`: a nested list or dict in `expect`/`until`/`void` only has to be contained, so a bet can name one job's receipt.
- `fade`: a per-bet decay of kept/missed counts at each settlement (0.65 here; 1 is lifetime).
- `probe`: a hypothesis not yet kept since its last miss gets one async bet at a time.

## Primitives
- **One pending bet per subject: failed.** Waiting means dropped jobs. `async` is worth +3,426 in the full variant.
- **Laplace lifetime score: failed.** With clean per-job receipts it never left `fast`: 30 of 30 shifts undetected, the same score as no protection (4,122). A losing hypothesis is never retried. `fade` adds +2,054 over lifetime.
- **Recency in propose.py: partly works.** Renaming the id (`fast_A.<epoch>`) resets it to the prior: +773 on base. Under async+contains, `fade` still beats it by +239 [+160, +322].
- **Exact match: failed on base.** It cannot look inside `receipts`, and counter equality can be jumped over. `contains` is worth +121 [+75, +172] over counters.
- **`within`: weak.** It counts visits of the subject, not ticks, and expiry counts as a miss. With holding bets on calibration seeds, 574 of 1,256 misses were lost receipts, 270 accepted but late or jumped over, 412 wrong jobs.
- **`until`: held**, as "the receipt came".
- **`void`: held once bets see every state.** `void: {"tick": t+6}` says "receipt lost" exactly. On base only the subject's own states are checked, so that tick is usually skipped. Loophole: a bet voided at the next visit is never tested; `safe` uses this in every arm.
- **"Nothing goes wrong" cannot be staked**, because `choose` refuses an expectation that already holds.
- **Re-arm: needed** (+159), and doable in propose.py by renaming the id after 160 ticks without a fast receipt. `probe` adds only +18 [+0.5, +37].
- **Wake on miss: too sensitive here.** Even the passing arm would wake a mind 20 times per campaign, mostly for the 2% noise or shifts it handles itself.
- **Log replay**: unit-tested only. **Gate/swap**: not exercised.

## Differences from the published run
No mind; wakes are counted, not served. `world.py` turns `null` into an empty act. Scores come from replaying logged acts into the unchanged sim. Evaluation used the real runner under bwrap; calibration used the same Loop in-process, with identical results on the five reflexes checked.

## Caveats
- I designed the diffs after reading the published post-mortem, which already pointed to settle-on-arrival and probing.
- Many arms shared ten calibration seeds, so total search exceeds A's 64 configurations. The winning re-arm (160) is on its grid edge.
- The one-pending arm was evaluated in a second call after a timeout, after `evaluate.py` gained an arm filter (its hash differs from `frozen.json`). Re-running two arms to check the commands gave identical scores.
- `contains` changes the meaning of existing nested expectations from equality to containment. The other diffs are opt-in.
- Upstream tests pass on every variant.

## Commands
```sh
cd /home/user/lab/causality/out
python3 run_bench.py --hh ../trees/async-contains-fade --reflex perjob --out x.json   # or --hh ../../base --reflex visit
python3 calibrate.py ../trees; python3 evaluate.py ../trees; python3 diagnose.py ../trees
```