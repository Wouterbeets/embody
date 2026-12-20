# When should an agent stop trusting a successful action?

*A paired routing experiment, an exact reversal result, and a study of policy reuse in Embody*

## Abstract

An agent can keep a record of what worked without knowing when to stop doing it. We separate three uses of that record: scoring predictions, withdrawing actions after failure, and passing executable policies to later agents. In 30 paired synthetic routing campaigns, enforcing predictions rather than merely recording them gained **1,706 utility units per campaign** (95% bootstrap interval 1,231 to 2,180). A tuned circuit breaker nevertheless beat enforcement by **339 units**. We account for the entire deficit from route and error counts. A subsequent design that restricted retries and settled predictions on receipt reduced the observed gap to 5 units on the same seeds. In a separate minimal Python loop, we derive an exact failure mode: after 1,000 successes, a deterministic reversal costs 1,501 wrong actions under lifetime scoring but only two with a rule that reads recent failures. Finally, inherited code improved initial scores on two of three new tasks, but the advantage disappeared after three editing turns. These results support keeping evidence available while making the decision to reuse an action sensitive to recent observations.

## 1. Question and scope

Suppose a cheap service returns plausible but occasionally incorrect answers. A reliable service costs four times as much. The agent learns whether an answer was correct several requests later. When the cheap service starts failing, **how much work will the agent send through it before changing course?**

Embody represents a decision as a *bet*: an action, a prediction about a later observation, and a deadline. A receipt can contradict the prediction even if dispatch succeeded. In the experiments below, a separate evaluator scores the actual outcome. This distinction matters when receipts go missing or an agent never attempts a job.

We examine three different implementations. The routing experiment used the archived Go runtime. The reversal analysis concerns the [minimal Python loop](embody.py) on `master`. The transfer experiment allowed edits to a Python runtime and its supporting code. They share a question about reuse, not an implementation or a common performance metric. We do not pool their scores.

## 2. Does enforcing predictions improve routing?

### Design

Each campaign comprised 200 warm-up jobs and 800 scored jobs. Jobs had one of three formats. The fast route cost 1 and had a 2% error probability when healthy, rising to 85% during a fault. The safe route cost 4 and was always correct. Receipts arrived two to five ticks later or were lost. The evaluator knew the true outcome even when the router did not.

Ten seeds had no faults, ten had one format fail and recover, and ten had staggered faults in two formats. Receipt loss was 10% in the first two groups and 15% in the third. Within a seed, all policies faced the same job formats, potential fast outcomes, delays and losses. The independent unit of comparison was a campaign seed, not an individual job.

- **Observe (B)** recorded predictions but did not act on misses. Its routes matched an always-fast control on all 30 seeds.
- **Enforce (C)** used the same rules and binary with enforcement enabled. Sufficiently surprising misses withdrew a format's fast route temporarily. The original prediction checked for absence of rejection at a seven-tick horizon; a lost receipt did not count as rejection.
- **Breaker (A)** tracked an exponentially weighted average of failures per format. After tripping, it waited, then admitted one fast job as a test before reopening.

Two additional arms gated B and C with the same breaker. The gated B control reproduced A's routes on every seed. No language model was called during evaluation. Both tuned methods searched 64 configurations on ten separate calibration seeds. These produced 29 distinct calibration outcomes for A and 19 for C.

The evaluator awarded 10 per correct job, deducted 25 per silent error and 5 per dropped job, and subtracted route costs. Thus switching a job from safe to fast saves 3 but risks a loss of 35. The break-even error probability is **3/35 ≈ 8.6%**.

### Primary results

Differences are first policy minus second, in mean utility per 800 scored jobs. Intervals are the archived 95% paired bootstrap intervals from 10,000 resamples of seeds. Wins, losses and ties count seeds.

| Contrast | Mean difference | 95% interval | Wins / losses / ties |
|---|---:|---:|---:|
| Enforce − observe | +1,706 | +1,231 to +2,180 | 20 / 3 / 7 |
| Enforce − breaker | −339 | −447 to −235 | 5 / 21 / 4 |
| Enforce − observe, both gated by breaker | −2.2 | −6.6 to 0.0 | 0 / 1 / 29 |

The average conceals a reversal by condition. Enforcement versus observation scored **−23.8** without faults, **+2,060.9** with one failing format and **+3,080.2** with two. The last group also had more missing receipts, so the difference between fault groups cannot be attributed to fault count alone.

### Where did the breaker gain 339 units?

We recomputed the following totals from the [primary campaign records][primary]. Each row covers 24,000 scored jobs; none were dropped.

| Policy | Safe routes | Errors during faults | Errors on healthy jobs | Total utility |
|---|---:|---:|---:|---:|
| Observe | 0 | 2,211 | 427 | 123,670 |
| Enforce | 2,764 | 526 | 413 | 174,843 |
| Breaker | 3,934 | 146 | 402 | 185,018 |

Enforcement used the expensive route **1,170 fewer times**, saving 3,510 units. It also made **391 more errors**, costing 13,685 units. The net difference was `(3,510 − 13,685) / 30 = −339.17` per campaign. Of those 391 excess errors, 380 occurred during faults. The problem was exposure while the cheap route was unreliable, not excessive spending on the safe route.

### Follow-up: how much traffic should a retry admit?

The original implementation reopened a whole format and waited until the prediction horizon even when a rejection was already available. Several jobs could therefore fail before a single retry was judged. Two successive changes tested this explanation.

| Design | Errors during faults | Mean utility relative to breaker |
|---|---:|---:|
| Original | 526 | −339 |
| Reopen for one probe only | 213 | −259 |
| One probe and settle on receipt | 199 | −5 |

Restricting retries removed most excess fault errors, yet left a large utility deficit. While waiting for a probe's deadline, the router sent even healthy traffic through the expensive fallback. With early settlement, the stationary difference relative to the breaker rose from −122.8 to +32.1 units. The overall interval for the final design was **−54 to +45**. This is not an equivalence test. Both changes were designed after inspecting the primary results and evaluated on the same seeds. Without an early-settlement-only arm, we cannot separate the two changes' interaction from the effect of early settlement alone.

## 3. How much can past success delay recovery?

The [reversal world](bench/worlds.py) removes receipt loss, noise and timing uncertainty. An agent must increase a coordinate by one at each step. Initially `right` works. After *n* successes the controls reverse permanently. Both actions predict the same increment. Their preference weights are 1 for `right` and 0.8 for `left`. Only the chosen action updates its record.

**Proposition.** Under the minimal loop's lifetime scoring rule, the number of wrong moves before the first successful move after reversal is `floor((3n + 1) / 2) + 1`.

**Proof.** After *n* successes and *m* consecutive failures, `right` scores `(n + 1) / (n + m + 2)`. The untried `left` scores `0.8 × 1/2 = 0.4`. The first proposal, `right`, wins ties. Thus switching requires `(n + 1) / (n + m + 2) < 0.4`, or `m > (3n + 1) / 2`. The smallest admissible integer gives the result. ∎

| Prior successes | 1 | 10 | 100 | 1,000 |
|---|---:|---:|---:|---:|
| Wrong moves, derived and checked with `Loop.tick` | 3 | 16 | 151 | 1,501 |

A second proposer withholds the direction named in the last logged miss. It takes **two** wrong moves: the first miss is settled while choosing the second move, but the proposer can read that miss only after the turn is appended. The third move uses the other direction. The history is unchanged; the policy changes which evidence controls eligibility. This example assumes a permanent, noiseless reversal. With occasional random failures, suppressing an action after one miss could be expensive.

A second counterexample concerns what gets counted. In [checkout](bench/worlds.py), three customers each have one opportunity to order. With a single site-wide pending slot, the first order blocks the other two. The only prediction succeeds, but just **1 of 3** customers pays. With one slot per customer and the same effective payment delay, **3 of 3** pay. A success fraction over attempted actions cannot measure missed opportunities.

## 4. Does inherited code help on a new task?

In an [exploratory transfer study][transfer], an editing agent first revised a shared runtime on four tasks involving control, changing rewards, history processing and delayed actions. The selected revision included incremental history processing, multiple pending bets and a trust estimator that discounts old evidence. Three new tasks then started with either the original runtime or the inherited revision. In both arms the agent could edit the runtime and policy. A third arm could edit only the policy.

| New task | Initial: original → inherited | Turn 3: original → inherited | Turn 3: policy edits only |
|---|---:|---:|---:|
| Streaming ledger | 0.1075 → 1.0000 | 1.0000 → 1.0000 | 0.5508 |
| Shifting warehouse | 0.2100 → 0.6038 | 0.9655 → 0.9650 | 0.9655 |
| Noisy thermostat grid | 0.1881 → 0.1881 | 0.9980 → 0.9974 | 0.9975 |

Compare arms **within a column**. Initial scores use two training seeds per task; the archive contains no initial test scores. Turn 3 reports the active revision on five held-out seeds per task. On the ledger, the original editable runtime already reached 1.0000 on test seeds after one turn. Inheritance supplied a working starting point, not a higher final score. This was one editing trajectory per arm and task. Five evaluation seeds do not constitute five independent attempts to produce the code.

## 5. Implications and limits

The strongest evidence is for a narrow decision: when delayed feedback reveals a severe fault, acting on that evidence beats continuing to use the same cheap route. The comparison with a tuned breaker sets a harder standard. Recording predictions added no measurable routing benefit on top of that breaker in the primary experiment. Whether those records make later repairs cheaper remains an open question; the transfer study changed code, not access to records alone.

The routing simulator used severe faults, a perfectly reliable fallback and a fixed utility function. One experimenter designed all arms. Two evaluation seeds were used for untuned smoke tests before configuration freeze. The bootstrap describes variation across the chosen campaigns, not across designers, applications or model runs. None of these experiments establishes production reliability.

A discriminating next experiment would freeze all four combinations of single versus unrestricted retries and deadline versus arrival settlement, then evaluate them on fresh seeds with milder faults. Separately, give independent editors identical starting code with or without the prediction history and measure held-out utility at a fixed editing budget. That would distinguish the value of the record from the value of an already improved program.

## Reproduction and data

The Python analysis uses [revision `d4a68c1`](https://github.com/Wouterbeets/embody/tree/d4a68c1c689eafd1f0caf717df6cd041da1d17f7). With the [benchmark prerequisites](bench/README.md), run `python3 -B -m bench --wins 10` for the short reversal and checkout examples, or omit `--wins 10` for 1,000 prior successes.

The archived [routing protocol and intervals][protocol], [probe records][probe], [early-settlement records][settle] and [transfer data][raw-transfer] are pinned to `37e4620` on `science`. To recompute the routing totals and paired means without rebuilding the historical runtime, fetch that branch and run from the repository root:

```sh
git fetch origin science
python3 - <<'PY'
import json, statistics, subprocess
base = '37e4620c0aaa54fad133e97600d2c1d68bd998b5:bench/causality_ablation/'
for suffix in ('', '_posthoc_probe', '_posthoc_settle'):
    path = base + 'results' + suffix + '.json'
    runs = json.loads(subprocess.check_output(['git', 'show', path]))['runs']
    rows = {(r['arm'], r['seed']): r['score']['25'] for r in runs}
    assert len(rows) == len(runs) == 180
    print(suffix or 'primary')
    for arm in 'BCA':
        print(arm, {k: sum(rows[arm, i][k] for i in range(30))
                    for k in ('safe', 'F_on_failing', 'F_on_healthy', 'D', 'U')})
    for a, b in [('C', 'B'), ('C', 'A'), ('C+CB', 'B+CB')]:
        d = [rows[a, i]['U'] - rows[b, i]['U'] for i in range(30)]
        print(a, b, statistics.mean(d), [statistics.mean(d[i:i+10]) for i in (0, 10, 20)])
PY
```

[primary]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/bench/causality_ablation/results.json
[protocol]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/bench/CAUSALITY_ABLATION_RESULTS.md
[probe]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/bench/causality_ablation/results_posthoc_probe.json
[settle]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/bench/causality_ablation/results_posthoc_settle.json
[transfer]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/labs/rsi-transfer/RESULTS.md
[raw-transfer]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/labs/rsi-transfer/runs/gemini-rsi-1/all_results.json
