# L13 review: practice

**Verdict: valid, but a negative result. Do not freeze.** The best arm, G (retry the last failure), gained +0.013 and lost 0.016 in costly recovery, so it misses its own pass mark. I agree with the lab's recommendation. The conclusion must be narrowed, though: it holds when every trial runs the whole chain of prerequisites. When a skill can be practised alone and falls are cheap, retrying failures and hardest-first both beat uniform practice clearly.

## Pass mark (preregistered)
All of: mean gain at least +0.02 with a 95% interval above 0; no regime below -0.01; at least two regimes at +0.02 or more, each with 9 of 12 wins; odd skills no more than 0.02 below base and competence lost no more than 0.01 above base; cost no more than 10% above base. G fails the first three.

## Checks

| Check | Result |
|---|---|
| Discovery rerun, four shards merged | byte-identical, sha256 `1279bac7...` |
| Lab tests | 13 of 13 pass |
| Files against preregistered checksums | match; the zip and the folder hold the same code |
| Method names | read only when choosing the policy |
| Leaks to the policy | none found: it sees the menu, prerequisites, tags and its own outcomes |
| Luck | fixed by trial and step, shared by all arms |
| Effort | same trial and cost caps; tuning was unequal (disclosed) |
| Mechanism ran | yes: with shuffled outcomes G falls below uniform (lab's log, not rerun) |

## My tests
Fresh seeds, 12 blocks of 60 episodes per cell; brackets are 95% block bootstraps. Score change against uniform.

**1. Can any practice order win here?** A chooser that can see the truth gained +0.116 (easy), +0.030 (costly) and +0.098 (unseen). It is a simple rule, not an upper bound. There is room in two regimes, so uniform is beatable in principle. Costly recovery may leave little to win.

**2. Skills practised alone, tested in full chains.** This is the lab's first doubt.

| Setting | A hardest first | G replay | B frontier |
|---|---|---|---|
| Falls cheap, equal cost, no distractors: easy | +0.080 [.069, .090] | +0.066 [.048, .084] | -0.051 |
| Same: unseen combinations | +0.068 [.054, .082] | +0.058 [.046, .070] | -0.009 |
| Falls dear, cost cap that binds, no distractors | -0.009 [-.029, .010] | -0.003 [-.020, .013] | -0.025 |

The lab expected B, D, F and H to benefit from this change. They did not: B and H never came out ahead at any setting I tried. A and G benefit. Under the lab's stated condition ("replay beats uniform by 0.02 at equal cost with no distractors"), it would change its mind in this world.

**3. Skill balance.** In unseen combinations, uniform draws a skill first, while B, C, D and F draw (skill, context) pairs and so visit distractors more. With the same balance, C goes from -0.018 to -0.004 and F from -0.026 to 0.000. Their reported losses there are mostly this sampling difference. B (-0.030) and D (-0.025) still lose.

**4. Fair replay in the lab's own world.** At equal cost without distractors, G gains +0.004 [-.006, .016] in easy reset and +0.012 [.004, .022] in unseen combinations. In costly recovery without distractors it loses 0.029. The negative result stands.

## What may be claimed
- With whole-chain practice, none of these eight rules is a convincing improvement on uniform practice.
- Not supported: "uniform practice is hard to beat" in general, or that novelty and recovery-tethered play are worse in unseen combinations.
- Worth a new study: failure-seeking practice where skills can be isolated and falls are cheap. These are my exploratory results, with arms picked after the lab's data.

Scripts and logs: `scripts/l13_adversarial.py`, `scripts/l13_followup.py`. In test 2 of the first script the 320 cost cap never binds; use the follow-up for dear falls.
