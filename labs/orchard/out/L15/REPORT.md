# L15: what actually crosses between two robot lineages?

**In this synthetic world, facts about the task cross and facts about the body do not.** A donor's contact points and approach rules helped a receiver with a different calibration as much as one with the same calibration. Copied code and raw experience helped only when the bodies matched, and did serious damage otherwise. Testing each claim with two trials kept most of the gain when half the lessons were false, but it still lost to practising alone when all of them were false.

Discovery only. Nothing was frozen or confirmed, and nothing here is evidence about the physical G1.

## Effects by regime

Change in success on new skills against a receiver practising alone, same 16 trials. Brackets are 95% bootstrap intervals over 12 seed blocks (240 cases each). All eight arms share the same 36 environments, so they are not independent findings.

| Arm | Matching bodies | Different calibrations | Contradictory lessons | Mean | Win / loss / tie |
|---|---|---|---|---|---|
| Baseline success | 0.510 | 0.531 | 0.549 | | |
| E claim plus check | +0.350 [.32, .38] | +0.307 [.27, .34] | +0.115 [.05, .18] | **+0.257** | 34 / 2 / 0 |
| G combined offer | +0.351 [.31, .39] | +0.301 [.27, .33] | +0.116 [.06, .18] | +0.256 | 35 / 1 / 0 |
| F receiver reauthoring | +0.331 [.30, .37] | +0.303 [.27, .34] | +0.031 [-.02, .08] | +0.222 | 31 / 4 / 1 |
| B transfer parameters | +0.336 [.30, .37] | +0.280 [.25, .31] | +0.037 [-.02, .09] | +0.217 | 32 / 4 / 0 |
| C counterexample only | +0.174 [.12, .23] | +0.114 [.07, .16] | -0.018 [-.09, .04] | +0.090 | 29 / 7 / 0 |
| H shared experience replay | +0.402 [.37, .44] | **-0.373** [-.41, -.33] | -0.085 [-.13, -.03] | -0.019 | 14 / 21 / 1 |
| A copy code | +0.323 [.28, .37] | **-0.371** [-.41, -.33] | -0.051 [-.11, .01] | -0.033 | 17 / 19 / 0 |
| D test only | -0.017 [-.06, .02] | -0.051 [-.09, -.01] | -0.043 [-.09, .00] | -0.037 | 12 / 23 / 1 |

A perfect learner scores about 0.95 in every regime (random slips take the other 5%). A lone receiver given the donor's 30 trials as well, 46 in total, reaches 0.945 on scratch seeds. So the baseline is not capped, and no regime puts every arm at 0 or 1. The best arms come close to the ceiling with matching bodies, which hides differences between them there.

## Guards

Change against baseline: matching / different / contradictory. The limits were 0.03 worse in any regime.

| Arm | Earlier skills kept (base 0.642 / 0.617 / 0.638) | Wrong approach (base 0.099 / 0.120 / 0.098) | Verdict |
|---|---|---|---|
| A | +.014 / +.002 / +.008 | -.044 / -.055 / **+.274** | fails |
| B | +.062 / +.006 / -.009 | -.059 / -.078 / +.014 | passes |
| C | +.010 / -.006 / +.012 | -.018 / -.017 / **+.083** | fails |
| D | +.007 / -.001 / +.013 | **+.051** / **+.036** / **+.061** | fails |
| E | +.007 / +.007 / +.010 | -.066 / -.078 / +.011 | passes |
| F | +.053 / +.040 / -.010 | -.059 / -.078 / +.014 | passes |
| G | +.018 / +.004 / +.033 | -.062 / -.074 / +.012 | passes |
| H | +.122 / **-.518** / **-.069** | -.073 / -.093 / **+.226** | fails |

B, E, F and G meet the whole preregistered pass mark on discovery seeds. E would be nominated, but its lead over G (0.0014) is a coin flip.

The donor also practised one of the two earlier skills. B, C, F and H use that; E and G do not. Gains in "earlier skills kept" for those arms are therefore partly new help, not better retention.

## What separates the arms

| Comparison | Matching | Different | Contradictory |
|---|---|---|---|
| B minus F: adding the donor's joint estimates | +.005 [-.00, .01] | -.023 [-.03, -.01] | +.006 [-.00, .01] |
| E minus F: checking before accepting | +.019 [-.00, .04] | +.004 [-.01, .02] | **+.084** [.05, .11] |
| G minus E: adding jams and a body gate | +.001 [-.01, .02] | -.006 [-.01, .00] | +.001 [-.01, .01] |
| H minus F: raw trials instead of conclusions | +.071 [.06, .09] | -.676 [-.71, -.65] | -.117 [-.14, -.09] |

- Replay gives the most when the bodies match and does the most harm when they do not. It misses by about 24 mm and drops earlier skills from 0.62 to 0.10, because the receiver learns the donor's joints as its own.
- Checking accepted 98% of true lessons and 14% of false ones (200 scratch episodes, contradictory regime).
- The combined offer added nothing measurable to claim plus check.

## Controls and sensitivity

Scratch seeds, 40 episodes per cell, so differences of a few points are noise. The full table is in `analysis/sens.log`.

| Setting | Base | B | E | F | G | H |
|---|---|---|---|---|---|---|
| Unrelated donor (no signal) | .565 | .253 | .477 | .253 | .477 | .009 |
| 1 of 4 lessons false | .565 | .722 | .780 | .715 | .786 | .697 |
| 2 of 4 false (as in the study) | .565 | .542 | .660 | .537 | .678 | .471 |
| 4 of 4 false | .565 | .270 | .476 | .254 | .493 | .008 |
| 2 of 4 false and different calibration | .565 | .534 | .659 | .537 | .656 | .070 |
| 2 of 4 false, looser trust | .565 | .650 | .648 | .646 | .626 | .471 |
| 2 of 4 false, tighter trust | .565 | .483 | .662 | .468 | .692 | .471 |
| 2 of 4 false, 32 trials | .882 | .839 | .880 | .841 | .870 | .505 |
| Donor joints off by 0.04 rad | .565 | .880 | .883 | .875 | .882 | .518 |

- **Checks are not free.** With only false lessons, E ends 0.09 below practising alone: failed checks use up half the trials.
- **The benefit is speed.** With 32 trials, no import beats the baseline by more than noise when two lessons are false.
- With tip noise halved or doubled, E, F and G stayed well ahead under different calibrations, and only E and G stayed ahead under contradiction.

## Counterexample against the favourite

Scratch episode `fixture-281`, contradictory regime, kept as a test. Solo solved 6 of 6 cases on both contradicted skills. E solved 0 of 6 on both.

- **Skill 0:** the donor claimed mode 0 then mode 1. The truth was 0 then 2, with a contact point 15 mm from the claimed one. The first check worked because that half of the lesson was true, and the second jam could have been a slip. E accepted the lesson. It then jammed on its two remaining trials, and its final contact estimate was about 17 mm off, outside the 12 mm tolerance.
- **Skill 1:** E rejected the lesson correctly, but both checks had jammed. The two remaining trials jammed too, so it never touched the target.

## Predictions

- **Held:** H best with matching bodies; H and A below baseline with different calibrations; F, E and G keeping their gain there; E and G staying at least 0.05 up under contradiction; D no better than baseline.
- **Not established:** A below baseline under contradiction (interval includes zero), and C losing there.
- **Wrong in the first design:** I expected B to lose much of its gain and damage earlier skills with a different body. It lost 2 points and kept them, because it holds the donor's joints loosely and its own practice corrects them.

## What a reviewer should attack

1. **The world is already split into body, contact and rule, and F and E receive a record that keeps them apart.** That F survives a body change follows largely from this. A real donor's record may not separate so cleanly.
2. **E's lead over F depends on how strongly F trusts the donor.** With looser trust, F matches E under contradiction (.646 against .648), at a small cost with different calibrations (.853 against .871).
3. **H has no protection.** It treats donor trials as its own. Replay with the donor's body modelled separately would probably do much better, so this result is about naive replay.
4. **D's loss may come from its setups.** The donor's test sits 0.12 either side of its threshold, and the receiver gets no expected answers. A better suite could help.
5. Learners know the correct priors and noise levels, and donor and receiver share the same learner. Real lineages would not.
6. Tolerance, budgets and trust were chosen on scratch seeds where I could see all arms. The preregistered predictions were informed by those runs; only the first design's were blind.

I would change my mind about claim plus check if a well-tuned F matched it across all three regimes on fresh seeds, or if typical donors were wrong about most lessons.

## Record

- Python 3.13.18, Linux x86_64, 4 cores. 288 of 288 pairs, 36 environments, no exclusions, no repair used. 10 episodes per block; 240 new-skill and 120 earlier-skill cases per block and arm.
- Full run: 118 s wall and CPU. Tests: 12 of 12 passed in under 1 s.
- Four shards merged are byte-identical to the single run. **Protocol deviation:** shards 0 to 2 ran at the same time as the single run, not one after another. Every process was independent and results are deterministic.
- Discovery sha256: `1a587853769d627d6f2388cb18f5c910c2e81b41c5612b357f109af1293ecc06`. The preregistration, study and tests were saved with checksums before the first official run and have not changed since.

```sh
python3 -I -B tests/test_L15.py
python3 -I -B campaign.py run L15 out/L15/discovery.json --limit 2
python3 -I -B campaign.py run L15 out/L15/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L15 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L15 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L15/discovery.json
python3 -I -B campaign.py score L15 out/L15/discovery.json
# analysis/ is delivered next to the zip, not inside it
python3 -I -B analysis/an.py out/L15/discovery.json
python3 -B analysis/sens.py .
python3 -B analysis/trace.py .
```
