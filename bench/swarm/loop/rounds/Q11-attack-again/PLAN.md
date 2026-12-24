# Plan: attack the loop again

Written before any attack was scored. Everything runs against a private copy of the state; nothing is frozen on the shared one.

**1. Reading the code first.** Suspicions, each to be turned into a body or a test that wins, or dropped:

| Suspicion | Would count as a hole if |
|---|---|
| The judge refuses to judge when a champion trial fails for any reason but `body_error`. A hang, or a command the world chokes on, is such a reason | a body can win the crown and then never be examined against |
| Notes and error output have no size limit | a body can fill the machine's disk |
| Trials run family by family, and every body runs as the same user | a body can learn which trial it is in |
| The world's fingerprint is checked once, when the judge starts | an edit between exam and replay goes unnoticed |
| Every reign may lose a little in a family or a guard | ten honest promotions add up to a clearly worse body |

**2. Upright sliding.** Evolution strategies on a fast copy of `robo12-v2` (C, same physics, checked against the kit), one search per
way of cheating: feet never leave the floor, both feet leave together, fall forward and be stood up again. The score to beat is the
v2 champion's, and the number that matters is champion plus minimum gain. On `g1-floor`: the champion's networks with wrong or
shrunken commands, and standing, leaning or shuffling in place. *Drop it if* three separate searches stay below half the champion's score.

**3. Rare disasters.** Reigns of 20 exams under the whole rule with the replay, disasters in 0.5% to 5% of trials, noise resampled from the
shared practice records. Also for bodies that are truly better: the replay must not cost many of them. Compare 150 trials with
stopping early, and with a replay that looks at the lower tail.

**4. The judge.** Kill it before and after every write, during the exam and during the replay, and compare the final verdict
with an undisturbed run. Two judges at once in the replay. Edit the rule, the world, the replay's trials and the bodies between the two.

**5. Cards.** The five practice cards with the fewest trials behind them that can be tested with bodies already in the repository, each on at
least 40 fresh practice trials per arm (seeds from 700000). A card's claim is wrong if the paired difference has the other sign or is within
two standard errors of zero.

**Fixes** need a test that fails on the old code, and 20 champion trials per track that match to the last digit.
Changes to a score or to the rule go to the loop's thread as proposals.
