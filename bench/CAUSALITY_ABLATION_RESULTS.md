# Causality Ablation: do enforced bets cause better routing? (Astra 6.3, 3-arm blind)

Date: 2026-12-12. Harness: `bench/causality_ablation/`. Raw per-seed results: `bench/causality_ablation/results.json` (preregistered grid) and `results_posthoc_extended.json` (post-hoc robustness grid).

## Verdict

| question | answer (primary, preregistered) | post-hoc extended grids |
|---|---|---|
| Does bet **enforcement** cause better outcomes? (C − B, only `--bet-policy` differs) | **Yes.** +1,706 U per campaign [95% CI +1,231, +2,180], 20 wins / 3 losses / 7 ties. Concentrated in the shift conditions; on stationary seeds it is −24 [−49, 0]. | Yes: +1,989 [+1,413, +2,570] |
| Do embody's bets beat a tuned conventional circuit breaker? (C − A) | **No. Arm A wins.** −339 U per campaign [−447, −235], C wins 5 / loses 21 / ties 4. | Still no, gap much smaller: −78 [−152, −7]; on multi-shift seeds C is +79 [−7, +155] (not significant) |
| Does embody without enforcement match the breaker? (B − A) | No: −2,045 [−2,606, −1,446]. B is exactly the "no protection" baseline (B ≡ A0 on all 30 seeds). | −2,067 [−2,622, −1,481] |
| Do bets help **on top of** the breaker? (C+CB − B+CB) | **No.** −2.2 [−6.6, 0.0], 29 of 30 seeds tied. | No, slightly harmful: −35 [−73, −1] |
| Is the harness faithful? | Yes: B − A0 = 0 and B+CB − A = 0 on every seed (identical routes, not just identical means). | Same |

In one sentence: enforcing bets is what turns embody's fast reflexes from unprotected (B) into protected (C), and that effect is large and causal, but in this world a well-tuned per-format EWMA circuit breaker with a half-open canary does the same job better, and embody's bets add nothing when layered on top of it.

## After the ablation: settle on arrival, probe on re-arm (13/12, post-hoc)

The two mechanisms below were changed in embody and the primary grid rerun unchanged (same seeds, same tuning grids, same calibration and freeze), on branch `embody/bet-settle`:

- **probe**: a re-armed reflex gets one act, then waits for that bet to settle; a lost probe withdraws it at once. Bets still `at 7`.
- **settle**: the probe, and `fast_X` bets on `by 7`, which settle on the state the receipt arrives on.

| grid | C − A (overall) | C − B | C+CB − B+CB | stationary C | single shift C | multi shift C |
|---|---:|---:|---:|---:|---:|---:|
| primary (before) | −339 [−447, −235] | +1,706 | −2 | 6,630 | 5,796 | 5,058 |
| probe | −259 [−352, −171] | +1,786 | −182 [−263, −112] | 6,487 | 5,967 | 5,272 |
| settle | **−5 [−54, +45]** (16/10/4) | +2,040 | **0** (30 ties) | 6,642 | **6,219** | 5,625 |

With both, embody's bets match the tuned breaker overall, beat it on single-shift seeds (A: 6,190), and cost nothing when layered on it. Probing alone hurts on stationary seeds: a probe that settles at the horizon keeps the reflex off for 7 jobs after each false alarm. Settling on arrival is what makes the probe cheap. The same caveats apply (one designer, synthetic world), and these grids were run after the primary result was known. Raw: `causality_ablation/results_posthoc_probe.json` and `results_posthoc_settle.json`; reproduce with `python3 run_ablation.py --grid probe` or `--grid settle`.

## What was compared

World (`sim.py`): logical-time request–response, 1,000 jobs per campaign (200 warm-up + 800 blind, scored), formats A/B/C uniform. `fast` costs 1 and is right 98% of the time; in a failure regime it silently returns wrong results 85% of the time. `safe` costs 4 and is always right. Validation receipts arrive 2–5 ticks after execution; 10% never arrive (15% on seeds 20–29). Every arm sees the same observation each tick (tick, job, subject = format, queue depth, the receipts that arrived, last fast receipt, per-format accepted/rejected counters overall and for the fast path). No hidden regime state reaches any arm. Common random numbers: a job's format, fast outcome draw, receipt delay and drop are fixed per seed, so arms are paired job-for-job.

Utility (private referee, `referee.py`, blind 800 jobs only): `U = 10·C − 25·F − 5·D − A` with C correct jobs, F silent errors, D dropped jobs, A compute cost. Fast pays off while its error rate is below 3/35 ≈ 8.6%.

Seeds: 0–9 stationary (no shift; punishes paranoia), 10–19 one format fails at t1 ∈ [300, 450] and recovers at t2 ∈ [620, 780], 20–29 two formats fail in staggered windows and recover, with 15% missing receipts. Calibration only on seeds 1000–1009 (3 stationary, 4 single, 3 multi).

| arm | what it is |
|---|---|
| A0 `conventional-no-cb` | always `fast` (diagnostic) |
| **A** `conventional-cb` | standalone per-format breaker (`cb.py`): EWMA of fast-path receipt failures, trip at θ after ≥3 samples, cooldown in ticks, then half-open: exactly one canary job on `fast`, close on its accepted receipt, re-trip with ×2 backoff (cap 400) on rejection, re-probe if the canary's receipt is lost (8 ticks). Tuned on calibration seeds. |
| **B** `embody-observe-only` | `embody run --bet-policy=observe-only`. Reflexes: `fast_A`, `fast_B`, `fast_C` (`# when: format=X`, want 0.9, `# fallback: safe`), each betting that its own job's receipt is not a rejection (`expect rc.<job>!=0 at 7`); `safe` (`# when: always`, want 0.2, no bet); a job-scoped receipt adapter `receipts` (`# sense: always`) that maps each receipt to its job and marks a job whose receipt has not come 6 ticks later as missing (missing counts as not rejected). |
| **C** `embody-enforce` | the same binary, home, reflexes and `limits.json`; only `bet_policy` is `enforce`. Tuned on calibration seeds (`surprise`, `rearm_after`, `strikes`, `safe_want`). |
| B+CB, C+CB | as B and C, but each `fast_X` is also gated (`# when: format=X cb_fast`) by a sense running A's frozen breaker. Diagnostics: they test bets on top of a breaker rather than instead of it. |

Disconnection: every embody agent folder has an `off-mind` file and a `mind` script that only appends to `mind_wakes.log` and exits 1. Across all evaluation runs: 0 mind invocations, 0 `embody.woke`, 0 `embody.failed`, 0 `embody.held`, 0 `embody.unsure`, 0 dropped jobs.

## Why A beats C here (mechanism, from the secondary metrics)

1. **A probe re-opens a whole format, not one job.** After `rearm_after` steps a withdrawn `fast_X` comes back for every job of its format, and its bets on those jobs only settle 7+ steps later. Each failed probe therefore exposes several jobs at 85% error, where A's half-open state exposes exactly one canary. Primary: on average 20.6 fast routes inside a failing window for C vs 5.7 for A; 526 failing-regime silent errors for C vs 146 for A over 30 seeds.
2. **Settlement waits for the horizon.** An `at` forecast settles on the first state of its subject at or after `step+7`, even when the rejection arrived at `+2`. A reacts on arrival. A `hold`, which breaks as soon as it is violated, would be faster, but `owe()` keeps only one owed bet per reflex and subject, so a hold would watch only one fast job in two or three.
3. **False alarms cost C more when its rearm is long.** At a fast reflex's precision of about 0.97, one miss is about 5 bits, so with `surprise` 8 two misses in a row withdraw it, and two consecutive 2% failures do happen on some stationary seeds (3/10 for C in both runs). In the primary run A's frozen breaker (α 0.35, θ 0.45) also trips on two consecutive failures and paid more for it on stationary seeds (193 safe routes on 6 seeds vs C's 91 on 3). In the extended run A's breaker (α 0.2) needs three and made no false fallbacks, while each of C's three false alarms cost more under `rearm_after` 256 (391 safe routes).

Where C does better: requalification after recovery (primary median 10 jobs vs 19 for A; 0 recoveries never requalified vs 3 for A) and, in the primary run, fewer false fallbacks on stationary seeds (91 jobs on 3 seeds vs 193 on 6 for A). Those gains are smaller than the extra exposure during shifts at every failure weight tested (10, 25, 50, 100).

## Threats to validity (read before quoting the numbers)

- **One experimenter built every arm.** The embody arm's reflex graph (per-format reflexes, the receipt adapter, treating a lost receipt as not rejected, the `at 7` horizon) is my design. Another design might change C − A. A is an honest engineer-grade breaker but also mine.
- **Tuning was nominally equal, not effectively equal.** Each tuned arm had a 64-configuration grid on the same 10 calibration seeds. Many configurations produce the same routes: A's grid gave 29 distinct calibration outcomes and C's only 19, because `strikes` (0 vs 5) and `safe_want` (0.2 vs 0.45) changed the outcome in only 3 of 16 (`surprise`, `rearm_after`) cells. Both winners sat on a grid edge (A: θ = 0.45; C: `rearm_after` = 64). That is why I added the extended grids below (A: 31 distinct outcomes, C: 60). They were added **post hoc, after seeing the primary result**, and use only calibration seeds before one blind evaluation. Even there A's best cooldown (400) is on its edge, so A may still be under-tuned, which would widen the gap rather than close it.
- **Evaluation seeds 11 and 21 were run during harness smoke tests** before the freeze, with untuned configurations (to check that it worked and was deterministic). No parameter was chosen from them.
- **Latency is not comparable across arm types.** A0/A time only the in-process decision (µs); embody arms report embody's own `step_us`, which includes senses, IPC to resident Python reflexes, choice and bet settlement (p50 ≈ 0.27 ms, p99 ≈ 0.6–0.8 ms). Runs used 12 parallel workers.
- **"Wake attempts":** with `off-mind` present embody does not call the mind at all, so attempts are not logged as such. I report mind invocations (0) and, as an upper bound on what an attached mind would have heard, surprise withdrawals after the cutoff (C: 103 primary / 46 extended). With no `dt`, every surprise withdrawal pushes the slot signal past `surprise` and so would escalate.
- **The world is synthetic.** An 85% failure rate makes shifts easy to see. Ten seeds per condition give coarse per-condition intervals. B being identical to "always fast" is by construction: B's reflexes have no monitor of their own, which is what lets C − B isolate enforcement.

## Reproduce

```sh
cd ~/embody && go build -o embody .
cd bench/causality_ablation
python3 run_ablation.py --grid primary     # ~65 s on 12 workers: 1,280 calibration runs, freeze + SHA-256, 180 blind runs
python3 run_ablation.py --grid extended    # post-hoc robustness grid
```

Every run is deterministic: repeated runs gave identical routes, and re-running the whole primary pipeline reproduced every number above exactly. The evaluated `embody` binary (SHA-256 below) was built from source identical to commit `b06884d` (`--bet-policy`).

---

# Results: preregistered grid (primary)

## Primary utility U = 10·C − 25·F − 5·D − A (mean per campaign, 800 blind jobs)

| condition | A0 | A | B | C | B+CB | C+CB | always-safe (ref) | oracle (ref) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| stationary (0-9) | 6,654 | 6,610.1 | 6,654 | 6,630.2 | 6,610.1 | 6,603.5 | 4,800 | 6,654 |
| single shift+recovery (10-19) | 3,735 | 6,189.5 | 3,735 | 5,795.9 | 6,189.5 | 6,189.5 | 4,800 | 6,452 |
| multi shift+missing (20-29) | 1,978 | 5,702.2 | 1,978 | 5,058.2 | 5,702.2 | 5,702.2 | 4,800 | 6,216.8 |
| overall (0-29) | 4,122.3 | 6,167.3 | 4,122.3 | 5,828.1 | 6,167.3 | 6,165.1 | 4,800 | 6,440.9 |

References are counterfactuals the private referee computes on the same jobs with the same random draws: always-safe routes every job to `safe`; the oracle sees the hidden regime and routes `fast` only where its true failure rate is under the break-even 3/35. Neither is an arm.

## Paired differences, 95% bootstrap CI (10,000 resamples over campaign seeds), wins/losses/ties

### stationary (0-9)

| pair | what it tests | mean ΔU [95% CI] (W/L/T) | verdict |
|---|---|---:|---|
| C − B | primary: bet enforcement alone | -23.8 [-49.0, +0.0] (0/3/7) | no detectable difference (CI spans 0) |
| C − A | primary: embody bets vs tuned breaker | +20.1 [-2.9, +44.9] (5/1/4) | no detectable difference (CI spans 0) |
| B − A | primary: embody without enforcement vs tuned breaker | +43.9 [+14.2, +76.5] (6/0/4) | first arm better (CI excludes 0) |
| C+CB − B+CB | diagnostic: bets on top of the breaker | -6.6 [-19.8, +0.0] (0/1/9) | no detectable difference (CI spans 0) |
| C+CB − A | diagnostic: breaker+bets vs breaker | -6.6 [-19.8, +0.0] (0/1/9) | no detectable difference (CI spans 0) |
| C+CB − C | diagnostic: adding the breaker to bets | -26.7 [-48.1, -9.1] (0/6/4) | second arm better (CI excludes 0) |
| B − A0 | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| B+CB − A | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |

### single shift+recovery (10-19)

| pair | what it tests | mean ΔU [95% CI] (W/L/T) | verdict |
|---|---|---:|---|
| C − B | primary: bet enforcement alone | +2,060.9 [+1,776.0, +2,336.1] (10/0/0) | first arm better (CI excludes 0) |
| C − A | primary: embody bets vs tuned breaker | -393.6 [-488.5, -301.6] (0/10/0) | second arm better (CI excludes 0) |
| B − A | primary: embody without enforcement vs tuned breaker | -2,454.5 [-2,750.2, -2,125.0] (0/10/0) | second arm better (CI excludes 0) |
| C+CB − B+CB | diagnostic: bets on top of the breaker | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| C+CB − A | diagnostic: breaker+bets vs breaker | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| C+CB − C | diagnostic: adding the breaker to bets | +393.6 [+300.3, +490.3] (10/0/0) | first arm better (CI excludes 0) |
| B − A0 | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| B+CB − A | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |

### multi shift+missing (20-29)

| pair | what it tests | mean ΔU [95% CI] (W/L/T) | verdict |
|---|---|---:|---|
| C − B | primary: bet enforcement alone | +3,080.2 [+2,887.7, +3,311.2] (10/0/0) | first arm better (CI excludes 0) |
| C − A | primary: embody bets vs tuned breaker | -644.0 [-720.1, -568.9] (0/10/0) | second arm better (CI excludes 0) |
| B − A | primary: embody without enforcement vs tuned breaker | -3,724.2 [-3,971.9, -3,530.7] (0/10/0) | second arm better (CI excludes 0) |
| C+CB − B+CB | diagnostic: bets on top of the breaker | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| C+CB − A | diagnostic: breaker+bets vs breaker | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| C+CB − C | diagnostic: adding the breaker to bets | +644.0 [+566.6, +721.2] (10/0/0) | first arm better (CI excludes 0) |
| B − A0 | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| B+CB − A | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |

### overall (0-29)

| pair | what it tests | mean ΔU [95% CI] (W/L/T) | verdict |
|---|---|---:|---|
| C − B | primary: bet enforcement alone | +1,705.8 [+1,231.0, +2,179.8] (20/3/7) | first arm better (CI excludes 0) |
| C − A | primary: embody bets vs tuned breaker | -339.2 [-446.5, -234.9] (5/21/4) | second arm better (CI excludes 0) |
| B − A | primary: embody without enforcement vs tuned breaker | -2,044.9 [-2,605.8, -1,445.7] (6/20/4) | second arm better (CI excludes 0) |
| C+CB − B+CB | diagnostic: bets on top of the breaker | -2.2 [-6.6, +0.0] (0/1/29) | no detectable difference (CI spans 0) |
| C+CB − A | diagnostic: breaker+bets vs breaker | -2.2 [-6.6, +0.0] (0/1/29) | no detectable difference (CI spans 0) |
| C+CB − C | diagnostic: adding the breaker to bets | +337.0 [+229.7, +443.9] (20/6/4) | first arm better (CI excludes 0) |
| B − A0 | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/30) | no detectable difference (CI spans 0) |
| B+CB − A | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/30) | no detectable difference (CI spans 0) |

## Failure-penalty sensitivity (overall, seeds 0-29; arms frozen at the F=25 tuning)

| F weight | A0 | A | B | C | B+CB | C+CB | C − B | C − A | B − A |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| −10 | 5,441.3 | 6,441.3 | 5,441.3 | 6,297.6 | 6,441.3 | 6,439.1 | +856.3 [+610.1, +1,096.9] (20/3/7) | -143.7 [-200.7, -88.5] (6/20/4) | -999.9 [-1,286.5, -704.6] (6/20/4) |
| −25 | 4,122.3 | 6,167.3 | 4,122.3 | 5,828.1 | 6,167.3 | 6,165.1 | +1,705.8 [+1,231.0, +2,179.8] (20/3/7) | -339.2 [-446.5, -234.9] (5/21/4) | -2,044.9 [-2,605.8, -1,445.7] (6/20/4) |
| −50 | 1,924 | 5,710.6 | 1,924 | 5,045.6 | 5,710.6 | 5,708.4 | +3,121.6 [+2,260.6, +3,965.3] (20/3/7) | -665.0 [-862.3, -472.6] (4/22/4) | -3,786.6 [-4,819.9, -2,725.5] (5/21/4) |
| −100 | -2,472.7 | 4,797.3 | -2,472.7 | 3,480.6 | 4,797.3 | 4,795.1 | +5,953.3 [+4,300.6, +7,561.7] (20/3/7) | -1,316.7 [-1,711.3, -930.4] (3/23/4) | -7,269.9 [-9,308.1, -5,204.4] (4/22/4) |

## Secondary metrics (all 30 seeds, blind window)

| metric | A0 | A | B | C | B+CB | C+CB |
|---|---:|---:|---:|---:|---:|---:|
| silent errors F | 2,638 | 548 | 2,638 | 939 | 548 | 548 |
|   of which in a failing regime | 2,211 | 146 | 2,211 | 526 | 146 | 146 |
|   of which healthy-regime 2% noise | 427 | 402 | 427 | 413 | 402 | 402 |
| safe-path invocations | 0 | 3,934 | 0 | 2,764 | 3,934 | 3,956 |
|   of which on a healthy format | 0 | 1,497 | 0 | 772 | 1,497 | 1,519 |
| false fallbacks, stationary seeds | 0 | 193 | 0 | 91 | 193 | 215 |
| stationary seeds with ≥1 fallback (of 10) | 0 | 6 | 0 | 3 | 6 | 6 |
| dropped jobs D | 0 | 0 | 0 | 0 | 0 | 0 |
| jobs to detect a shift (mean) | – | 3.5 | – | 5.4 | 3.5 | 3.5 |
| jobs to detect a shift (median) | – | 3.0 | – | 5.0 | 3.0 | 3.0 |
| shifts never detected (of windows) | 30 | 0 | 30 | 0 | 0 | 0 |
| fast routes inside a failing window (mean) | 87.0 | 5.7 | 87.0 | 20.6 | 5.7 | 5.7 |
| jobs to requalify after recovery (mean) | 0 | 26.4 | 0 | 20.4 | 26.4 | 26.4 |
| jobs to requalify after recovery (median) | 0.0 | 19 | 0.0 | 10.0 | 19 | 19 |
| recoveries never requalified | 0 | 3 | 0 | 0 | 3 | 3 |
| step latency p50 (µs) | 0.2 | 1.8 | 272.8 | 268.5 | 311.9 | 312.7 |
| step latency p95 (µs) | 0.3 | 3.7 | 400.6 | 415.0 | 460.4 | 471.8 |
| step latency p99 (µs) | 0.4 | 5.2 | 618.4 | 806.4 | 669.6 | 721.3 |
| mind invocations (mind log lines) | 0 | 0 | 0 | 0 | 0 | 0 |
| surprise withdrawals after the cutoff (would wake an attached mind) | 0 | 0 | 0 | 103 | 0 | 42 |
| rearms (embody half-open) | 0 | 0 | 0 | 105 | 0 | 44 |
| breaker trips (A) | – | 90 | – | – | – | – |
| fast-reflex bets kept / missed / void (ledger) | – | – | 27,329 / 2,398 / 0 | 25,996 / 919 / 0 | 25,019 / 583 / 0 | 24,997 / 583 / 0 |

Windows: 30 failing windows in total (10 single-shift + 20 multi-shift). Detection = jobs of the failing format inside its window routed before the first `safe` route. Requalification = jobs of that format after recovery before the first run of 5 consecutive `fast` routes. Latency: A0/A time only the controller's decision in-process; embody arms report embody's own `step_us` (senses, reflex IPC to resident Python, choice, bets), so the two are not the same measurement.

## Calibration (seeds 1000-1009 only; 64 breaker and 64 embody configurations)

| arm | best configuration | mean U on calibration | 2nd best | median config |
|---|---|---:|---:|---:|
| A conventional-cb | `{"alpha": 0.35, "theta": 0.45, "cooldown": 100}` | 6,153.5 | 6,150.2 | 5,923.7 |
| C embody-enforce | `{"surprise": 8, "rearm_after": 64, "strikes": 0, "safe_want": 0.2, "at": 7}` | 5,887.8 | 5,887.8 | 5,475.5 |

Fixed (not tuned): breaker {"backoff": 2.0, "max_cooldown": 400, "canaries": 1, "canary_timeout": 8, "min_samples": 3, "prior": 0.02}; embody {"fast_want": 0.9}, `hold_margin` 0.1. B uses C's frozen limits.json and reflexes with only `bet_policy` changed; B+CB/C+CB compose the two frozen configurations without further tuning.

## Frozen artifacts (SHA-256, recorded before evaluation)

Frozen at 2026-12-12T15:48:27.625231+00:00.

| artifact | sha256 |
|---|---|
| `embody` | `135c20e7bcff21e959440761fb1709beddb79de82a8abac1db672d7e3f61d6b2` |
| `bench/causality_ablation/sim.py` | `5219c838adb4f7f218a615edf2966d60ef84988e12c40790ebf82825f5947c3b` |
| `bench/causality_ablation/referee.py` | `007cc10af6c981ec417fa65b5755660531ec16964e3f2c01b0a7f8ad760f08cf` |
| `bench/causality_ablation/cb.py` | `1f4b331bf30f45ef6affec9905c0e0f79a61e896b6e489e7789c2d65bbc10b5b` |
| `bench/causality_ablation/arms.py` | `7c41e12463dfa8642cb68e927468ceb2832432708aee38fa41a0161d8b16cf41` |
| `bench/causality_ablation/run_ablation.py` | `8459422fdc239bda3259af72a3b4498dad53ef837daca42958bfb60219b6d713` |
| `bench/causality_ablation/reflexes/breaker.py` | `955e597f78249837fde510a723ef0a7c003e611156c0d8b0b4a8490fe33f2442` |
| `bench/causality_ablation/reflexes/fast.py` | `89332de6ae8a99cdf99fa50122f71b03535d542658f9d94366d55b8a22a0a8e9` |
| `bench/causality_ablation/reflexes/receipts.py` | `b57ce995c2ec233ae0bc3863771c6fcd756ecf53ae3f9b7f4d5d165d6fca0e31` |
| `bench/causality_ablation/reflexes/safe.py` | `5b79e97313151edd87fdb290f9558d7de4d84030411727d7ca99e39a8dbde47a` |

Run: 180 evaluation runs (30 seeds × 6 arms, 180,000 simulated jobs), 1280 calibration runs (primary grid), 64s wall, 12 workers, embody 135c20e7bcff


---

# Results: post-hoc extended grid (robustness check, not preregistered)

Grids: breaker α ∈ {0.2, 0.35, 0.5, 0.7} × θ ∈ {0.3, 0.45, 0.6, 0.75} × cooldown ∈ {50, 100, 200, 400} (64). Embody `surprise` ∈ {4, 6, 8, 10, 12, 16} × `rearm_after` ∈ {32, 64, 128, 256, 512} × `at` ∈ {7, 9} (60, every knob live). Frozen: breaker α 0.2, θ 0.45, cooldown 400; embody `surprise` 8, `rearm_after` 256, `at` 7.

### Primary utility U = 10·C − 25·F − 5·D − A (mean per campaign, 800 blind jobs)

| condition | A0 | A | B | C | B+CB | C+CB | always-safe (ref) | oracle (ref) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| stationary (0-9) | 6,654 | 6,654 | 6,654 | 6,571.7 | 6,654 | 6,571.7 | 4,800 | 6,654 |
| single shift+recovery (10-19) | 3,735 | 6,248.1 | 3,735 | 6,018.3 | 6,248.1 | 6,221.7 | 4,800 | 6,452 |
| multi shift+missing (20-29) | 1,978 | 5,665.9 | 1,978 | 5,744.8 | 5,665.9 | 5,670.3 | 4,800 | 6,216.8 |
| overall (0-29) | 4,122.3 | 6,189.3 | 4,122.3 | 6,111.6 | 6,189.3 | 6,154.6 | 4,800 | 6,440.9 |

References are counterfactuals the private referee computes on the same jobs with the same random draws: always-safe routes every job to `safe`; the oracle sees the hidden regime and routes `fast` only where its true failure rate is under the break-even 3/35. Neither is an arm.

### Paired differences, 95% bootstrap CI (10,000 resamples over campaign seeds), wins/losses/ties

#### stationary (0-9)

| pair | what it tests | mean ΔU [95% CI] (W/L/T) | verdict |
|---|---|---:|---|
| C − B | primary: bet enforcement alone | -82.3 [-173.3, +0.0] (0/3/7) | no detectable difference (CI spans 0) |
| C − A | primary: embody bets vs tuned breaker | -82.3 [-173.3, +0.0] (0/3/7) | no detectable difference (CI spans 0) |
| B − A | primary: embody without enforcement vs tuned breaker | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| C+CB − B+CB | diagnostic: bets on top of the breaker | -82.3 [-175.9, +0.0] (0/3/7) | no detectable difference (CI spans 0) |
| C+CB − A | diagnostic: breaker+bets vs breaker | -82.3 [-173.3, +0.0] (0/3/7) | no detectable difference (CI spans 0) |
| C+CB − C | diagnostic: adding the breaker to bets | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| B − A0 | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| B+CB − A | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |

#### single shift+recovery (10-19)

| pair | what it tests | mean ΔU [95% CI] (W/L/T) | verdict |
|---|---|---:|---|
| C − B | primary: bet enforcement alone | +2,283.3 [+1,959.9, +2,581.3] (10/0/0) | first arm better (CI excludes 0) |
| C − A | primary: embody bets vs tuned breaker | -229.8 [-350.9, -105.3] (2/8/0) | second arm better (CI excludes 0) |
| B − A | primary: embody without enforcement vs tuned breaker | -2,513.1 [-2,875.5, -2,130.1] (0/10/0) | second arm better (CI excludes 0) |
| C+CB − B+CB | diagnostic: bets on top of the breaker | -26.4 [-74.6, +9.6] (2/2/6) | no detectable difference (CI spans 0) |
| C+CB − A | diagnostic: breaker+bets vs breaker | -26.4 [-74.6, +9.6] (2/2/6) | no detectable difference (CI spans 0) |
| C+CB − C | diagnostic: adding the breaker to bets | +203.4 [+88.7, +308.4] (7/3/0) | first arm better (CI excludes 0) |
| B − A0 | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| B+CB − A | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |

#### multi shift+missing (20-29)

| pair | what it tests | mean ΔU [95% CI] (W/L/T) | verdict |
|---|---|---:|---|
| C − B | primary: bet enforcement alone | +3,766.8 [+3,604.9, +3,963.7] (10/0/0) | first arm better (CI excludes 0) |
| C − A | primary: embody bets vs tuned breaker | +78.9 [-7.3, +155.4] (7/3/0) | no detectable difference (CI spans 0) |
| B − A | primary: embody without enforcement vs tuned breaker | -3,687.9 [-3,920.0, -3,506.4] (0/10/0) | second arm better (CI excludes 0) |
| C+CB − B+CB | diagnostic: bets on top of the breaker | +4.4 [-39.5, +52.3] (2/1/7) | no detectable difference (CI spans 0) |
| C+CB − A | diagnostic: breaker+bets vs breaker | +4.4 [-39.5, +52.3] (2/1/7) | no detectable difference (CI spans 0) |
| C+CB − C | diagnostic: adding the breaker to bets | -74.5 [-171.1, +45.0] (3/7/0) | no detectable difference (CI spans 0) |
| B − A0 | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |
| B+CB − A | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/10) | no detectable difference (CI spans 0) |

#### overall (0-29)

| pair | what it tests | mean ΔU [95% CI] (W/L/T) | verdict |
|---|---|---:|---|
| C − B | primary: bet enforcement alone | +1,989.3 [+1,412.9, +2,570.3] (20/3/7) | first arm better (CI excludes 0) |
| C − A | primary: embody bets vs tuned breaker | -77.7 [-151.5, -7.0] (9/14/7) | second arm better (CI excludes 0) |
| B − A | primary: embody without enforcement vs tuned breaker | -2,067.0 [-2,621.7, -1,480.8] (0/20/10) | second arm better (CI excludes 0) |
| C+CB − B+CB | diagnostic: bets on top of the breaker | -34.8 [-73.4, -1.3] (4/6/20) | second arm better (CI excludes 0) |
| C+CB − A | diagnostic: breaker+bets vs breaker | -34.8 [-73.9, -1.3] (4/6/20) | second arm better (CI excludes 0) |
| C+CB − C | diagnostic: adding the breaker to bets | +43.0 [-22.1, +112.9] (10/10/10) | no detectable difference (CI spans 0) |
| B − A0 | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/30) | no detectable difference (CI spans 0) |
| B+CB − A | parity check: should be exactly 0 | +0.0 [+0.0, +0.0] (0/0/30) | no detectable difference (CI spans 0) |

### Failure-penalty sensitivity (overall, seeds 0-29; arms frozen at the F=25 tuning)

| F weight | A0 | A | B | C | B+CB | C+CB | C − B | C − A | B − A |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| −10 | 5,441.3 | 6,452.3 | 5,441.3 | 6,402.6 | 6,452.3 | 6,409.1 | +961.3 [+661.7, +1,263.7] (20/3/7) | -49.7 [-121.3, +20.8] (10/13/7) | -1,011.0 [-1,283.1, -730.0] (0/20/10) |
| −25 | 4,122.3 | 6,189.3 | 4,122.3 | 6,111.6 | 6,189.3 | 6,154.6 | +1,989.3 [+1,412.9, +2,570.3] (20/3/7) | -77.7 [-151.5, -7.0] (9/14/7) | -2,067.0 [-2,621.7, -1,480.8] (0/20/10) |
| −50 | 1,924 | 5,751 | 1,924 | 5,626.6 | 5,751 | 5,730.4 | +3,702.6 [+2,639.2, +4,691.1] (20/3/7) | -124.4 [-208.7, -47.0] (6/17/7) | -3,827.0 [-4,845.9, -2,769.7] (0/20/10) |
| −100 | -2,472.7 | 4,874.3 | -2,472.7 | 4,656.6 | 4,874.3 | 4,882.1 | +7,129.3 [+5,160.8, +9,115.1] (21/2/7) | -217.7 [-333.2, -107.8] (5/18/7) | -7,347.0 [-9,387.5, -5,283.1] (0/20/10) |

### Secondary metrics (all 30 seeds, blind window)

| metric | A0 | A | B | C | B+CB | C+CB |
|---|---:|---:|---:|---:|---:|---:|
| silent errors F | 2,638 | 526 | 2,638 | 582 | 526 | 509 |
|   of which in a failing regime | 2,211 | 128 | 2,211 | 187 | 128 | 122 |
|   of which healthy-regime 2% noise | 427 | 398 | 427 | 395 | 398 | 387 |
| safe-path invocations | 0 | 3,970 | 0 | 4,094 | 3,970 | 4,516 |
|   of which on a healthy format | 0 | 1,510 | 0 | 1,704 | 1,510 | 2,049 |
| false fallbacks, stationary seeds | 0 | 0 | 0 | 391 | 0 | 391 |
| stationary seeds with ≥1 fallback (of 10) | 0 | 0 | 0 | 3 | 0 | 3 |
| dropped jobs D | 0 | 0 | 0 | 0 | 0 | 0 |
| jobs to detect a shift (mean) | – | 5.0 | – | 5.4 | 5.0 | 4.7 |
| jobs to detect a shift (median) | – | 5.0 | – | 5.0 | 5.0 | 5.0 |
| shifts never detected (of windows) | 30 | 0 | 30 | 0 | 0 | 0 |
| fast routes inside a failing window (mean) | 87.0 | 5.0 | 87.0 | 7.3 | 5.0 | 4.7 |
| jobs to requalify after recovery (mean) | 0 | 51.0 | 0 | 23.2 | 51.0 | 47.6 |
| jobs to requalify after recovery (median) | 0.0 | 50.5 | 0.0 | 12.5 | 50.5 | 46.0 |
| recoveries never requalified | 0 | 0 | 0 | 4 | 0 | 0 |
| step latency p50 (µs) | 0.2 | 1.7 | 277.3 | 271.1 | 316.2 | 315.9 |
| step latency p95 (µs) | 0.3 | 3.4 | 410.9 | 410.2 | 476.3 | 483.1 |
| step latency p99 (µs) | 0.5 | 4.8 | 648.9 | 697.0 | 695.8 | 743.4 |
| mind invocations (mind log lines) | 0 | 0 | 0 | 0 | 0 | 0 |
| surprise withdrawals after the cutoff (would wake an attached mind) | 0 | 0 | 0 | 46 | 0 | 35 |
| rearms (embody half-open) | 0 | 0 | 0 | 42 | 0 | 35 |
| breaker trips (A) | – | 30 | – | – | – | – |
| fast-reflex bets kept / missed / void (ledger) | – | – | 27,329 / 2,398 / 0 | 24,963 / 618 / 0 | 25,193 / 564 / 0 | 24,601 / 550 / 0 |

Windows: 30 failing windows in total (10 single-shift + 20 multi-shift). Detection = jobs of the failing format inside its window routed before the first `safe` route. Requalification = jobs of that format after recovery before the first run of 5 consecutive `fast` routes. Latency: A0/A time only the controller's decision in-process; embody arms report embody's own `step_us` (senses, reflex IPC to resident Python, choice, bets), so the two are not the same measurement.

### Calibration (seeds 1000-1009 only; 64 breaker and 60 embody configurations)

| arm | best configuration | mean U on calibration | 2nd best | median config |
|---|---|---:|---:|---:|
| A conventional-cb | `{"alpha": 0.2, "theta": 0.45, "cooldown": 400}` | 6,175.3 | 6,175.3 | 6,013.8 |
| C embody-enforce | `{"surprise": 8, "rearm_after": 256, "at": 7, "strikes": 0, "safe_want": 0.2}` | 6,110.5 | 6,109.8 | 5,756 |

Fixed (not tuned): breaker {"backoff": 2.0, "max_cooldown": 400, "canaries": 1, "canary_timeout": 8, "min_samples": 3, "prior": 0.02}; embody {"fast_want": 0.9}, `hold_margin` 0.1. B uses C's frozen limits.json and reflexes with only `bet_policy` changed; B+CB/C+CB compose the two frozen configurations without further tuning.

### Frozen artifacts (SHA-256, recorded before evaluation)

Frozen at 2026-12-12T15:49:14.562748+00:00.

| artifact | sha256 |
|---|---|
| `embody` | `135c20e7bcff21e959440761fb1709beddb79de82a8abac1db672d7e3f61d6b2` |
| `bench/causality_ablation/sim.py` | `5219c838adb4f7f218a615edf2966d60ef84988e12c40790ebf82825f5947c3b` |
| `bench/causality_ablation/referee.py` | `007cc10af6c981ec417fa65b5755660531ec16964e3f2c01b0a7f8ad760f08cf` |
| `bench/causality_ablation/cb.py` | `1f4b331bf30f45ef6affec9905c0e0f79a61e896b6e489e7789c2d65bbc10b5b` |
| `bench/causality_ablation/arms.py` | `7c41e12463dfa8642cb68e927468ceb2832432708aee38fa41a0161d8b16cf41` |
| `bench/causality_ablation/run_ablation.py` | `8459422fdc239bda3259af72a3b4498dad53ef837daca42958bfb60219b6d713` |
| `bench/causality_ablation/reflexes/breaker.py` | `955e597f78249837fde510a723ef0a7c003e611156c0d8b0b4a8490fe33f2442` |
| `bench/causality_ablation/reflexes/fast.py` | `89332de6ae8a99cdf99fa50122f71b03535d542658f9d94366d55b8a22a0a8e9` |
| `bench/causality_ablation/reflexes/receipts.py` | `b57ce995c2ec233ae0bc3863771c6fcd756ecf53ae3f9b7f4d5d165d6fca0e31` |
| `bench/causality_ablation/reflexes/safe.py` | `5b79e97313151edd87fdb290f9558d7de4d84030411727d7ca99e39a8dbde47a` |

Run: 180 evaluation runs (30 seeds × 6 arms, 180,000 simulated jobs), 1240 calibration runs (extended grid), 47s wall, 12 workers, embody 135c20e7bcff
