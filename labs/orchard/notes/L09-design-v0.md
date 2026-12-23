# L09 preregistration: failed catch or interrupted reach?

Written before any score was looked at. Section 9 (tuned constants) is added after scratch-seed tuning and before official discovery.

## 1. Question and causal prediction
A controller learns which catch skill to use from its own ledger (kept / missed / no credit). When another process takes
the arm, the baseline voids the attempt. Prediction: voiding is right when the preemption is unrelated, but it hides failures when the
failed catch itself triggers a reflex. Reordering the check (A) recovers only failures already visible in the same
observation. Rules that keep watching after the interruption, or combine evidence (B, F, H), recover more. Receipt gating (E)
helps only when commands may not have been applied. G avoids false blame but gives up valid credit.

## 2. World
One seed block = 160 catch slots of 24 ticks. Each slot offers one attempt; the attempt count is fixed for every policy. Three skills have hidden
success rates, each uniform in [.3,.9] per block. All luck (success draw, retry draw, timing, noise, receipts) is drawn per slot
before the first policy call, so an action never re-rolls luck. Skill choice changes only the success threshold.

Physical truth, assigned by the world before the observation layer:
- **caught**: hand closed around the object at the resolution tick.
- **failed**: applied, and physically resolved without a catch (slip: hand closes empty; strike: hand is blocked and never closes).
- **none**: never applied, or an external preemption arrived before resolution.
A failure may trigger a balance reflex 0-2 ticks later. External preemptions occur at a random time regardless of outcome and may also be labelled
"reflex" (a push), so the owner label is a clue and not the answer. A preemptor sometimes opens the hand, which can drop a real catch:
the label remains "caught", but the object is then displaced.

Wire (same for every arm): control owner, hand-closed, noisy and possibly late load, noisy touch, applied receipt carrying an attempt number
(late, lost, or stale), and a delayed, sometimes missing, sometimes wrong camera report (held / gone / there).
Policies never see truth, skill rates, regime, seed or future ticks.

Regimes: *unrelated preemption* (many external, few failure-triggered), *physical defeat* (few external, many failure-triggered),
*late or missing receipt* (30% never applied; receipts, load and camera late or lost).

## 3. Baseline and arms
All use the unmodified public `Loop` for choosing, pending bets, timeout and ledger. An arm is only a rule outside Loop that turns the wire into the flags Loop reads.
**Loop.observe always tests void before a miss, and the kernel may not be changed, so arm A is a wrapper outside Loop: it withholds the void flag
when the same observation already shows a miss.**
- **base**: named attempt; kept = closed and load; miss = closed for g ticks without load, or timeout W; any preemption voids.
- **A** fail-before-void: base, but a visible miss (closed without load, or the deadline tick) is tested before void.
- **B** explicit physical outcome: base's provisional verdict waits 2+2g ticks for the camera, whose report overrides it.
- **C** parent survives handoff: clock pauses during preemption; on return, closed -> load check, never closed -> void, closed earlier but now open -> last load before handoff.
- **D** postcondition dwell: 1+g agreeing load readings in a row for kept or missed; void as base.
- **E** applied-only credit: base, but credit needs this attempt's receipt (waits up to 2g ticks), otherwise no credit.
- **F** competing causes: posterior over caught, slip, strike, unrelated, unapplied with rounded hand-set likelihoods, not fitted.
- **G** conservative unknown: credit only with receipt, closure, consistent load and no preemption; otherwise unknown.
- **H** hierarchical settlement: applied and closed? then load; else contact, preemption, receipt; the camera may only fill in a "none".
No arm is a pure control, so all eight can be nominated.

## 4. Budget
Same wire, attempts, slot length and Loop. Every policy, the baseline included, gets the same 12-point tuning grid (g in 0..3, W in 12,16,20)
on the same scratch seeds (24 blocks per regime, strings "l09-scratch-*", disjoint from dev-v1). One setting per policy across all regimes.
Arms are allowed to wait; waiting is charged in follow-up utility.

## 5. Primary score
Balanced ledger accuracy: mean over the truth classes present (caught, failed, none) of the fraction given the right credit (kept, missed, no credit).
Unknown is "no credit". Always giving no credit scores 1/3.

## 6. Guards
1. **Follow-up utility** (0-1 per slot): kept -> place; missed -> relook and retry; no credit -> resume without looking; unknown -> look.
   Payoffs: place 1 if in hand, otherwise 0; resume 1 if object at rest and retry draw succeeds, otherwise 0; relook .75 if retry draw succeeds;
   look .65 if in hand, or .65 if retry succeeds. Multiplied by 1-.01*settlement tick. These payoffs are assumptions.
2. **False blame**: share of truth=none slots recorded as missed.
Also reported: excused failures (truth=failed, not recorded as missed), and mean settlement tick.

## 7. Pass mark for confirmation (36 fresh pairs)
All must hold: mean effect >= +.05; no regime below -.02; at least 27 of 36 pairs won; utility mean difference >= -.01 and no regime below -.03;
false blame up by no more than .03 in any regime. Otherwise the result is negative.

## 8. What would disprove it, controls, and how a neutral learner could win
- Disproof: no arm beats base in *physical defeat*, or the winner's gain persists when its evidence is replaced by another slot's (placebo).
- No-signal control: feed the rule touch, owner label, receipt and camera from an unrelated slot. Ablation: remove one channel at a time.
- Nuisance sensitivity: double sensor error; vary how often a failure triggers a reflex. Scratch seeds only.
- A neutral learner wins when preemptions are truly unrelated: voiding is then almost always right, settles early and costs nothing.
- Known bias to attack: the author wrote both world and rules F and H, so their evidence model resembles the generator.
