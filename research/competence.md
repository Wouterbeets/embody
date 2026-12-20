# The Intelligence We Rent and the Competence We Own

## Embody: Persistent, executable and inheritable competence beyond continuous language model inference

**Wouter Beets** · Systems research preprint · Version 1 · Not peer reviewed

### Abstract

What can a system still do after the model that helped build it leaves? We study Embody, an architecture in which a person or model can revise a running system's policies, while ordinary programs execute those policies and record whether their predictions come true. We examine six studies across three generations of software. In 30 paired synthetic routing campaigns with model access disabled, enforcing predictions improved mean utility by 1,706 units over recording them alone, but trailed a tuned circuit breaker by 339. A simulated robot fleet transmitted a firmware adaptation to a peer 59 seconds before its own cutover. In a separate transfer experiment, inheriting a revised runtime improved initial scores on two of three new tasks. The advantage disappeared after three editing turns. Replacing individual runtime components revealed different dependencies: history processing mattered most for a streaming ledger, while the decision loop mattered most for a warehouse. These results show how to locate and test competence outside model weights. They do not establish that an evolving runtime outperforms conventional software engineering or that competence compounds indefinitely.

## 1. What remains when access ends?

Imagine paying for a capable assistant for ten years. It has handled exceptions, repaired integrations and learned how a business works. Tomorrow the subscription ends. Which orders will still ship?

A transcript can explain how to recover a failed order. A program can recover it while everyone is asleep. A third possibility is a program that also records what it expected, notices when the expectation fails and leaves the next maintainer enough evidence to change it. The distinction becomes measurable when we remove the assistant, replace the maintainer or change the environment.

We use **owned competence** in an operational sense: task performance that remains available through artifacts the operator retains and can execute without the original model. This says nothing about intellectual property rights. It also does not imply independence from hardware, libraries, services or people. A conventional program can meet this definition. The harder question is whether a particular architecture makes competence easier to preserve, extend and repair.

We separate five claims that are easy to conflate:

| Property | Intervention | What would count as evidence? |
|---|---|---|
| Persistence | Terminate and restart the process | Pending work survives without a duplicate dispatch |
| Autonomy | Disconnect the model | Correct work continues under a specified workload |
| Transfer | Start a new task with inherited rather than original code | Better performance before further editing |
| Composition | Give a peer another agent's solution | A trace links adoption, extension and subsequent use |
| Evolvability | Allow edits below the task policy | An accepted implementation improves externally graded behavior |

The studies below provide different kinds of evidence for these properties. None tests all five simultaneously. In particular, offline execution of a hand-written rule and the successful transfer of model-written code are separate observations.

## 2. Architecture and prior work

We call the intermittent editor the **visitor** and the software that remains the **body**. The visitor can examine observations and install or revise programs. The body does not require a model call to choose every action. An external environment supplies observations, performs actions and determines what happened.

Consider a parcel. Direct delivery fails. The body selects a queue and predicts delivery within two more observations of that parcel. Between submission and delivery, a new visitor adds cancellation handling. The body must retain the outstanding prediction without dispatching a second copy or ignoring the new policy.

```text
visitor ── revises ──► executable policy
                            │ proposals
observation ──► settle ──► choose ──► record ──► dispatch
                  ▲                     │           │
                  └── replayable log ◄──┘           │
next observation ◄──────── external environment ◄───┘
```

In the [minimal Python implementation][minimal], each proposal names an action, expected fields in a future observation, a preference and a deadline. A proposal whose expectation is already true is ineligible. Among eligible proposals the loop maximizes `preference × (successes + 1) / (attempts settled + 2)`. Only selected proposals accumulate outcomes. Pending predictions are separated by subject; scores are shared by proposal identifier. The loop records the choice before emitting the action. Replay reconstructs pending work and scores. This ordering avoids automatic redispatch on restart, but a crash between logging and output can lose an action. It does not guarantee exactly-once delivery.

The [scripted parcel demonstration](../bench/worlds.py) delivers two parcels in three sends across a cold restart and skips a cancelled third parcel. The driver supplies the repair and the environment retains the scheduled delivery. This tests a narrow replay contract, not autonomous discovery of a fix.

**Implementation boundaries.** The current reference pair comprises a 90-line Python decision loop and a 98-line history kernel. These counts exclude the command-line tools, policies, drivers and environments. Studies I–III used the earlier [Go runtime][archive], which included resident controllers, withdrawal and recovery mechanisms absent from the minimal loop. Studies IV–V used editable Python variants. Study VI concerns an application backed by an event history. The 188-line reference pair did not run all these workloads.

**Related work.** [Code as Policies][cap] studies model-written executable robot policies. [Voyager][voyager] builds a reusable library of executable skills, while [Reflexion][reflexion] preserves linguistic feedback for later decisions. The [Darwin Gödel Machine][dgm] evaluates modifications to coding agents themselves. Embody overlaps with each approach. Our emphasis is the distinction between an editor's performance and the behavior of artifacts left behind. We use disconnection, handoff and file replacement to test that distinction. For fault handling, an ordinary [circuit breaker][breaker] is a relevant competing design, not merely an implementation detail.

## 3. Evidence and study design

This is a retrospective synthesis of selected experiments, not a prospectively registered suite. We include contrary results within each comparison and do not estimate a pooled effect. We distinguish paired simulator outcomes, individual model-driven trajectories and short application load tests. Repeating a policy on five seeds tests that policy; it does not replicate the process that wrote it. The [artifact guide](#10-artifacts-and-reproduction) distinguishes recomputed quantities from reports for which we lack complete execution traces.

### Study I — Can the body adapt while disconnected?

A router selected a cheap, fallible service or a reliable service costing four times as much. Errors on the cheap service rose from 2% to 85% during a fault. Validation arrived two to five ticks later or went missing. Thirty seeds covered stationary, single-fault and staggered two-fault regimes in equal groups. Each policy received 200 warm-up jobs and 800 scored jobs per seed. The evaluator awarded 10 for correctness, deducted 25 for a silent error and 5 for a drop, then subtracted compute cost.

Six arms shared the same potential outcomes within each seed. The 180 campaigns represent **30 paired environments**, not 180 independent samples. No model ran during evaluation. The primary comparison changed only whether the runtime acted on failed predictions. A separately tuned breaker admitted one probe before reopening a failed route.

| Mean utility difference per campaign | Estimate | 95% paired bootstrap interval |
|---|---:|---:|
| Enforce predictions − observe only | +1,706 | +1,231 to +2,180 |
| Enforce predictions − breaker | −339 | −447 to −235 |
| Enforce − observe with the same breaker underneath | −2.2 | −6.6 to 0.0 |

The overall gain came from changing conditions. Under stationary conditions enforcement cost 23.8 units on average. Compared with the breaker, enforcement saved 1,170 expensive routes across the suite but incurred 391 extra errors. Of these, 380 occurred during faults. The original implementation reopened a whole format before it knew whether recovery had succeeded.

Allowing one probe and settling on receipt narrowed the deficit to 5 units (interval −54 to +45). These changes followed inspection of the same seeds. The result motivates a new experiment rather than establishing equivalence. The [companion study](../paper.md) documents calibration, missing receipts, the utility decomposition and the separate reversal analysis.

**Interpretation:** a disconnected program changed its behavior under stress. A specialized program did better. The comparison does not show that recording a history improves subsequent maintenance.

### Study II — Can intermittent editing support real-time control?

The [robotics harness][robo] simulated a 12-degree-of-freedom humanoid receiving telemetry at 500 Hz. Controllers faced faults and changes to the telemetry format. In the direct arm the model could write its own controller and supervisor. In the Embody arm it could install programs into the running controller and return later. Neither arm required a language model to generate every motor command.

The table reproduces the [archived Opus 5.5 comparisons][benchmarks]. We show both one-hour seeds for the simulation-oriented editing instructions and both reported Embody variants for the two-hour seed. The direct arm appeared once per seed. Costs are reported model charges, not total system costs.

| Seed / duration | Editing setup | Progress (m) | Falls | Model cost (USD) |
|---|---|---:|---:|---:|
| 1 / 60 min | Direct | 1,339.92 | 52 | 10.55 |
| 1 / 60 min | Embody, simulation | 953.42 | 66 | 8.42 |
| 2 / 60 min | Direct | 1,221.19 | 40 | 6.50 |
| 2 / 60 min | Embody, simulation | 66.29 | 46 | 12.41 |
| 3 / 120 min | Direct | 457.56 | 198 | 32.39 |
| 3 / 120 min | Embody, lean | 1,366.08 | 117 | 14.91 |
| 3 / 120 min | Embody, first-person | 655.87 | 91 | 9.79 |

In the last five minutes of seed 3, after the second firmware change, the lean run advanced 87.4 m without falling. The direct run moved −0.4 m and fell 15 times. Conversely, on seed 2 the simulation-oriented editor spent roughly 40 minutes building a simulator whose behavior diverged from the live system. That run cost more and traveled much less than direct control.

**Interpretation:** both approaches produced persistent controllers. Seed, duration and editing instructions changed together across comparisons. These observations show what happened in particular runs, not a typical cost saving or a causal effect of scheduling model calls intermittently.

### Study III — Can a peer extend and pass on a solution?

Ten Sonnet 5.5 agents ran for 30 minutes each with staggered faults and firmware changes. A [relay][relay] delivered accounts of observations and methods to peers and notified their editors. The relay did not directly install executable controllers. Recipients had to interpret the accounts locally.

| Recorded time | Event in the [fleet report][benchmarks] |
|---|---|
| 03:04:58 | Robot 04 publishes a walking method. |
| 03:06:25 | Robot 03 adopts that method. |
| 03:10:38 | Robot 05, which also adopted 04's method, publishes a version with a firmware adapter. |
| 03:10:57 | Robot 03 installs the adapter. |
| 03:11:56 | Robot 03 encounters the firmware change, 59 seconds after installation. |

Five robots reached waypoints, 27 in total, at a reported fleet cost of $5.25. Robot 03 accounted for 19 of the 27. The concentration matters: this was not uniform fleet-wide success. The sequence documents dissemination before local exposure. Without a time-matched isolated fleet or a replay withholding the message, it does not tell us how much progress the exchange caused.

### Study IV — What changes when the editor can revise the runtime?

A [three-turn comparison][mutable] allowed one editor to change only the policy and another to change the policy and runtime. Both were evaluated on the same four task families. Scores measure survival, successful choices, correct history queries or completed jobs, respectively. Higher is better. Times are reported test runtimes, not model editing time.

| Task | Policy only: score / ms | Editable runtime: score / ms |
|---|---:|---:|
| Pendulum | 1.000 / 14.9 | 1.000 / 2.9 |
| Regime bandit | 0.921 / 11.2 | 0.914 / 21.2 |
| History processing | 0.965 / 200.0 | 1.000 / 45.2 |
| Delayed actions | 1.000 / 4.5 | 1.000 / 1.9 |

The editable runtime was slower and slightly less accurate on the bandit. Its clearest gain concerned history processing, where a policy alone cannot necessarily eliminate repeated work in the underlying implementation.

A **separate** [four-turn development run][transfer] produced the shared package used in Study V. Mean training score increased from 0.2597 to 0.9775 and mean runtime fell from 51.51 to 12.72 ms. The selected revision scored 0.9738 on test seeds. The editor introduced incremental history processing, concurrent pending predictions and recency-sensitive scoring. It also changed task policies. An external evaluator rejected one revision that failed to improve runtime at equal score. The aggregate gain cannot be assigned to changes in the runtime alone.

### Study V — Where does transferred competence reside?

We compare three starting conditions on new tasks: an original runtime with policy-only edits, the original runtime with unrestricted edits, and the inherited package with unrestricted edits. The initial measurements cover two training seeds per task. The final measurements cover five test seeds per task after three editing turns. There are no initial test-seed measurements. Compare arms at a given stage, not stages as if they used identical inputs.

| Task | Initial original, editable | Initial inherited | Final policy only | Final original, editable | Final inherited |
|---|---:|---:|---:|---:|---:|
| Streaming ledger | 0.1075 | 1.0000 | 0.5508 | 1.0000 | 1.0000 |
| Shifting warehouse | 0.2100 | 0.6038 | 0.9655 | 0.9655 | 0.9650 |
| Noisy thermostat | 0.1881 | 0.1881 | 0.9975 | 0.9980 | 0.9974 |

The [ledger score][tasks] averages correct flags and settled events over 8,000 events under a time budget. The warehouse score averages successful deliveries and route choices. The thermostat score measures the fraction of zone observations within the desired temperature band. Inheritance helped the first two tasks at initialization. On the ledger, the original editable arm already reached 1.0000 on test seeds after one editing turn. The data support a starting advantage on related tasks, not a persistent advantage after editing.

To locate dependencies, the evaluator took each selected inherited implementation **after task-specific editing** and restored one file at a time to its original version, holding the remaining files fixed.

![Ledger: intact 1.0000, original history 0.1429, original loop 0.5000. Warehouse: 0.9650, 0.9650, 0.3225. Thermostat: 0.9974, 0.9659, 0.9974.](components.svg)

*Figure 1. Mean score after single-file replacement. Each bar is recomputed from five archived episodes. Original history means replacing the history-processing implementation, not deleting the stored observations.*

Restoring history processing reduced ledger score by 0.8571 but left warehouse score unchanged. Restoring the decision loop reduced warehouse score by 0.6425 but left thermostat score unchanged. The ledger's deadline makes processing speed part of correctness. In contrast, the warehouse depends on decisions about pending work. These file swaps locate dependencies; they do not isolate individual algorithms or separate inherited changes from later edits. Removing the shared tools module broke imports, so we exclude that variant rather than treating failure to start as a behavioral score.

### Study VI — What does it cost to retain a history?

An application experiment tested whether a Python back office could serve requests and reconstruct state from synthetic event histories. The [recorded load tests][veldt] used 16 concurrent clients. Four revised candidates were evaluated on the smaller history. All four passed six service checks covering reads, writes, billing, export, startup and errors. The selected candidate then ran unchanged against the larger history.

| History and implementation | Event data (MB) | Requests/s | Composite p95 (ms) | Checks passed |
|---|---:|---:|---:|---:|
| One year, original | 25.171 | 8.8 | 5,754.0 | 1/6 |
| One year, selected revision | 25.171 | 4,844.5 | 19.3 | 6/6 |
| Five years, same revision | 360.419 | 1,913.0 | 63.0 | 6/6 |

Cold rebuild and parity checks passed in all three rows. The other three candidates served 2,232–3,623 requests/s on the smaller history. The unusually slow baseline, selection among candidates and roughly eight-second revised load tests make a general speedup claim inappropriate. The one- and five-year labels denote generated data, not elapsed deployment time. The larger history still imposed a cost: throughput fell by about 61% for the same revision.

## 4. Discussion: what survives, and why?

The strongest observation is not a single speedup. It is the ability to **remove or replace a component and measure what stops working**. Removing model access did not stop routing. Replacing a running process did not erase an outstanding parcel. Replacing the history implementation impaired the ledger, while replacing the loop impaired the warehouse. These interventions ask different questions about a system that would otherwise be described simply as an agent.

The evidence also distinguishes three kinds of inheritance. A program can be executed directly. A peer account needs an interpreter, which in Study III was another model. A history can supply evidence for a future decision, but the decision rule determines whether old evidence helps. In the [reversal example](../paper.md), 1,000 consecutive successes produce 1,501 wrong moves after the controls reverse. Consulting the most recent logged miss cuts this to two in that deterministic world. Retaining evidence need not mean giving all past outcomes equal influence.

## 5. Threats to validity

The experiments come from one project and share design assumptions. The novel transfer tasks reuse operations from development. Training and evaluation seeds do not establish independence from prior code or documentation. The robotics series varied prompts, budgets and environments and lacks replicated editing trajectories. The pricing excludes hardware, maintenance and human intervention. The application tests do not measure multi-year reliability. A matched repository of ordinary code, tests and documentation might deliver the same benefits. No study here isolates the long-run value of retaining the prediction log over retaining the programs alone.

## 6. A prospective withdrawal experiment

A stronger test would assign independent editors to identical evolving tasks with one of four retained artifacts: documentation alone, code and tests, code and tests plus outcome history, or all three plus an editable runtime. Keep model budgets, initial implementations and evaluation streams matched. Replace the editor repeatedly, then withdraw model access at predetermined times. Include familiar faults and previously unseen changes, and score unattempted jobs as well as attempted ones.

For each frozen artifact, measure the fraction of eligible jobs correctly completed before deadline during a fixed disconnected window. Separately record inference spend, human repair time and operating cost per correct job across generations. The critical comparison is against code and tests. If the richer arms do not reduce repair cost or improve disconnected performance on fresh environments, the additional machinery has not earned its keep.

## 7. Conclusion

A visitor can leave behind more than a description of what worked. The experiments locate useful behavior in executable policies, shared runtime components and methods that peers can extend. They also show how quickly a fresh editor can catch up and how a simpler controller can win. Whether repeated handoffs accumulate more competence than maintenance burden remains an empirical question.

## 8. References

1. Liang et al. [Code as Policies: Language Model Programs for Embodied Control][cap]. ICRA, 2023.
2. Wang et al. [Voyager: An Open-Ended Embodied Agent with Large Language Models][voyager]. arXiv:2305.16291, 2023.
3. Shinn et al. [Reflexion: Language Agents with Verbal Reinforcement Learning][reflexion]. NeurIPS, 2023.
4. Zhang et al. [Darwin Gödel Machine: Open-Ended Evolution of Self-Improving Agents][dgm]. arXiv:2505.22954, 2025.
5. Fowler. [Circuit Breaker][breaker]. 2014.

## 9. Data provenance

The [archive][archive] contains campaign records for Study I, reports and harnesses for II–III, [frozen versus mutable results][mutable] for IV, [episode records][transfer] for IV–V and [load-test history][veldt] for VI. The robotics tables and timestamps are transcribed from the benchmark report; they are not independently reconstructed from raw trajectories. The statistical intervals are from the [routing report][routing]. No new model training or robotics runs were performed for this synthesis.

## 10. Artifacts and reproduction

Run from a clone of this repository with Python 3 and Git. Fetching the archive does not change the working tree. The analysis reads JSON from a pinned commit, prints routing contrasts, development and transfer scores and load measurements, and regenerates Figure 1. It does not execute historical agent code.

```sh
git fetch origin science
python3 -B research/evidence.py
git diff --exit-code -- research/components.svg
```

For the live scripted restart and short reversal demonstrations, install the [benchmark prerequisites](../bench/README.md) and run `python3 -B -m bench --wins 10`. See the [companion study](../paper.md) for the complete analytic reversal result and reproduction of the post-hoc routing comparisons.

[minimal]: ../embody.py
[archive]: https://github.com/Wouterbeets/embody/tree/37e4620c0aaa54fad133e97600d2c1d68bd998b5
[robo]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/bench/robo/run_live.py
[benchmarks]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/BENCHMARKS.md
[relay]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/bench/robo/swarm_relay.py
[mutable]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/bench/self_modifying_substrate/runs/helium-bench/RESULTS.md
[transfer]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/labs/rsi-transfer/runs/gemini-rsi-1/all_results.json
[tasks]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/labs/rsi-transfer/transfer_tasks.py
[veldt]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/labs/py-self-veldt/runs/gemini-rsi-1/history.json
[routing]: https://github.com/Wouterbeets/embody/blob/37e4620c0aaa54fad133e97600d2c1d68bd998b5/bench/CAUSALITY_ABLATION_RESULTS.md
[cap]: https://arxiv.org/abs/2209.07753
[voyager]: https://arxiv.org/abs/2305.16291
[reflexion]: https://arxiv.org/abs/2303.11366
[dgm]: https://arxiv.org/abs/2505.22954
[breaker]: https://martinfowler.com/bliki/CircuitBreaker.html
