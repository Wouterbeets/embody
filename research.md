# Can a body get better for years as its minds change?

A visitor can leave. The body still has work to do. A different visitor should
be able to find out what worked, what failed, and why, without inheriting the
previous conversation. The next visitor need not be a language model.

Our bet is that an append-only history and a small loop for choosing and
settling commitments are enough to organize that work. Start with
[`self.py`](https://github.com/Wouterbeets/self/blob/main/self.py) and
[`embody.py`](embody.py) unchanged. Count the code, compute and human work in
views, commands, adapters, supervision and models too. Moving complexity out of
the loop is only useful if it makes the whole system easier to run and change.

## 1. Can we replace an ordinary back-office application?

**Our hypothesis: at least 90% of the small back-office applications we
sample can be ported in full.** Think inventory, orders, delivery planning and
invoicing. A team works on a few gigabytes of business records, perhaps up to
100 GB. The busy moments are the morning dispatch, a bulk import or month-end
billing. We are not testing services that must sustain hundreds of thousands
of queries per second.

A port replaces the application's source of truth with a history of events.
Commands enforce the business rules; views reconstruct what people need to
see. Use bets where the outcome depends on a later observation. Calculating an
invoice total is deterministic. Finding out whether the invoice reached its
recipient is a different job. Neither needs a model call on every request.

### First comparison: one week of meal deliveries

Compare an existing Go and SQLite application with its event-based successor.
Start both from the same synthetic order book. Import it twice, change an
order just before dispatch, and have two operators edit the same week. Check
that the stale edit cannot overwrite the newer one. Do the kitchen quantities
and ordered delivery stops agree? Close the billing period, check discounts
and totals to the cent, then try to edit a billed order or issue the same
invoice twice. Rebuild the views from history and check the answers again.
The two implementations give us a comparison, not proof of parity.

### Second comparison: the last item in stock

Receive ten units, reserve nine, then let two clerks race to reserve the last
one. Only one can succeed. Cancel that one-unit reservation, ship the other
nine, then submit the same one-unit return receipt twice. Both the live view
and a fresh replay must show two units on hand, none reserved and two available.
Extend [checkout and handoff](bench/README.md) with late receipts and a crash
between recording a choice and dispatching it.
A logged action is not proof that the outside world received it.

### What counts as a port?

- List the applications and their required workflows before starting. Count
  each application once. Nine working screens and a broken month-end close
  count as a failed port. Publish partial ports, exclusions and the denominator.
- Test at 2, 10 and 100 GB of source records. Report event history, documents
  and index sizes separately. Measure concurrent edits, peak response times,
  batch duration and cold rebuild time on the same hardware. Report any cache
  or index needed to meet the target and prove it can be discarded and rebuilt.
- Run in shadow with only the incumbent allowed to act. Exercise divergent
  actions in a test world. Require correct outcomes, existing service targets,
  preserved permissions and approvals, and a tested rollback. Lost work,
  duplicate irreversible effects or unauthorized actions block cutover.
- Count migration effort, operating cost and manual interventions. Then give
  both systems the same rule change and measure the work to ship it without
  changing past invoices or stock movements. A port can work and still cost
  more to maintain. Report that separately.

## 2. Make a revision a bet

**Does the next revision improve the job, or just replace the last one?**
Have the visitor name the incumbent, expected improvement, evidence that would
refute it and rollback condition. Keep both versions. Compare three ways to
choose: latest revision, best on development cases, and a challenger that must
beat the incumbent on a separate set of paired trials. Retain the incumbent on
ties. Audit all three on fresh cases, including old tasks after a change.

Measure regressions, recovery time and useful work per unit of intervention.
Include a deliberately bad upgrade. Freeze scores *before* selection, then
separately hide settlement feedback from the proposer. Count decisions where
the winning **action** changes. A dozen bets on the same action cannot show
that arbitration helped.

## 3. Separate inheritance from more attempts

**What does a successor actually need?** Give fresh visitors the same task,
tools and total budget. Compare a cold start, a repository with code and notes,
and the same artifacts plus replayable evidence and a bounded brief. Swap
models in both directions. Include a scripted visitor. Remove a decisive past
observation in a test copy and check whether the next decision changes.

Measure time to first correct action, repeated mistakes, retained old skills
and performance on unseen changes. Imported accounts are testimony, not
permission to execute. If code and notes do just as well, we have not shown
that event history adds value. To claim recursive improvement, show that an
inherited **way of learning** helps a successor acquire a *new* skill faster.

## 4. Make years of history affordable

Replay progressively longer histories, including obsolete policies, corrected
facts and unfinished bets. Restart mid-bet. Compare an uninterrupted run with
cold replay and with rebuildable projections. Require identical pending bets,
scores and next choices for the same observations and deterministic proposer.
Never replay external effects. Measure cold-start time, warm turn latency,
storage, brief size and retrieval of the evidence behind a decision. Repeat
with a fixed context budget as the history grows.

Compare waking on every miss, on a schedule and on sustained lack of progress.
Charge for missed recoveries as well as unnecessary visits. Can a body notice
that it needs help without needing a mind to watch it continuously?

## 5. Keep robotics as the stress test

In one eight-hour simulated kitchen run, Qwen recorded 43 controller snapshots
in the first hour without a single upright tick. At revision 45 it installed
Opus's final controller and weights unchanged. That revision gave the longest
feet-only interval of the night: **0.22 seconds**. The simulator's
4.06-second upright record included substantial non-foot contact on 200 of
203 ticks. We observed reuse, not sustained standing. The changing physical
state prevents ranking revisions by their order in that run.

Retest the pre-handoff, inherited, best intermediate and final controllers from
matched poses and fresh seeds. Swap only the learned predictor and its readout;
also run without model guidance. Score sustained unsupported standing from
independent contact data. Report prediction error against persistence and
shuffled actions separately. A better forecast is not necessarily a better
movement. Keep directional expectations and learned models experimental; the
[default contract](README.md#contract) uses exact observations.

## What counts as progress

Before each trial, fix the outcome, failure conditions, budget and held-out
cases. Report paired differences across independent histories, not millions of
correlated ticks. Preserve enough versioned evidence to reproduce the result
without publishing private logs. Keep experiments outside the kernel until a
repeatable failure shows why a new primitive is needed.
