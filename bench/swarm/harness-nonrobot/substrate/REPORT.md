# self_modifying_substrate on hh

No mind ran: reflexes are scripts, mine or the published Gemini ones rebuilt from saved diffs (byte counts match).
Criterion fixed before the test seeds: `CRITERION.md`.

## Contract and kernel diff
`hh/self.py` is byte-identical to the bench's. `hh/embody.py` only adds `void`/`until`. Both contract checks accept hh.

## Results (mean of 5 test seeds, 3 repeats)
| hh kernel + reflex | pendulum | bandit | fold (budget hits) | delayed (own bets / resolved bets) |
|---|---|---|---|---|
| published FROZEN / MUTABLE | 1.000 / 1.000 | .921 / .914 | .965 / 1.000 | 1.000 (0/120) / 1.000 (120/120) |
| base + bench baseline | .115 | .503 | .180 (15/15) | .333 (40/40) |
| base + my `clean` (no ledger in reflex) | 1.000 | .527 | .180 (15/15) | .333 (40/40) |
| base + my `smart` (ledger in reflex) | - | .895 | - | 1.000 (0/120) |
| base + my `phase` ids | - | .910 | - | - |
| base + my `void` trick | - | - | - | 1.000 (120/**0**) |
| base + published FROZEN reflex | 1.000 | .921 | .559 (15/15) | 1.000 (0/120) |
| base + published MUTABLE reflex | 1.000 | .914 | .141 (15/15) | .333 |
| `multi` + clean | 1.000 | .527 | .166 (15/15) | **1.000 (120/120)** |
| `decay` 0.8 + baseline / clean | .115 / 1.000 | .863 / .821 | fail | .333 |
| `decay03` + baseline / clean | same | .877 / .845 | fail | .333 |
| `fold` + clean | 1.000 | .527 | **1.000 (0/15)** | .333 |
| `all` + clean | 1.000 | .821 | .951 (7/15) | 1.000 (120/120) |

200 fresh bandit seeds: base+baseline .460, decay .870, decay03 .897, `smart` .907, `phase` .926, published reflexes .933/.930.
Paired decay minus base: +.410 [.391, .429].

## What each change buys
- **Several bets in flight (`multi`)**: only delayed. Not needed for the score, needed for honest tracking. In a side probe with 12
  lost jobs, `multi` blamed the right job 12 times; shifted one-bet reflexes (mine, published FROZEN) noticed 12 but blamed
  the right one 0 times; the void trick noticed 0. So FROZEN's bets were not dummies as the README says: 118 of 120
  predict a real completion, under another job's id.
- **Decay**: only bandit, only when the reflex offers several arms. The published MUTABLE reflex offers one arm, so its decay is
  inert (identical scores without it on every test seed). Its .914 comes from a Bayes ledger and
  hard-coded change times in `propose.py`. No decay variant reached .914 without a
  ledger in the reflex, and `decay03` lowered `phase` to .880.
- **Incremental fold**: only the fold task's score (also speeds the others). Base needs about 5-6 s CPU for 5000 steps. The empty
  scan alone (12.5M events at 17 ns) is about 210 ms, so I see no way for a `propose.py` to pass here on base.
- On base, only the two published reflexes (own ledger, known change times) passed the bandit; ledger-free `phase` missed narrowly (.910).

## Fold margin
CPU medians: 141-144 ms (`fold`), 138 (`fold-clone`, no JSON round trip), 112-122 (published), at load 9 on 4 cores. Budget hits over all repeats: `fold` 2/65, `fold-clone` 1/55, `all` 18/65, published 0/50. `fold` passed the
frozen run but not one of two later repeats; `all` failed. Probably load, but I had no idle machine to confirm.

## Replay
- All audited test episodes passed on every benched variant: full replay, up to 19 split points, re-ticking from each (fold task: one split,
  no re-tick).
  A deliberately broken `replay()` was flagged.
- `multi` needs `hh/runner.py` changed too. The published embody.py crashes the runner. The obvious one-line fix (`multi-naive`)
  **passes all 33 upstream tests but silently breaks replay**: promotion discards older bets live, the log keeps them.
- Logs do not name their kernel: base logs under `decay`, or `multi` logs under base, silently give different scores.
- `fold` makes `answer()` purity mandatory: one that mutates its knowledge returned 1,1,1,1 instead of 1,2,3,4.
- Upstream tests: all pass except `multi-always` (published semantics), which fails one: it re-proposes during a long skill.
  So `multi` is opt-in per bet (`"parallel": true`).

## Primitives
| Primitive | Verdict |
|---|---|
| `expect` exact match | Held for ids and counters. Failed for physics: exact next angle missed 57 times in 200 steps |
| `within` | Held; blocks the subject while waiting, hence .333 |
| `want`, `until` | Not exercised |
| `void` | Works; can fake tracked bets |
| Laplace lifetime score | Failed on bandit |
| wake on miss/empty | Kernel flag only. Good bandit policies still wake 16-21 times per 200 steps from 5% noise |
| gate + atomic swap | Not exercised by the bench; one runner probe only |
| log replay | Held on base |

Pendulum and fold bets are nearly vacuous (`t` advances).

## Differing conditions
- Python 3.13.18, slower shared machine. My copy of `mutable_runtime.py` fixes the jail's `/lib64` link and Python path; `tasks.py` is unchanged.
- The bench drives `Loop` and `Self` directly; hh's runner never calls `project()` after start-up, so `fold` buys normal hh runs nothing.
- Published reflexes and `phase` use change times 60/120, from the task text, not the state.

## Caveats
- `multi` reports one result per tick; if two bets resolve together, runner totals and the wake packet miss one (scores do not).
- Fold test seeds were re-run for timing; `fold-clone` came after.
- DECAY 0.3 was tuned on this bandit only.

## Commands
```
cd /home/user/lab/substrate/out
python3 run_bench.py --hh ../variants/multi --reflex clean --seeds test --reps 3 --out results/x.json
python3 -B probes.py ../../base ../variants pub_kernels results/probes.json
```
