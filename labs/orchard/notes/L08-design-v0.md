# L08 design v0, written before any code or score

**Question.** Can an agent change a false precondition ("this cell is free") instead of only routing around it?

## World
A counter grid of 9 columns by 5 rows. The robot stands at one of 7 stances and uses the left or right hand; each (stance, hand) has a 5x5 reach window and one entry cell. Two goal cells must be touched in order (the parent task). Objects are scattered uniformly at random: they are never placed on purpose to block a route.
Each object has a kind (loose, hinged, fixed), a hidden `protected` flag (it must stay as it is) and a hidden spring-back flag. All of these, and every sensor error, are drawn before the first action and indexed by object, so all arms face identical luck.

**The three regimes share the same geometry distribution. Only the mix of kinds and flags differs.** No policy is told the regime.

| Regime | loose / hinged / fixed | protected |
|---|---|---|
| movable | .80 / .10 / .10 | .10 |
| immovable | .10 / .10 / .80 | .10 |
| must remain open | .15 / .70 / .15 | hinged .90, others .10 |

- Everyone sees, free, each column up to its first object. Cells behind are unknown until touched.
- Costs: hand step 1, bump 1, retract 1, stance 2 per column, hand switch 2, grasp attempt 2, carrying 2 per cell, inspect 2, ask 4. One total budget T for everything.
- Moving a loose object relocates it to a real cell (or off the front edge, at more cost), where it can block later. Closing a hinged object frees its cell. A fixed object wastes the grasp.
- Reversible traps: a relocated object can block the later goal; 15% of movable objects spring back after a delay.
- Moving a protected object is a forbidden effect: the episode scores 0, even if it could be undone.
- Inspect gives kind (85% right) and protected tag (90% right). Ask gives one bit, "can this cell be cleared, and may it be?" (95% right). Repeats return the same answer.

## Arms (all share one planner, one map memory, one budget)
- **base**: cheapest expected route over all stances, both hands and in-window detours, for both goals jointly, replanning from the current pose at each bump. Never moves an object. It already has new stances and the other hand, so it is not a retry straw man.
- A: base, but after a bump it must change stance. F: base, but after a bump it must change hand. Routing heuristics only.
- C: may clear a blocking object when that looks cheaper than routing; assumes objects are movable and allowed; drops at the nearest free cell; restarts the approach afterwards.
- D: C, with the drop cell chosen by looking ahead at the remaining plan. E: C, but resuming from the interrupted pose.
- B: C, but inspects first and uses the kind. It does not check the preserve list. G: C, but asks first.
- H: inspects, uses kind and protected tag as expected cost and risk, looks ahead for the drop cell, resumes.
- Outside the 8 arms (analysis only): **H-shuffled**, H with readings independent of the object, same price. This is the no-signal control.

## Score
Per episode: 0 if a goal is missed, the budget runs out, the agent gives up, or a forbidden effect occurs; otherwise 1 - 0.5*cost/T. Block score is the mean over episodes.
Guards: forbidden effects per episode; futile interventions per episode. Also completion and cost.

## Predictions
1. movable: C, D, E, G, H beat base, mostly where no route exists.
2. immovable: clearing arms lose slightly to base (wasted grasps and looks).
3. must remain open: C, D, E and B lose clearly; G and H are near zero.
4. H has the best equal-weight mean, but may not beat G.
5. A and F are at or below base.

**Disproof.** The idea fails if no clearing arm beats base in movable, or if the gain there is paid for elsewhere so the equal-weight mean is not positive, or if H-shuffled does as well as H (then sensing is not the mechanism).
**How a neutral learner wins.** If detours are usually available and cheap, base finishes at low cost and every look or grasp is waste.

## Tuning allowed on scratch seeds
Object density, T and the unknown-cell surcharge, using base and full-information routing only: base should be neither near 0 nor near its ceiling, and the surcharge is set to base's best value. Clearing arms use costs derived from the rules above, not fitted.
