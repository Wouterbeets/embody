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

## 1. Test the software migrations first

**How much bespoke software can we retire without losing behavior?** Treat
90% as a hypothesis. Before migrating, list the recurring workflows in scope,
including the difficult ones. Count a workflow once, not once per successful
tick. Publish the denominator, failures and exceptions. This measures coverage
of that inventory, not of all software.

Start with a request that can be queued, cancelled or completed late. Extend
[checkout and handoff](bench/README.md) with duplicate observations, missing
receipts and a restart between recording a choice and dispatching it. An action
in the log is not proof that the outside world received it.

Run the incumbent and replacement on the same recorded inputs, then in shadow
with only the incumbent allowed to act. Use a test world to exercise divergent
actions. Grade completed requests, lost work, duplicate effects, cancellations
honored, human interventions, latency and operating cost. Count a replacement
only if it meets the existing service targets, preserves permissions and
approval boundaries, and can roll back. A duplicate irreversible effect or an
unauthorized action blocks cutover.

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
