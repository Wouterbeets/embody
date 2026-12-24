# L13 design, written before any score was seen

Question: what is the cheapest useful kind of practice? Lab L13 only. Synthetic; no claim about a physical G1.

## World (never sees a method name)
- A random skill DAG per episode: 10 real skills, 1-2 parents each, closure of at most 5 steps, 3 families, 4 contexts.
  A task is (skill, context). Trying it executes every prerequisite in order, then the skill. The first failed step ends the trial.
- Each step has one right grip (3 choices) and one right aim (3 choices). Members of a family share grip and the
  aim-per-context map (transfer). About a quarter of skills are odd: other grip, and another aim in one context (negative transfer).
- Two extra menu items are distractors: a coin decides, nothing can be learned, and they are not tested. The menu does not say so.
- Novelty: each task shows an appearance tag. In half the episodes (trap) a distractor shows a fresh tag every time, in
  the other half the tag is fixed. Nothing else differs between the two halves.
- No rule says that intermediate difficulty teaches more. What a trial teaches follows only from which steps ran and one shared learner.

## Learner (the same in every arm)
Additive values for grip and aim, held per family and per skill, updated by a delta rule from one success/failure bit per step.
Softmax during practice. Frozen and greedy when tested. Shared weights can therefore help or harm sibling skills.

## Budget
- Same trial cap N for every arm. Cost is metered: one unit per executed step, one for a normal return, and R x (steps from home)
  after a fall. The same cost cap applies to every arm; practice ends at whichever cap comes first.
- easy reset: small R, trial cap binds. costly recovery: large R, cost cap binds. unseen combinations: as easy, but some
  (skill, context) pairs are off the menu and only those are tested. A pair is held out with all its descendants, so its step never runs in practice.

## Arms
All read the same record: menu, ancestors, own attempts, outcomes, costs, tags. No arm reads values, truth, the held-out set or distractor labels.
base uniform (strongest of iid, balanced round-robin over tasks, uniform over skills, picked on scratch seeds).
A lowest estimated success. B estimate nearest one half among tasks whose parents look mastered. C least-seen tag. D widest posterior.
E largest recent change in success, plus some uniform. F uniform among tasks with a low expected return cost. G retry failed tasks, else uniform.
H half B, half rehearsal of the stalest mastered task. All eight are real strategies; none is a control.
Control outside the ledger: B with its success record permuted across tasks (no signal).

## Metrics
Primary: exact expected success of the frozen learner, averaged over test tasks. Guards: success on odd skills; competence lost
between mid-practice and the end; also falls, cost, trials, and score in trap and no-trap episodes.

## Prediction and disproof
H beats B, B beats base, mostly in costly recovery, because short safe trials avoid paying for falls. A loses there. C matches base
without the trap and loses with it. Disproved if B and H do not beat balanced uniform in costly recovery, or if permuted-record B does as well.
A neutral learner could win because whole-chain trials already rehearse prerequisites: uniform gets a curriculum for free.

## What may be tuned, on scratch seeds only
World and learner constants: only to put uniform between 0.35 and 0.65 of a reachable ceiling, looking at base alone.
Then at most three settings of one knob for base and for each arm with a knob, all chosen the same way (best mean over regimes).
