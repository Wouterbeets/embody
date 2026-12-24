# L10 design, written before any code, tuning or score

**Question.** How can a cheap controller remember a new failure without forgetting old expertise?

## World (knows nothing about methods)
An episode is a warm-up of 30 always-attempted practice trials in home context A (the "old expertise", identical
for every arm, unscored) and then 240 scored opportunities. At each one a policy sees a binary cue and either
attempts the skill or withholds it.
- Utility: kept +1, missed -1, withheld (action unavailable) -0.2. Break-even success probability is 0.4.
- Outcome luck, contexts, cues and success probabilities are all drawn before the first policy call and indexed
  by opportunity. Withholding returns no information about what would have happened.
- p_good ~ U(0.65, 0.95), p_bad ~ U(0.05, 0.25) per episode. Contexts A/B alternate in blocks of 10 to 40
  opportunities in ALL regimes. The cue names the true context with probability 0.9.
- clean noisy skill: p_good throughout. Context is irrelevant.
- abrupt reversal: p_good until t1 ~ U(30,120), p_bad for a duration U(40,160), then p_good again if time is left.
  Context is irrelevant.
- alternating contexts: p_good in A, p_bad in B.
The policy is never told the regime, so one parameter set per arm must serve all three.

## Arms
All use the same shell: closed = attempt. After a miss with trust value < threshold it opens. While open it
withholds, and allows one probe after a cooldown, which grows by a backoff factor after each failed probe. A kept
probe closes it. Only the memory (or, for H, the probe timing) changes.
- base: exponentially weighted success rate per attempt, optional trust boost after a kept probe.
- A lifetime kept/missed counts from [1,1], as in the public Loop. Reference control, cannot be nominated.
- B success rate in the last w attempts.
- C Beta counts that fade toward a prior at every opportunity, including withheld ones.
- D Bayesian online change point (run-length posterior), hazard applied at every opportunity.
- E the base estimator and shell, one copy per cue value.
- F opens after k misses in a row.
- G logistic predictor of the next outcome fitted on tuning episodes, then frozen.
- H as E, but the single probe is released by re-entering the context (debounced cue), never by elapsed time.
E minus base isolates keying. H minus E isolates probe timing.

## Fair budget
Same 240 opportunities, losses and history. Each arm gets the same number of random configurations on the same
tuning episodes, then the same number of finalists on the same second set. Objective: equally weighted mean score
over regimes. G fits its weights only on outcomes that a logging policy actually attempted on those same episodes.
Its fit is extra use of the same data and is disclosed. Tuning seeds never include official seeds.

## Scoring
Primary score = (mean utility over all opportunities + 1) / 2, in [0,1].
Guards: withheld_good = share of opportunities with p >= 0.4 that were withheld (forgotten expertise);
attempted_bad = share of opportunities with p < 0.4 that were attempted (failure not remembered).
Also reported: misses, tenth-percentile episode score.

## Prediction and disproof
- E beats base in alternating contexts, because one global estimate must relearn at every switch. It pays in abrupt
  reversal, because it learns the same failure twice. I expect a smaller loss than gain.
- A is worst after reversal: 30 or more old successes outvote new misses.
- D beats base slightly in reversal and is about level elsewhere.
- Disproof: E does not beat base in alternating contexts, or its reversal loss is at least its alternating gain.
- No-signal control: with cue accuracy 0.5, any E or H gain in alternating contexts must vanish.
- A neutral learner (G) sees keyed and unkeyed features and may beat all hand-made rules.

## Pass mark for a later confirmation (fixed now)
Mean paired gain over regimes >= +0.010, 95% interval from bootstrapping whole seed blocks above 0, no regime below
-0.010, withheld_good up by at most 0.03 in every regime, attempted_bad up by at most 0.05 in every regime where it
is defined. Nominee must not be A.

## Nuisance checks (development seeds): cue accuracy, withheld cost, block length.
