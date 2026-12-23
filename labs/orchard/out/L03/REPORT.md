# L03 report: which observation clock makes a moving hand useful?

**Result.** Working out when a frame was taken from what it shows beat assuming a fixed delay. The fused clock (G) raised the share of targets grasped within 15 mm from 70% to 77%, and the palm-only clock (E) got most of that. G met every limit set in advance. This is synthetic motion on public G1 geometry: no contact, dynamics or real camera, so it is a lead for the simulator and not robot evidence. It is not frozen or confirmed.

## Effects against the baseline

Each regime has 12 seed blocks of 96 targets. Numbers are mean paired differences in score, with wins/losses/ties.

| Arm | Fixed delay | Jitter and dropouts | Drifting clock | Mean | W/L/T |
|---|---|---|---|---|---|
| G bounded fused clock | +0.088 | +0.050 | +0.067 | **+0.068** | 33/2/1 |
| E palm clock | +0.075 | +0.040 | +0.050 | +0.055 | 30/4/2 |
| F scene clock | +0.027 | +0.021 | +0.030 | +0.026 | 24/8/4 |
| C interpolated history | +0.003 | +0.005 | +0.003 | +0.004 | 16/7/13 |
| B median lag | 0.000 | -0.010 | -0.034 | -0.014 | 7/15/14 |
| H abstain when stale | 0.000 | -0.043 | 0.000 | -0.014 | 1/11/24 |
| D velocity extrapolation | -0.031 | -0.118 | -0.022 | -0.057 | 9/25/2 |
| A camera stamp as written | -0.041 | -0.034 | -0.258 | -0.111 | 4/31/1 |

95% bootstrap intervals over blocks for G: +0.067 to +0.111, +0.027 to +0.073, +0.039 to +0.100. The arms share the same 36 environments, so these are not independent findings.

## Baseline and its ceiling

The perfect clock is the baseline given the true capture times: the best the baseline could reach by timing alone.

| Regime | Baseline | Perfect clock | G |
|---|---|---|---|
| Fixed delay | 0.714 | 0.813 | 0.802 |
| Jitter and dropouts | 0.668 | 0.718 | 0.719 |
| Drifting clock | 0.716 | 0.793 | 0.783 |

No block of any arm scored 0 or 1. G recovers nearly all the room that timing offers.

## Guards (percent of targets)

| Regime | Wrong closes, base | Wrong closes, G | No close, base | No close, G |
|---|---|---|---|---|
| Fixed delay | 1.5 | 0.6 | 0.1 | 0.1 |
| Jitter and dropouts | 3.3 | 2.3 | 0.1 | 0.0 |
| Drifting clock | 1.8 | 0.3 | 0.2 | 0.2 |

The limits also hold for C, E and F. The wrong-close limit (1 point above base) is broken by D in every regime (worst with jitter, 8.2%), by A with drift (12.6%) and narrowly by B with drift (2.9%). H breaks the non-attempt limit with jitter (7.3%). Palm travel is unchanged for G.

## Does the stated mechanism explain it?

| Reference (not a catalog arm) | Fixed | Jitter | Drift | Reading |
|---|---|---|---|---|
| G's correction sizes, random sign | -0.007 | -0.032 | -0.019 | The direction of the correction matters. |
| Base clock, no bias learning while the hand moves (`slowlearn`) | +0.030 | +0.024 | +0.022 | **A third to a half of G's gain needs no better clock.** |
| One constant lag per episode, learned from the palm (`lagfit`) | +0.076 | -0.007 | +0.054 | Nearly as good as G unless delay changes per frame. |

G beat `slowlearn` by +0.043 on average (30/5/1), by only +0.026 with jitter. The preregistered rival is therefore not sufficient, but it is real.

Sensitivity in the jitter world, on only 4 practice blocks per cell:

| World | Base | E | G | slowlearn |
|---|---|---|---|---|
| No waist sway | 0.745 | 0.773 | 0.771 | 0.773 |
| Still targets | 0.872 | 0.953 | 0.969 | 0.919 |
| Detection noise x2 | 0.536 | 0.576 | 0.602 | 0.555 |
| Delay sd 40 ms between episodes | 0.622 | 0.695 | 0.695 | 0.659 |
| No signal: still waist, no delay error | 0.779 | 0.781 | 0.784 | 0.760 |

With a still waist, `slowlearn` equals G. The fused clock's own advantage therefore depends on the body swaying. With no signal, all clocks tie, as they should.

E gains although its mean clock error (16.5 ms with fixed delay) is no better than the baseline's (15.2 ms). My reading, not tested separately: its errors fall when the hand is nearly still, where they cost little. Mean clock error is a poor measure of a clock.

## Predictions that failed
- D was expected to gain with fixed delay. It lost there too. Its velocity fit over five noisy frames likely adds more error than target motion does; a better filter might not.
- B was expected to stay within 0.02. With drift it lost 0.034: the median lags behind the drift.
- With drift, G's gain was in the predicted range, but with jitter (+0.050) it fell below the predicted +0.06.

## Counterexample

Jitter regime, block seed 1864534237300681, episode 10 (episode seed 17123388074512), target 3. All close at 3.66 s:

| Clock | Clock error of the last frame used | Gap to target | Outcome |
|---|---|---|---|
| Base | -50 ms | 13.1 mm | success |
| G | -1 ms | 28.6 mm | miss |
| Perfect | 0 ms | 27.8 mm | miss |

The target kept moving after the last frame was captured (3.54 s). A right clock says where the target was, not where it is now. The baseline's timing error happened to cancel that motion. `analysis/counter.py` prints the trajectory. The tests also hold a fixture where G fails because the real delay is outside its 60 ms bound.

## What a reviewer should attack
1. **The room was tuned.** Tolerance, sway tempo and delay spread were set so that a perfect clock helps by about 8 points. This used base and perfect-clock scores only, but the size of the effect depends on it. An easier world would show much less.
2. **The baseline learns bias during fast motion.** A stronger baseline with `slowlearn` cuts G's lead to +0.043.
3. **G knows good noise scales.** Its assumed noise (1.5 px) is close to the simulated 1.3 px. Doubling the noise kept the gain in a small check.
4. **Delay differs between episodes by 20 ms sd.** The fixed-delay gain comes from this. With an exactly known delay there would be almost nothing to gain.
5. **All arms were seen on practice seeds before the preregistration**, so the predictions were not blind.
6. **G searches more**: up to 13 stored poses per frame, against one lookup for the baseline.
7. True motion is linear between encoder samples and encoders are noise-free, which favours every matching clock.

I would change my mind about G if `slowlearn` matched it on fresh seeds, or if real encoder and camera logs showed delays constant to within about 10 ms.

## Recommendation
Send G to independent review. If confirmed, the first thing to try on the 500 Hz simulation is E's simpler palm match with `slowlearn` as the rival. Falsifier: paired runs with the waist held still, where the clock should add nothing over `slowlearn`.

## Reproduction
Python 3.13.18, Linux x86_64, 4 cores, standard library only. From the kit folder with these files added:

```sh
python3 -I -B tests/test_L03.py
python3 -I -B campaign.py run L03 out/L03/discovery.json
python3 -I -B campaign.py score L03 out/L03/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L03 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L03 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L03/discovery.json
python3 -I -B analysis/reference.py . reference.json 3
python3 -I -B analysis/analyse.py . reference.json
python3 -I -B analysis/counter.py .
```

- Counts: 288 of 288 pairs, 36 environments, 3,456 distinct targets per arm. Nothing was excluded. The official discovery ran once; no repair was used.
- Time: single run 4 min 33 s wall, 4 min 28 s CPU, with the reference job on other cores.
- Shards: four of 72 pairs, run one after another and merged, are byte-identical to the single run (`cmp`). sha256 `02cc407096b7465b1ee0812ec8da67ea904e99de0defbeba44afcf773e7ac5b0`.
- Source fingerprint: `7e4874c0548c03ecef10eb79754a05c20646fdcc6999218948a45e2301a95e46`. Kit files are unchanged.
- Tests: 12 of 12 passed before the preregistration was saved.
- The study file also contains the reference policies `lagfit` and `placebo`. `evaluate` rejects those names.
