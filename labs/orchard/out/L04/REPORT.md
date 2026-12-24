# L04: when should a hand trust sight over its own position estimate?

**Result.** Trust the *difference* between seen hand and seen target, and only while the seen hand is close to where the joints say it should be.
That policy (F, outlier gate) beat a baseline that uses joints for the hand and sight only for the target by **+0.078** of score overall
(95% bootstrap over seed blocks +0.066 to +0.090; 29 wins, 7 losses, 0 ties in 36 pairs). Nearly all of it comes from a displaced camera.
Under hand occlusion there is no measurable gain. Without the gate, trusting sight is worse than ignoring it in two of three regimes.
This is a synthetic error model on the public G1 geometry, not evidence about the physical robot.

Score is the mean of 1 - min(1, final true fingertip error / 5 cm). 288 matched pairs, 36 distinct environment blocks of 24 episodes (864 distinct episodes).

## Effect by regime (arm minus base)
| Arm | camera offset | hand occlusion | moving target | mean | W/L/T |
|---|---|---|---|---|---|
| base score | 0.478 | 0.662 | 0.563 | 0.567 | |
| A absolute image target (control) | +0.014 | +0.023 | -0.285 | -0.083 | 20/16/0 |
| B relative palm gap | -0.423 | -0.597 | -0.513 | -0.511 | 0/36/0 |
| C predicted fingertip gap | +0.065 | -0.117 | -0.066 | -0.039 | 13/23/0 |
| D pixel Jacobian | +0.068 | -0.185 | -0.220 | -0.112 | 10/26/0 |
| E velocity lead (control) | -0.005 | -0.005 | +0.021 | +0.004 | 11/25/0 |
| **F outlier gate** | **+0.202** | **+0.005** | **+0.028** | **+0.078** | 29/7/0 |
| G uncertainty fusion | +0.089 | -0.059 | -0.052 | -0.007 | 14/22/0 |
| H touch-lock then release | +0.136 | -0.076 | -0.038 | +0.007 | 18/18/0 |

F by regime, 95% interval and W/L/T: camera +0.175 to +0.226 (12/0/0); occlusion -0.012 to +0.020 (7/5/0); moving +0.010 to +0.047 (10/2/0).
Every preregistered prediction for F landed in its range, and C, E, G and H behaved as predicted.

Best the baseline could reach (true target given to it, 192 separate scratch episodes per regime): 0.784 camera, 0.785 occlusion, 0.761 moving.
A hand that never moves scores 0.000, 0.000, 0.006. No regime is saturated, but arm B sits near the floor everywhere.

## Guards, base -> F
| | camera | occlusion | moving |
|---|---|---|---|
| mean error, mm | 32.5 -> 22.2 | 25.5 -> 25.3 | 23.6 -> 22.8 |
| lost, >5 cm, of 288 | 23 -> 15 | 19 -> 19 | 7 -> 10 |
| moves away from target | 29.2% -> 12.4% | 13.3% -> 15.2% | 7.9% -> 6.3% |
| no motion, of 288 | 13 -> 13 | 19 -> 19 | 1 -> 1 |
| error with a wrong-hand burst, mm | 28.2 -> 16.3 | 26.7 -> 25.9 | 21.5 -> 20.9 |
| commanded path, m | 0.302 -> 0.307 | 0.300 -> 0.305 | 0.375 -> 0.375 |

F meets the confirmation limits here, but one only just: moves away from the target rose 1.9 points under occlusion against a limit of 2.
C in the same wrong-hand episodes: 52, 84 and 68 mm.

## When sight wins (scratch seeds, 96 episodes per setting, otherwise mild errors)
- Camera rotation error 0 / 1 / 2 / 4 deg: base 0.680 / 0.633 / 0.511 / 0.278, F 0.723 / 0.717 / 0.703 / 0.628.
- Palm marked beside its middle by up to 0 / 4 / 6 / 10 px (camera error 0.5 deg): base 0.674, F 0.735 / 0.681 / 0.632 / 0.513. **Sign changes between 4 and 6 px.**
- Encoder bias 0 / 0.012 / 0.03 rad: base 0.730 / 0.674 / 0.462, F 0.736 / 0.722 / 0.651.
- Wrong-hand bursts none / normal / triple: C 0.721 / 0.596 / 0.293, F 0.721 / 0.722 / 0.724. The gate's whole value over C is refusing the wrong hand.

No-signal control: F's correction borrowed from another episode scored 0.377 / 0.581 / 0.480, below base (0.500 / 0.690 / 0.519) in every regime.
F's gain therefore needs this hand's own sightings. The disproof criterion was not met.

## Counterexample
Pair `F/hand occlusion/02`, seed 1798896236136057, episode 9 (zero-based), right hand. Joints were good: starting fingertip error from bias and bend 2.9 mm.
Sight marked the palm 6 mm too near all episode and sightings during occlusion were pulled aside; the final correction was (-2.8, 2.5, 20.9) mm.
F *believed* it was 5 mm away while truly 37 mm off; base ended 16 mm off. True error at ticks 12 / 18 / 30 / 59: base 38 / 11 / 11 / 16 mm, F 41 / 33 / 28 / 37 mm.
A 24 px gate cannot see an error that small. Under occlusion F was more than 1 cm worse in 25 of 288 episodes and more than 1 cm better in 29.

## What a reviewer should attack
1. **The camera gain is close to arithmetic.** The generator contains an unlearned camera error shared by hand and target, so a difference cancels it. The amount and the crossovers are informative; the sign is not a discovery.
2. **No memory between reaches.** A baseline that learns the camera error over many reaches could remove most of F's advantage. This was not tested.
3. **Wrong-hand bursts are my assumption**, and the other hand usually sits outside the gate. A mislabelled hand within 24 px would pass.
4. **Tuning looked at scratch scores.** After round 1 I gave everyone F's target gate, because it explained much of F's early lead (this helped base, 0.519 to 0.555). A later change to averaging helped F and hurt C. All before preregistration, on other seeds.
5. **33 of 864 episodes are unwinnable**: the hand covers the target throughout, no policy searches, and every arm stays still. They were kept as misses.
6. G's prior ended on the edge of its grid, and G has no wrong-hand test. That says little against fusion combined with a gate. B's constant vector is a weak version of its idea.
7. Occlusion moves the palm at most 12 px and 5 cm; self-cover of the target ignores the small camera translation.

What would change my mind: palm marking error above about 5 px on real pictures, or a slow camera calibration that brings base level with F.

## Accounting
Independence: an earlier, stopped L04 attempt briefly left a design in the shared L04 folder. I opened no file from it. The folder did not exist when I first listed it, and I wrote my own from scratch.
One official discovery, no repair, no exclusions, no timeouts. 288 of 288 pairs. Four serial shards merged byte-identical to the single run. 12 tests pass.
Python 3.13.18, Linux, Xeon 2.1 GHz. Discovery about 2 min CPU and wall; shards 124 s; tuning about 11.5 CPU min in three rounds; sensitivity 1.7 CPU min.
Not frozen, not confirmed. The control arms A and E did not rank first, so F is the nominee if review passes.

```sh
python3 -I -B tests/test_L04.py
python3 -I -B campaign.py run L04 out/L04/discovery.json --limit 2
python3 -I -B campaign.py run L04 out/L04/discovery.json
python3 -I -B campaign.py score L04 out/L04/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L04 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L04 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L04/discovery.json
```
