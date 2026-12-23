# L13: what is the cheapest useful kind of practice?

**Result: no strategy earned promotion. Uniform practice was hard to beat once falls and executed steps were paid for.** The best arm, G (retry the last failure), gained
+0.013 [+0.009, +0.017] on average but lost in costly recovery. It misses the preregistered pass mark (+0.02, no regime below -0.01), so I recommend not spending a confirmation draw.
Synthetic skill graph only; this says nothing direct about a physical G1.

## Discovery: change in frozen test success against uniform practice

288 of 288 pairs, 12 seed blocks per regime, 120 episodes per block, nothing excluded. Brackets are 95% bootstrap intervals over blocks, not corrected for eight arms sharing the same 36 environments.

| Arm | Easy reset | Costly recovery | Unseen combinations | Mean | W/L/T |
|---|---|---|---|---|---|
| G counterexample replay | +0.039 [+0.031, +0.048] | -0.016 [-0.022, -0.010] | +0.016 [+0.010, +0.022] | +0.013 | 24/12/0 |
| A hardest first | +0.088 [+0.075, +0.103] | -0.075 [-0.084, -0.065] | -0.000 [-0.010, +0.009] | +0.004 | 18/18/0 |
| C novelty | +0.001 | -0.004 | -0.018 | -0.007 | 9/27/0 |
| F recovery-tethered play | -0.010 | -0.003 | -0.026 | -0.013 | 8/28/0 |
| E learning progress | -0.027 | -0.011 | -0.011 | -0.016 | 7/29/0 |
| B nearest success frontier | -0.058 | -0.027 | -0.051 | -0.045 | 0/36/0 |
| D uncertainty | -0.070 | -0.036 | -0.049 | -0.052 | 0/36/0 |
| H frontier and rehearsal | -0.120 | -0.056 | -0.083 | -0.086 | 0/36/0 |

| Regime | Uniform score | Best reachable score | Uniform on odd skills | Competence lost | Falls / trials / cost |
|---|---|---|---|---|---|
| Easy reset | 0.510 | 0.895 | 0.344 | 0.018 | 59 / 80 / 173 |
| Costly recovery | 0.431 | 0.893 | 0.285 | 0.015 | 47 / 61 / 320 |
| Unseen combinations | 0.230 | 0.473 | 0.124 | 0.010 | 58 / 80 / 179 |

"Best reachable" assumes perfect knowledge of everything practice can reveal. On scratch seeds uniform practice with 20 times the budget got within about 0.02 of it, so the baseline is not capped.

### Guards
- **G:** odd skills +0.047, -0.004, +0.027. Competence lost -0.002, -0.001, +0.001. Cost +9%, 0%, +8%. All within the preset limits.
- **A:** odd skills +0.127, -0.054, +0.022. Cost +39%, 0%, +35%. Fails on odd skills in costly recovery and on cost in the other two.
- `lost` barely moved for any arm (at most 0.006), so forgetting was not really tested here.

## Why the winner is not convincing

Two advantages are not better teaching: replay skips distractors that sometimes succeed, and at equal trials it runs more paid steps. G's gain over uniform:

| Condition | Easy reset | Unseen combinations |
|---|---|---|
| Discovery | +0.039 | +0.016 |
| Equal cost instead of equal trials (planned) | +0.017 [+0.003, +0.031] | +0.016 [+0.004, +0.029] |
| No distractors (planned) | +0.017 [+0.000, +0.035] | +0.015 [+0.001, +0.028] |
| Both (added afterwards, not preregistered) | +0.006 [-0.002, +0.014] | +0.006 [-0.007, +0.019] |

A's easy-reset gain also disappears: +0.006 at equal cost, and -0.040 [-0.050, -0.030] with both corrections. It wins by buying more steps per trial.

**Price of a fall** (cost cap 320). Hardest-first and replay pay only while falls are cheap; the sign changes between 1 and 3.

| Cost per step home | 0.25 | 1 | 3 | 6 |
|---|---|---|---|---|
| A | +0.072 | +0.030 | -0.075 | -0.065 |
| G | +0.020 | +0.018 | -0.015 | -0.015 [-0.028, +0.001] |

- **No-signal control.** With shuffled outcomes G falls below uniform in all three regimes (-0.025, -0.044, -0.027), so it does use its failures. A keeps +0.027 of its +0.078 in easy reset. B does no better with real outcomes than with shuffled ones.
- **Distractors.** Removing them leaves B, D and H below uniform in easy reset and unseen combinations. In costly recovery B and D become level with uniform and H still loses.
- **Novelty.** In unseen combinations C loses 0.033 when distractors keep looking new and 0.002 when they do not. In the other regimes the trap made little difference.
- **Transfer.** Sharing weights within a family raises single-step accuracy on ordinary skills from 0.37 to 0.71 in easy reset, and from 0.17 to 0.50 on unseen combinations. Odd skills gain only 0.02 to 0.03. No net harm from sharing appeared, so negative transfer shows up here as missing help. (Added afterwards.)

## Counterexample
Costly recovery, first seed block, episode 55, the episode in that block where G trails most: uniform 0.756, G 0.363, both at cost 320. G tried one skill (chain of 2) 10 times in trials 45 to 57, nine of them
failing at the second step, and repeated a four-step chain six times in a row, failing at step 2 each time. It ran 59 trials with 49 falls; uniform ran 69 with 39. Full trace: `analysis/cex.log`.

## What was predicted
- The first design predicted that B and H would win. That was wrong.
- The preregistration predicted G about +0.01 with a loss in costly recovery, and A strong in easy reset and poor in costly recovery. Both held, but scratch runs had already shown these patterns, so they are not independent predictions.
- My first guess at how G fails, one impossible skill, was also wrong. The test that breaks it uses very dear falls.

## Doubts a reviewer should attack
1. **Whole-chain trials.** Every trial rehearses all prerequisites. That favours uniform and long chains over B, D, F and H. A world where a skill can be practised alone could reverse their order.
2. **Weak versions of B, D, F and H.** Each is one simple rule. The best settings of C, D, E, F and H were the most uniform-like ones on their grids, so "less of it is better" may continue past the grid.
3. **Unequal tuning.** B and H had three scratch rounds, A had a single setting and the others two. B was biased towards distractors at first; I fixed that on scratch seeds and disclosed it in the notes.
4. **Fixed learner.** One update rule and one softmax temperature. A learner that forgets more might reward rehearsal.
5. **Unseen combinations** has no fall price, so it says nothing about costly generalisation.
6. **"Same number of trials"** in the card conflicts with charging returns. I used a trial cap plus a cost cap; in costly recovery the arms finish different numbers of trials.

I would change my mind if replay beat uniform by 0.02 or more at equal cost with no distractors, or if a frontier rule beat uniform where single skills can be practised alone.

## Reproduce
Python 3.13.18, Linux, 4 cores, standard library. Discovery took 181 s CPU and 182 s wall. The four-shard merge is byte-identical (sha256 `1279bac7e5bfbbd26558577a15c9a61270e5998d8077d5249ba91f4c50d05b67`).
All 13 lab tests pass. Not frozen, not confirmed.

```sh
python3 -I -B tests/test_L13.py
python3 -I -B campaign.py run L13 out/L13/discovery.json
python3 -I -B campaign.py score L13 out/L13/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L13 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L13 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L13/discovery.json
for f in an cex sens_cost sens_world sens_signal extra1 extra2; do python3 -B analysis/$f.py; done
```
The sensitivity runs use the discovery seeds with 30 to 60 episodes per block, so their uniform scores differ slightly from the ledger. `analysis/` also holds the scratch tuning logs and the two earlier versions of the study.
