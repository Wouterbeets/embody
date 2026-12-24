# L06 discovery report: changed body or changed world?

**No arm is ready to freeze as it stands.** G ("separate slow and fast drift") has the largest gain, +0.059 (95% interval +0.038 to +0.082), better in 28 of 36 blocks. But it fails two criteria set before the run:

1. **Recognition guard.** In "both with noise", G called body and table correctly in 8.25 of 12 identifiable episodes, against 9.17 for the baseline. The limit was a loss of 0.5; it lost 0.92.
2. **Mechanism check.** Keeping the baseline and throwing away the first 6 observations gains +0.054. G beats that by only +0.006 (-0.008 to +0.019), below the +0.02 required. The supported claim is "old observations mislead a pooled fit", not "separating slow and fast drift helps".

F (active information gain) and C (mirrored motion) meet every numeric pass mark on discovery with smaller gains. `board.py freeze` would still pick G, because it ranks on the mean score only.

Synthetic kinematics only: no contact, no image processing, no physical robot.

## Effect by regime
Score = (hits + 0.25 x abstentions) / 96 reaches. Paired gain over baseline, 12 blocks per regime, wins/losses/ties. Every arm sees the same 36 worlds, so rows are not independent findings.

| Arm | Sensor drift | Actuator drift | Both with noise | Mean [95% interval] |
|---|---|---|---|---|
| Baseline score | 0.704 | 0.701 | 0.539 | |
| G slow and fast drift | +0.063 (11/0/1) | +0.080 (11/1/0) | +0.035 (6/5/1) | +0.059 [+0.038, +0.082] |
| F information gain | +0.033 (8/3/1) | +0.012 (5/6/1) | +0.081 (10/1/1) | +0.042 [+0.023, +0.062] |
| C mirrored motion | +0.046 (9/3/0) | +0.014 (7/5/0) | +0.047 (8/3/1) | +0.036 [+0.013, +0.057] |
| H abstention | -0.006 (6/6/0) | -0.004 (4/7/1) | -0.010 (4/8/0) | -0.007 [-0.014, +0.000] |
| B two views | -0.048 (2/9/1) | -0.030 (4/7/1) | +0.050 (9/3/0) | -0.009 [-0.030, +0.012] |
| D wrist sweep | -0.077 (2/10/0) | -0.020 (3/7/2) | +0.007 (6/5/1) | -0.030 [-0.052, -0.009] |
| E multi-speed | -0.051 (2/9/1) | -0.056 (2/9/1) | -0.011 (5/7/0) | -0.040 [-0.067, -0.013] |
| A one still pose (control) | -0.102 (1/11/0) | -0.061 (2/10/0) | +0.023 (6/6/0) | -0.047 [-0.068, -0.025] |
| *Rival: drop first 6 (not in ledger)* | *+0.037* | *+0.079* | *+0.045* | *+0.054 [+0.033, +0.074]* |

Intervals resample whole blocks within regime and are not corrected for comparing 8 arms.

**Ceilings.** Known truth scores about 0.997. An always-attempting policy that cannot see the truth is capped near 0.94, because twin reaches fixed to the pelvis are a coin flip at best. Without drift inside the session the baseline reaches 0.75 / 0.82 / 0.66 (sensor / actuator / noise, scratch seeds). Baseline blocks ranged from 0.44 to 0.85; no regime sits at 0 or 1.

## What answers the question
- **Move the arm through varied poses.** One still pose loses clearly when noise is low. With high noise the control does as well as the baseline, so the baseline's probing buys nothing there.
- **The encoder does not show a sensor offset.** The servo closes on it, so only sight of an outside object can reveal the fault.
- **Some cases cannot be resolved.** With one mark visible, a first-joint offset and a matching table shift give identical observations for every arm motion. All arms scored between 0 and 1 correct out of 4 on these.
- **Abstention finds these cases but does not pay at this price.** H skipped 43-53% of twin reaches against 3-4% of identifiable ones (14% with noise). The reaches it skipped would have hit about 29% of the time, so it breaks even at a credit just under 0.30, not 0.25. At credit 0.15 it loses 0.018 to 0.033.

## Guards
Mean reach error in mm (capped at 100, attempted reaches only) and correct body/table calls out of 12 identifiable episodes.

| Arm | Error: sensor | actuator | noise | Calls: sensor | actuator | noise |
|---|---|---|---|---|---|---|
| Baseline | 12.0 | 13.0 | 16.8 | 9.17 | 9.42 | 9.17 |
| G | 10.9 | 10.2 | 15.0 | 9.33 | 10.42 | **8.25** |
| F | 11.3 | 12.5 | 15.5 | 9.83 | 9.83 | 9.50 |
| C | 11.3 | 12.8 | 16.1 | 9.42 | 9.33 | 9.33 |
| H | 10.7 | 11.7 | 15.6 | 9.17 | 9.42 | 9.17 |

H attempts 76-87% of reaches, so its lower error partly reflects skipping hard ones. F moves the arm about 8% further and C about 24% further than the baseline. In my timings F and G used 8-10 times the baseline's CPU. All arms are in the ledger.

## Counterexample (G, scratch seed 940012, `analysis/counter.log`)
Two worlds, one observation stream (largest difference 3e-16 m).
- World 1: first joint off by -0.113 rad, table still.
- World 2: body healthy, table moved 23, 13, 47 mm.

G gives the same answer in both: joint off by -0.044 rad *and* table moved 13, 5, 27 mm. It splits the blame, says "both changed", and misses 11 of 12 reaches by 15-27 mm. The Gaussian prior prefers two half-changes to one whole change.

## Sensitivity (scratch seeds 930001-930012, gain over baseline: sensor / actuator / noise)

| Change | G | F |
|---|---|---|
| Vision noise x2 | +0.017 / +0.022 / -0.020 | +0.047 / +0.039 / +0.081 |
| Outliers x3 | +0.077 / +0.062 / +0.033 | +0.030 / +0.005 / +0.005 |
| Changes 5 observations later | +0.165 / +0.266 / +0.122 | +0.020 / +0.010 / +0.017 |
| No drift during the session | -0.009 / -0.015 / -0.040 | +0.017 / +0.014 / +0.036 |

G costs score when nothing drifts during the session. The rival was not run under these changes.

## Doubts a reviewer should attack
1. **G's solver knows the world's time shape** (healthy start, one jump, linear ramp). Its jump search covers 0-6; the true jumps fall at 0-5. The late-change test partly answers this.
2. **Changes come early by design**, which suits both G and the rival. Dropping the first 6 is safe only because every jump has happened by then.
3. **The baseline may be beatable cheaply.** Its noise setting was tuned for it, but not its prior or any forgetting rate. A prior of "body or table, not half of each" could beat every arm on twins.
4. **Twins are 25% of episodes by my choice.** Without them the gains (sensor / actuator / noise) are G +0.065 / +0.096 / +0.045, F +0.034 / +0.020 / +0.072, C +0.038 / +0.002 / +0.020, so C leans on them.
5. **F uses the solver's own covariance** and shares its assumptions. It does not beat the drop-first-6 rival (-0.012, interval -0.038 to +0.015).
6. **Simplified sensing.** Marks are always in view whatever the hand angle, and gravity sag and backlash are absent.

## What would change my mind
G beating a tuned forgetting baseline by 0.02 or more on worlds whose drift shape its solver does not know, without losing recognition under noise. My suggested next test, which needs a new preregistration, is F's probes with a forgetting baseline.

## Record
- Python 3.13.18, Linux, standard library. Discovery: 288 of 288 pairs, 0 excluded, run once (2-pair smoke, then resumed), 175 s wall, 172 s CPU. Side checks ran at the same time on other cores.
- Four shards, merged: byte-identical (`cmp`), 172 s wall.
- Discovery sha256 `a8e553b4f0b5eacbebe77c4ff257c08e4d4d24a32e35d253bebff297e613c0e2`
- Preregistration, study and tests were hashed at 10:40:51 UTC and discovery started at 10:41:13 UTC. Design v0 was hashed before any code. No repair used. Nothing frozen or confirmed.
- Tests: 13 of 13 passed. An earlier version of one solver test failed: it demanded under 8 mm error although the solver shrinks on purpose and the test world still had encoder noise. Diagnosis showed the error vanishes as noise does; the test now checks that. The study was not changed for it.
- Rejected before discovery: 6 mm assumed noise and an adaptive noise estimate, both worse for the baseline.

```sh
python3 -I -B tests/test_L06.py
python3 -I -B campaign.py run L06 out/L06/discovery.json --limit 2
python3 -I -B campaign.py run L06 out/L06/discovery.json
python3 -I -B campaign.py score L06 out/L06/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L06 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L06 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L06/discovery.json
for i in 0 1 2; do python3 -I -B analysis/rival.py $i > analysis/rival_$i.jsonl; done
python3 -I -B analysis/variants.py vis2 12 930001 base,F,G   # also out3, late, nodrift
python3 -I -B analysis/analyse.py; python3 -I -B analysis/counter.py
```
