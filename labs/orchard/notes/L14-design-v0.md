# L14 design v0 (written before any code or score existed)

**Question.** Does birth order change the architecture a learner discovers, and does that change what it can do?

**World.** Each "life" draws a random skill family. 12 raw channels (4 sight, 4 touch, 4 balance).
Three sensory parts s, c, l are each `op(channel, channel)` in one modality, op drawn from product/max/min/absdiff.
Recovery R and task stages T1, T2, T3 are each `op(u, v)`. Each operand is, with probability `share`, a sensory
part, otherwise a raw channel. So whether sight (or anything) is a prerequisite is a draw, not a rule.

**Learner (identical in all arms).** A library of binary units over channels and older units (capacity-bounded),
plus one sparse linear readout per skill. A lesson = one batch for one skill. The learner refits that skill, then
scans existing nodes and a fixed number of random new units for the one that best explains the residual.
Lessons cannot be replayed later except from a short per-skill buffer used when that skill is next practised.

**Intervention.** Only the order of one fixed multiset of lessons. k-th lesson of a skill has the same examples and
exploration draws in every arm.
- base: every round contains all seven skills, shuffled within the round
- A sight / B task (T1-T3) / C touch / D balance / E recovery: that block first, the rest interleaved as in base
- F: whole-skill blocks in random order (CONTROL). H: blocks T3,T2,T1,R,L,C,S (goal back to senses)
- G: learner picks the next skill by its own learning progress, same final counts

**Regimes.** stable; late sensor (a clean copy of one noisy modality appears halfway); new goal (an unseen
composite gets a few lessons after all practice, and is what is scored).

**Score.** Fraction of transfer cases (inputs outside the training distribution) performed within tolerance:
all three task stages, or the new goal. **Guards:** retention over the four non-task skills; worst single skill.

**Predictions.** B and H lose: task lessons are spent before the parts they need exist. A, C, D gain slightly, if
at all, because interleaving also yields parts early. E is near zero. G is near zero. Architecture (set of units)
will differ from base more than base differs from itself under another exploration draw, for blocked orders.
**Disproof.** If architecture distance between orders is no larger than that self-distance, the answer is no.
If B and H do not lose, "parts first" is wrong. **Neutral learner wins if** parts arrive early enough anyway.

**No-signal ablation.** Give each skill a private library: order must then have exactly zero effect.
**Tuning rule.** Difficulty is tuned on scratch seeds with `base` and an oracle only; arms are not compared until
the design is final.
