# L12 design v0, written before any code was run or any score seen

**Question.** Can a small learned predictor choose interventions better than a tuned phase-aware linear rule?

**World.** A carried load sways on a walking base. State: lean x, velocity v, gait phase, load, floor roughness.
An autopilot stabilises with limited authority, which load reduces, so big disturbances escape it. Falling (|x|>1) ends the episode.
Interventions: CONTINUE (1 tick, full progress), BRACE (more authority, partial progress), STEP (moves support under the
lean, but only the foot on the leaning side when it is free; otherwise it stumbles), STOP (most authority, long, no progress).
Pushes, sensor noise, phase, load and floor are drawn for the whole episode before the first policy call.

**Observation, same for all arms.** Noisy lean, velocity, phase, load, a weak vibration cue for roughness, and a background
channel. Background agrees with roughness 90% of the time in training but has no effect on the plant.

**Regimes.** Training distribution is identical in all three. Test: seen (same distribution); held-out load (heavier than any
trained); spurious background (agreement flipped to 10%).

**Budget.** Equal simulated episodes for every arm. Baseline spends all of them on closed-loop search. Learners spend half on an
exploratory log (shared labels) and half on closed-loop tuning of their decision thresholds, with the same search algorithm.
Every seed block retrains from scratch, so blocks include training luck. Train, tuning and test episodes are disjoint streams.

**Baseline.** Linear danger index of all observed channels, separate thresholds for foot free / foot busy, tuned directly on the
closed-loop score. It encodes the plant's actual phase structure, so it is a serious competitor.

**Arms.** A logistic fall risk replaces the index. B the same with a tiny MLP. C per-action linear k-step dynamics plus MLP
residual, choice by tuned cost on the predicted state. D MLP predicting fall and progress per action. E D plus an auxiliary
forecast of future state from the shared latent (not a JEPA replication). F D with BRACE/STEP predictions swapped at
decision time. G D trained with shuffled action labels. H three-member D ensemble that defers to a tuned rule when unsure.
**F and G are controls and cannot be nominated.**

**Primary.** Mean over test episodes of (upright at the end) x (progress fraction), in [0,1].
**Guards.** Fall rate; stumble count (STEP with the wrong foot). Also training updates, simulated ticks, stops, abstentions.

**Causal prediction.** Action-conditioned arms (D, E, H) can gain only where the best choice depends on interactions the rule
lacks. I expect D/E/H within +/-0.03 of the rule on seen perturbations, A/B no better than the rule (same ladder, indirect
objective), all learners losing ground under the flipped background, F clearly worse, G worse than D.
**Disproof.** If G matches D, action-conditioned information is not what helps. If no non-control arm beats the rule on the
equal-weight mean, the answer in this world is no.
**How the neutral side could win.** Direct closed-loop search optimises the actual score; learners fit a proxy under an
exploratory policy, so they can lose even with better predictions.
