# L12: can a small learned predictor improve intervention choice over a rule?

**In this synthetic plant, yes, if it predicts the outcome of each action.** The best arm, E, scored 0.059 above the tuned
phase-aware rule (95% interval 0.041 to 0.077), gained in all three regimes and fell less often. Learned *risk* scores
that do not look at the action (A, B) and a learned dynamics forecast (C) did worse than the rule overall. This is one
discovery run, not frozen, confirmed or reviewed, and it says nothing about a physical robot.

## Result by arm

Score = progress / 100 if still upright at the end, else 0, averaged over 200 unseen episodes per block. Effects are paired
differences from the rule, 12 blocks per regime. The rule scored 0.718 / 0.558 / 0.553.

| Arm | Seen | Held-out load | Spurious background | Mean (95% interval) | Block W/L |
|---|---|---|---|---|---|
| E outcomes + shared latent forecast | +0.044 | +0.077 | +0.056 | **+0.059** (+0.041, +0.077) | 32/4 |
| D action-conditioned outcomes | +0.041 | +0.073 | +0.055 | **+0.056** (+0.035, +0.077) | 31/5 |
| H ensemble with abstention | +0.022 | +0.071 | +0.037 | +0.043 (+0.027, +0.060) | 26/10 |
| B tiny MLP risk | +0.017 | -0.112 | +0.018 | -0.026 (-0.054, -0.002) | 20/16 |
| A logistic risk | +0.020 | -0.169 | +0.065 | -0.028 (-0.057, -0.001) | 23/13 |
| C residual dynamics | -0.076 | -0.113 | +0.029 | -0.053 (-0.078, -0.029) | 10/26 |
| G shuffled placebo (control) | -0.253 | -0.244 | -0.110 | -0.202 (-0.240, -0.166) | 0/36 |
| F action swap (control) | -0.524 | -0.544 | -0.416 | -0.495 (-0.514, -0.474) | 0/36 |

There were no ties. Intervals resample whole blocks within each regime and are not adjusted for eight arms. All arms share the
same 36 environments and baseline results, so the rows are not independent.

## Guards

| | Seen | Held-out load | Spurious background |
|---|---|---|---|
| Fall rate, rule | 0.108 | 0.287 | 0.142 |
| Fall rate, E | 0.049 | 0.086 | 0.113 |
| Fall rate, D | 0.053 | 0.113 | 0.130 |
| Fall rate, H | 0.076 | 0.155 | 0.147 |
| Stumbles per episode, rule | 0.003 | 0.003 | 0.002 |
| Stumbles per episode, E | 0.038 | 0.086 | 0.080 |

E, D and H satisfy every numeric line of the preregistered pass mark on discovery data. That mark is meant for confirmation, so this
is not a pass. **Stumbles rose** from almost none to as many as 0.09 per episode in E. This is inside the 0.25 limit, but it is a real regression.

## What the controls and predictions say

- **Action information matters.** D beats G by 0.259 and F by 0.551. Swapping two of D's action predictions destroys it.
- **The shared forecast adds nothing detectable.** E minus D is +0.003 (-0.005 to +0.011). E ranks first by chance as much as merit.
- **Predicting risk alone is not enough.** A and B help a little under trained loads and fail under heavier ones.
- **Predicted correctly:** D and E ahead, more so on held-out load; H between; C, F and G behind; A and B failing on held-out load;
  every non-control arm losing score when the cue stopped being informative.
- **Predicted wrongly:** A gained 0.065 in the spurious regime, where I expected it to be near the rule. C also came out slightly ahead there.

## Best possible scores

Measured on scratch seeds. The first row is the rule family tuned directly on each test regime with 18,000 episodes, best of
three searches. The second is a planner that sees the true future, an unreachable reference.

| | Seen | Held-out load | Spurious background |
|---|---|---|---|
| Rule family, tuned on that regime | 0.747 | 0.680 | 0.689 |
| Clairvoyant rollout | 0.903 | 0.867 | 0.887 |
| E in discovery | 0.762 | 0.635 | 0.608 |

No regime is saturated. **On held-out load and spurious background, a rule tuned for that condition would beat E.** The learner's edge there is
that it transfers better from the same training data, not that rules cannot do the job.

## Was the rule given a fair chance?

All on scratch blocks, equal-weight mean over regimes:

| Policy | Training episodes | Blocks | Mean score |
|---|---|---|---|
| Rule, search used in the study | 1,200 | 24 | 0.621 |
| Rule, six other searches | 1,200 | 24 each | 0.567 to 0.599 |
| Rule, search used in the study | 12,000 | 6 | 0.628 |
| Rule, best of three restarts | 12,000 | 6 | 0.633 |
| D | 1,200 | 24 | 0.654 |
| E | 1,200 | 24 | 0.658 |
| D without its hidden layer | 1,200 | 24 | 0.582 |

Ten times more search did not close the gap, though those rows use only 6 of the 24 blocks. Removing D's hidden layer put it below the
rule, so the gain needs interactions as well as action conditioning.

**Sensitivity (8 scratch blocks, trained load, only the cue changed).**

| Cue agreement at test | 1.0 | 0.9 (trained) | 0.7 | 0.5 | 0.3 | 0.1 |
|---|---|---|---|---|---|---|
| Rule | 0.766 | 0.722 | 0.655 | 0.599 | 0.547 | 0.510 |
| D | 0.816 | 0.757 | 0.648 | 0.576 | 0.511 | 0.453 |
| E | 0.816 | 0.750 | 0.643 | 0.566 | 0.503 | 0.446 |

**This disagrees with discovery in the spurious regime.** At 0.5 agreement, D and E are behind the rule by 0.023 and 0.033 here, but ahead by
0.055 in discovery. On 24 other scratch blocks they were level or slightly ahead (0.567 and 0.575 against 0.564). The spurious-regime
gain is therefore not reliable, and a cue that actively misleads (0.3 or 0.1) favours the rule.

**Training budget (D, 6 scratch blocks; seen / held-out / spurious).** 600 episodes: 0.713 / 0.533 / 0.504. 1,200: 0.760 / 0.643 / 0.575.
2,400: 0.777 / 0.670 / 0.622. The rule scored 0.733 / 0.608 / 0.541 at 1,200 on the same blocks, so with half the data D loses.

## Training cost

All arms use 1,200 simulated episodes. The rule needs no gradient training. Weight updates in one example block: A 0.9 million,
H 9.0, B 10.0, C and D 11.2, E 13.7. Training and testing takes under 1 s for the rule and about 3 s for D or E on one CPU core.

## Counterexample

Block `E/held-out load/07` (seed 3218770149219972), E's worst held-out block: 0.522 against 0.566. In test episode 3, load 1.58, a bump of 1.83 arrives
at tick 10 while both policies are bracing.

| Tick | Foot on leaning side | E | Rule |
|---|---|---|---|
| 12 | free (0.96) | **BRACE**, lean 0.16 | STEP, lean 0.17 |
| 15 | not free (-0.03) | STEP, lean 0.28 | BRACE, lean -0.31 |
| 18 | not free (-0.81) | STEP, lean 0.54 | BRACE, lean -0.25 |
| 21 | | **fell** | upright, finishes with 0.761 |

E lets the good moment to step pass, then steps with the wrong foot, which pushes it further over. The rule cannot make that mistake because its
structure forbids stepping on a busy foot. Over the 200 episodes, 13 fell only with E, 37 only with the rule, 14 with both.

## Doubts a reviewer should attack

1. **Unequal hand development.** I adjusted the learners' label window, epochs and starting points after seeing scratch scores, because early versions
   lost to the rule. The rule had less of this. Every setting was fixed before discovery, and the preregistration lists the changes.
2. **I changed the world during development**, partly so that the cue mattered. Letting BRACE absorb bumps rewards anticipation. Other
   plants may give another answer.
3. **The spurious regime.** See the disagreement above. It became 0.5 agreement instead of the 0.1 in design v0, where the rule wins.
4. **The held-out gain partly reflects an unstable rule.** Its block scores there range from 0.39 to 0.66.
5. **E is not better than D.** If a freeze picks E by the automatic ranking, do not read it as support for latent forecasting.
6. **C may be weak by construction.** It forecasts the average outcome, which hides bump risk. A forecast with spread was not tested.
7. **The placebo G was retuned**, so its loss shows missing action information rather than a mis-set threshold.

I would change my mind if confirmation gave a mean effect below 0.02, if a rule with an explicit cue-by-roughness or load-by-lean term matched D at the
same budget, or if the gain vanished with a different bump model.

## Run record

- Python 3.13.18, Linux, 4 cores. Standard library only.
- Discovery: 288 of 288 pairs, 0 exclusions, 36 blocks, 200 scored episodes per arm per block. Run once, no repair used.
- Time: 721 s wall, 711 s CPU, one serial runner in resumable batches of at most 60 pairs.
- Four shards run one after another and merged: byte-identical to the single run (`cmp`). 690 s wall, 684 s CPU.
- Tests: `test_runner.py` 7 of 7, `tests/test_L12.py` 13 of 13. One is a fixture where D loses to a cue-blind rule.
- Development and sensitivity scripts, never the campaign runner, ran up to four at a time on scratch seeds.
- `studies/L12.py` keeps two in-memory caches of pure functions, to avoid refitting the same rule eight times. The shard comparison checks that they do not change results.
- Source fingerprint: `5adb2dd1e890cbc5805bd33f171c7fff35dccfad8669075f197795dd5018d54d`
- `discovery.json` sha256: `776a99735b9291c4c8b5f3d2cc051243993d58197a4c3cd7df4325ded8a1d71c`

```sh
python3 -I -B test_runner.py
python3 -I -B tests/test_L12.py
python3 -I -B campaign.py run L12 out/L12/discovery.json --limit 2
python3 -I -B campaign.py run L12 out/L12/discovery.json --limit 60   # repeated until 288/288
python3 -I -B campaign.py score L12 out/L12/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L12 parts/p$i.json --shard $i 4 --limit 40; done   # twice each
python3 -I -B campaign.py merge L12 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L12/discovery.json
```

Analysis scripts and logs are in `analysis/` in the lab folder, not in the zip.
