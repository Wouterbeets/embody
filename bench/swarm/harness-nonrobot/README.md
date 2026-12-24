# The hypothesis harness on the older non-robot benches

Three harness versions, same benches, same seeds:

- **base**: hypothesis-harness `33fc508`, unmodified.
- **main**: `d84542a` (pull request 1 merged: ranges, steer, hold, fading scores, familiar misses ignored).
- **flight**: main plus the four small patches in [`cross/diffs/`](cross/diffs): nested values in a bet, several open bets, no timer thread per call, and `alarm`.

No language model ran: every mind here is a script and Claude wrote every reflex, so nothing below says how well a live mind would do.

## Which version passes which bench

| Bench and criterion | Published | base | main | flight |
|---|---|---|---|---|
| **Causality ablation**, utility; pass = level with the tuned breaker, 6,167 | embody 5,828, later 6,162 | 5,495 **fail** | 5,779 **fail** | 6,122 **pass**, narrowly |
| **Evo-slot**, score; pass ≥ .8823, given computed yes/no fields | .8873 | .8885 pass | .8885 pass | .8885 pass |
| **Evo-slot**, bet written directly on "score at least .78" | not tried | .8418 **fail** | .8418 **fail** | .8885 **pass** |
| **Field**, loss (lower is better); pass ≤ 188.3, harness chooses between two rules | 559.7; adaptive rule 171.2 | 374.8 **fail** | 178.3 **pass** | 178.3 **pass** |
| **Field**, a scripted mind chooses the rule | not tried | 180.8 pass | 194.6 **fail** | 180.8 pass (with `alarm`) |
| **Hydra** tier 1, 128 organs; pass ≥ .6455, reflex does its own choosing | swarm .907 | .929 pass | .929 pass | .929 pass |
| **Hydra**, harness chooses among 3 models | not tried | .593 **fail** | .917 **pass** | .917 **pass** |
| **Hydra**, harness chooses among 14 gains | not tried | .417 **fail** | .653 pass, narrowly | .653 pass, narrowly |
| **Secmon**, 5 ms limit, unpaced; pass ≥ 90% of the world's oracle (2,012) | live models only, not comparable | 1,866 pass | 1,850 pass | 1,866 pass (with `alarm`) |
| **Secmon**, paced at 100 events/s, 3 s mind | same | -554 **fail** | -554 **fail** | -554 **fail**; needs `secmon/diffs/async.diff` (1,489, pass) |
| **Substrate** bandit, simplest reflex | .338 baseline | .503 | .880 | .880 |
| **Substrate** delayed jobs, each bet on its own job | 1.0, with 120 of 120 tracked | .333 **fail** | .333 **fail** | 1.0 **pass**, 120 of 120 tracked |
| **Substrate** fold, 200 ms budget | .965 / 1.0 | .18 to .71 **fail** | **fail** | **fail**; needs `substrate/diffs/fold.diff` |
| **Pantheon**, **Zomboid** | | not run | not run | not run |

Causality against the breaker, paired over 30 seeds with a 95% interval: base -672 [-815, -526], main -388 [-483, -293], flight -46 [-101, +11]. The limit set beforehand was a mean of at least -54 and an interval reaching 0. This is parity at best, never a win.

## Primitives

| Primitive | Verdict |
|---|---|
| Exact `expect` | Holds for ids and counters. Fails for thresholds, nested values and exact physics. main fixes top-level ranges only |
| Lifetime scoring | Fails wherever the world changes (causality, field, hydra, bandit). Fading scores fix the last three and are the largest single gain |
| One open bet per subject | Fails when outcomes arrive late. With main and nested values, one open bet gives 2,297 on causality; several open bets give 6,122 |
| `within` | Works as a deadline, but blinds the reflex to that subject while waiting |
| `until`, `void` | Work, used on causality only. `void` can also hide a bet that is never tested |
| `want` | Works as a prior |
| Wake on miss or empty | Finds real changes quickly, wakes far too often on noise |
| Ignoring familiar misses (main) | Cuts wakes, but sleeps through some that matter: see below |
| Gate and swap | Held. A swap erases what the reflex had in memory |
| Log replay | Held on every version tested. A log does not say which harness version wrote it |

## Three problems in main

1. **It sleeps through misses that matter.** Field with a scripted mind: 194.6 against 180.8 for base, difference +13.8 [+6.7, +22.0], a pass turned into a fail. Secmon: 1,850 against 1,866, three of twelve seeds lose 65 points. The `recent` patch alone reproduces base on both; the `surprise` patch alone is worse still (253.2 and 1,314). `alarm` in flight, a mark on bets whose every miss should wake, restores both scores.
2. **A bet still cannot look inside nested values**, so `{"echo": {"score": {"min": 0.78}}}` never holds and wakes the mind on nearly every step.

3. **The world waits while the mind works.** In the paced run the world does not wait back: lag drops the acts, which causes breaches, which cause more wakes (45 in base, 30 in main and flight). All three end at -554 on four seeds. `secmon/diffs/async.diff`, built on base, lets the reflex keep running during a wake and scores 1,489 on eight seeds, 74% of the oracle (pass was 50%, and beating the simple policy on every seed). It is not in flight.

## What did not run

- **Pantheon** is a pair of language models supervising a running embody agent. It has no score of its own and no signed-in model was available. `cross/green_red_probe.py` only asks whether the harness notices its "bets fine, progress stalled" case: a bet on the clock never wakes, and a separate bet on progress does. That is a probe, not the bench.
- **Zomboid** needs the game, a server and a live model.

## Read this before quoting

- main and flight were run on evaluation seeds that earlier variants had already seen. flight was designed after those results. main was not tuned on any of these benches.
- Causality parameters for main and flight were chosen on seeds 1000 to 1009. The chosen re-arm value is inside its grid; the chosen `safe` priority is on the edge of its grid.
- Secmon's published scores came from live models on a wall clock and cannot be compared with these.
- Under the 0.5 ms limit, eight seeds: 1,854 base, 1,806 main, 1,854 flight, with 98, 121 and 23 late answers. Timing depends on machine load, and base has landed on both sides of the pass line.
- Hydra scores were run in-process; six paired runs through the real pipes matched exactly.

## Rerun

Each bench folder has a `REPORT.md` and a `run_bench.py --hh PATH_TO_HARNESS --out FILE.json`. `LAB=... cross/jobs.sh LABEL PATH` prints every command of the comparison. Scripts default to this layout: `LAB/<bench>/out/` for each folder here, with the benches of this branch at `SCI_BENCH`. Hydra's world server must be built first with `hydra/bridge/build.sh`.
