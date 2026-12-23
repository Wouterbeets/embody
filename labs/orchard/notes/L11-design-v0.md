# L11 design v0 (written before any code was run or any score seen)

Question: when is paying for a visiting mind actually worth it?

## World (a synthetic job line, not a robot or a cognitive claim)
- An episode is 240 ticks. Four stations (skills). Each tick one job arrives at a random station and gets one attempt. A true success is worth 1. A miss is a lost job.
- Station nominal reliability ~ U(0.60, 0.97), so repeated misses mean different things at different stations. Every policy gets 30 healthy receipts per station as past record.
- Receipts are noisy: 5% are flipped, both ways. Every 12 ticks the parent reports how many of the last 12 jobs truly succeeded, not split by station.
- Slumps: self-clearing dips (reliability x0.35 for 12 to 40 ticks), about 1.5 per episode in every regime. They are the honest source of false alarms.
- Faults last until repaired: reliability x U(0.05, 0.35). A fixable fault is repaired by a visitor with probability 0.85 per visit. 40% are shallow (a nudge can also repair them). An unfixable one is never repaired. Half of all faults also block the alternative decomposition.
- Visitor: fixed cost 8 jobs, arrives 16 ticks after the call, treats only the stations named in its brief. Naming a further station while a visitor is under way costs half a visit (4) and is treated on the same arrival. The visitor always says "done", so its claim carries no information.
- Nudge: cost 2, delay 4, repairs only shallow fixable faults (0.85). Diagnosis: cost 1.5, delay 3, names healthy/slump, fixable or unfixable, right 80% of the time, otherwise one of the other two at random. Alternative decomposition: each job at that station costs 0.3 extra and has reliability x0.9, unless the fault blocks it too.
- Regimes are fault mixtures. No policy is told the regime.
  - rare fixable fault: one fault with prob 0.45, fixable 0.9.
  - unfixable obstruction: one fault with prob 0.8, fixable 0.25.
  - two faults during one visit: fault 1 with prob 0.9; a second at another station 2 to 24 ticks later; each fixable 0.85.
- All luck is drawn before the first policy call and indexed by tick, or by station and ordinal of visit, so no action re-rolls it.

## Score and guards
score = (true successes - all charges) / 240, averaged over the episodes of a seed block, clipped to [0,1] at block level (clip counted).
Guards per episode: false_wakes = station-visits ordered while that station had no live fixable fault (healthy, slump or unfixable); missed = expected jobs lost to a live fixable fault. Also reported: visits, spend, unfixable wakes.

## Arms: one policy change each
- base: alarm on k misses in the last n receipts of a station; tuned k, n, cooldown, cap on calls per station, last-call cutoff, and whether one outstanding call blocks all stations or only its own.
- A pre-trouble trust: evidence is a log-likelihood ratio of receipts against the record from before the current trouble began.
- B live trust: alarm when a recency-weighted trust, including the trouble, falls below a level.
- C parent progress veto: base alarm, blocked while the parent's reported progress is near its usual rate.
- D decomposition change: on alarm use the alternative decomposition first; wake only if that also fails.
- E deduplicated debt: one open debt per station; no second call until the station has shown recovery.
- F warm nudge: nudge first, full visit only if the alarm persists.
- G cheap diagnosis first: diagnose on alarm, call only if told "fixable".
- H expected value of information: four-state Bayes filter; buy diagnosis or a visit when expected net value over remaining time is positive. Its rates are pooled round numbers, not the regime's.

## Predictions, before scores
1. G and H gain most in "unfixable obstruction", because calls there are mostly waste. G may lose in "two faults", where delay and the 20% wrong diagnosis cost real repairs.
2. C loses: progress pooled over four stations hides one broken station.
3. B is about equal to base. A is better than B because naturally weak stations stop raising alarms.
4. E is about equal to base if the tuned base already caps its calls.
5. The overall gain is small, because the tuned base already avoids most waste.

## How this is disproved / how a neutral learner wins
If never calling, or a random caller with the same number of calls, matches base, the world does not price visits meaningfully. If the best arm beats base by less than the effect of retuning base, then the lesson is tuning, not mechanism. If H wins only with rates near the true ones, it is knowledge of the generator, not the principle.

## Tuning effort
Scratch seeds only, pooled over the three regimes with equal weight. Base gets a larger grid than any arm. Each arm gets 64 configurations on the same seeds.
