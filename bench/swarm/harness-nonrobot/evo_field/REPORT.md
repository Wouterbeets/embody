# hh on `evo_slot` and `field`

All minds are scripts. Eval seeds were run once, after freezing (`CRITERIA.md`, `results/FROZEN.sha256`).

## evo_slot, seeds 301-303
PASS = mean overall ≥ .8823, above evo_only on every seed, repair ≤ 9 windows, ≤ 3 wakes.

| Harness | Reflex | Overall | Wakes (3 seeds) | Verdict |
|---|---|---:|---:|---|
| published | evo_only / dual_stack | .8418 / .8873 | 0 / 4 | |
| stock | `off` (no mind) | .8418 | 0 | reproduces evo_only |
| stock | `alarm_snapshot` (private alarm returns `{}`) | .8873 | 4 | PASS |
| stock | `bet_snapshot` (falsified bets, `flat2` adapter) | .8873 | 5 | PASS |
| stock | `bet_cold` / `alarm_cold` (search lost on swap) | .8885 | 4 | PASS |
| stock | `naive_cold` (bets every window is healthy) | .8474 | 9 | FAIL, never repairs |
| stock | `pred_snapshot` (threshold in `expect`) | .8418 | 9 | FAIL, never repairs |
| `pred` | `pred_snapshot` / `pred_cold` | .8873 / .8885 | 5 / 4 | PASS, no computed keys |
| `warm` | `alarm_cold`, `bet_cold` | .8873 | 4, 5 | PASS |

`off`, `alarm_snapshot` and `bet_snapshot` match the published per-phase miss counts exactly on all seeds.

## field, seeds 17-48
PASS = mean loss ≤ 188.3 and ticks 400-499 ≤ 43.5. Published: evolve 559.69, previous-left 374.66, adaptive 171.19 (29.0 after the switch).

| Harness | Reflex | Loss | 400-499 | Wake events/run | Verdict |
|---|---|---:|---:|---:|---|
| stock | `const` (published reflex set) | 592.28 | 75.3 | 198 | FAIL |
| stock | `rules` (left vs back) | 374.75 | 76.2 | 180 | FAIL, never switches |
| stock | `ctx` (ids per cue context) | 380.62 | 76.2 | 181 | FAIL |
| stock | `audit` (both rules scored each tick) | 366.22 | 76.2 | 362 | FAIL |
| stock | `ctx_epoch` / `audit_epoch` (ids renamed every 100 / 60 ticks) | 261.69 / 194.69 | 54.5 / 39.7 | 110 / 362 | PARTIAL |
| stock | `trust_mind` | 180.84 | 38.5 | 1.8 | PASS |
| stock | `private` (ledger smuggled into reflex) | 171.19 | 29.0 | 80 | does not count |
| `fade` | `rules_fade` / `ctx_fade` | 291.34 / 190.09 | 72.1 / 36.3 | 139 / 87 | PARTIAL |
| `fade` | `audit_fade` | 170.91 | 28.7 | 362 | PASS |
| `also` | `side` | 366.22 | 76.2 | 176 | FAIL |
| `fade-also` | `side_fade` | 170.91 | 28.7 | 80 | PASS, untouched state |

`side_fade` minus adaptive: −0.28 (95% paired bootstrap −1.22 to +0.72). Only `trust_mind` ran a mind; other wake events are would-be wakes.

**Key question.** The stock choice rule cannot re-learn here. Two faults combine: lifetime counts are too heavy after 400 ticks, and only the played bet is scored. A useless rule is still right about 64% of the time, above an untried rival's .5 prior. Fixing either fault alone fails (`rules_fade`, `side`); fixing both matches adaptive.

## Primitives
- **Exact `expect`:** held for counters (`right_ok + 1`) and `errors: 0`. Failed for "score ≥ .78": something else must compute a boolean, or the reflex hides the test and returns `{}`.
- **Already-true filter:** "stays true" bets are refused unless they also name the next `t`.
- **`within`:** held. `within: 13` reproduces "14 bad samples in a row"; "15 successes in 20 ticks" detects the field switch. It blocks its subject, so it needs its own `subject` line.
- **Wake on miss:** held for faults (same window as the published alarm). Failed on noisy single ticks: 151-162 would-be wakes per evo_slot run, and three capped wakes were gone before the fault.
- **Wake on empty:** works, but is the explicit alarm renamed.
- **Laplace lifetime score / `want`:** score failed (above). `want` not exercised.
- **`void`:** held, as an unscored act bet in `audit`. **`until`:** not exercised.
- **One bet per subject:** not a blocker; use a composite act or several `subject` lines.
- **Gate + swap:** held. Syntax error: rejected, next miss re-woke the mind, repair one window late (.8853). Wrong pool: accepted, then falsified and corrected (.8769).
- **Swap and memory:** search state is lost. The mind can rebuild it from the log (`snapshot`), or `warm` does. Preserving it did not help: on 30 extra unpublished seeds (401-430, post hoc), losing it scored **1.35 points better** (CI 0.60 to 2.45). `warm` buys fidelity, not score. Combined with `snapshot`, memory is replayed twice (.8865).
- **Stale bets (bug, not patched):** promotion withdraws only the waking subject's bet. On seed 302 a retired reflex's bet woke the mind 13 windows later.
- **Log replay:** scores rebuilt exactly, including with `fade` and `also`.

## Diffs (`diffs/`, upstream tests pass on each)
`fade`: per-bet recency weight. `also`: a settled bet scores rivals too. `pred`: thresholds, nested subsets. `warm`: a new reflex re-reads logged states. `fade-also`, `all`: combined.

## Differing conditions
Scripted mind; hh replaces embody; no wake counter in evo_slot state. `raw2`/`flat2` send two lines per window; `flat2` adds `errors` and `healthy`. The world waits during a wake; the six-window delay sits in the policy and `run_bench` rejects violations. field uses one composite act; `split`/`trust` add `t` and `shock`, derived from public counters and the act.

## Caveats
Three evo_slot seeds. `trust_mind`'s script knows there are two rules. Epoch results depend on phase; I froze the worst on dev. `trust_mind` parameters were set on dev after the criteria were written. The original embody run would not start (installed `self` too old); published numbers come from its JSON.

## Commands
```sh
cd /home/user/lab/evo_field/out
python3 run_bench.py --hh ../../base --bench evo_slot --reflex off alarm_snapshot bet_snapshot bet_cold --seeds 301 302 303 --out x.json
python3 run_bench.py --hh ../wt-fade-also --bench field --reflex side_fade --seeds $(seq 17 48) --out y.json
python3 analyze.py
```
Worktrees: `../wt-{fade,also,fade-also,pred,warm,all}`; branches in `../hh-mod`.
