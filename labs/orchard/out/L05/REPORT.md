# L05 report: can touch teach distance without teaching the wrong thing?

**Not yet: no arm passed the preregistered mark, so nothing should be frozen.** The best arm, G (learn from pushes that felt nothing),
raised blind-aim success by 7.6 points and won all 36 blocks. It failed the clean-session guard on the soft target, where it made a correct
eye worse in all 12 blocks. Most of G's gain on the rigid handle also disappears if the baseline is simply allowed to push 2 cm further.

All of this is a synthetic model. Only the arm geometry is real. It is not evidence about a physical G1.

## Results
Score = share of 256 held-out blind aims per block landing within 15 mm. Each cell is the mean paired difference from the baseline over 12 seed blocks.

| Arm | Rigid | Compliant | Wrong link | Mean [95% interval] | W / L / T | Failed pass-mark items |
|---|---|---|---|---|---|---|
| G censored misses | +0.100 | +0.096 | +0.033 | **+0.076** [+0.068, +0.084] | 36/0/0 | clean sessions, compliant (-0.036) |
| F retrospective labels | +0.009 | +0.054 | +0.009 | +0.024 [+0.019, +0.029] | 30/2/4 | mean below 0.03 |
| A tracking stall | +0.010 | +0.040 | -0.003 | +0.016 [+0.011, +0.020] | 23/8/5 | mean below 0.03 |
| D multi-link veto | -0.013 | -0.012 | +0.048 | +0.008 [+0.002, +0.013] | 12/23/1 | mean, regimes, too deep (rigid, wrong link) |
| E vision agreement | +0.000 | -0.032 | +0.039 | +0.002 [-0.004, +0.009] | 13/18/5 | mean, interval, regimes, too deep (compliant, wrong link) |
| C change point | -0.013 | -0.003 | -0.030 | -0.015 [-0.020, -0.010] | 8/26/2 | mean, interval, regimes, wrong labels, clean |
| B load residual | -0.008 | -0.048 | -0.025 | -0.027 [-0.033, -0.022] | 4/30/2 | mean, interval, regimes, wrong labels, too deep, clean |
| H robust retained | -0.089 | -0.046 | +0.020 | -0.038 [-0.047, -0.029] | 9/27/0 | mean, interval, regimes, too deep (all three) |

Intervals resample whole seed blocks within each regime. The eight arms share the same 36 environments and baseline, so they are not independent findings.

## Baseline, and how much room there was

| | Rigid | Compliant | Wrong link |
|---|---|---|---|
| Never learn | 0.525 | 0.530 | 0.525 |
| **Baseline** | **0.690** | **0.607** | **0.515** |
| Baseline's step rule with perfect labels (its best possible score) | 0.820 | 0.818 | 0.812 |
| Best single offset per session (information ceiling) | 0.987 | 0.984 | 0.988 |
| Baseline, contact removed from signals | 0.521 | 0.529 | 0.522 |
| G, contact removed from signals | 0.207 | 0.228 | 0.217 |
| Baseline on clean sessions (never learn: 0.97) | 0.936 | 0.884 | 0.626 |
| Baseline on biased sessions (never learn: 0.08 to 0.09) | 0.445 | 0.329 | 0.404 |
| Baseline labels wrong by over 15 mm | 11% | 24% | 62% |
| Baseline aims over 25 mm too deep | 1.8% | 4.6% | 2.0% |

No regime sits at 0 or 1. The baseline's step limit (3.5 mm a push, 28 mm in total) caps it at about 0.82.

## Guards for the leading arm (G minus baseline)

| | Rigid | Compliant | Wrong link | Limit |
|---|---|---|---|---|
| Clean success | +0.000 | **-0.036** [-0.048, -0.025] | +0.018 | -0.02 |
| Wrong-label share | -0.006 | -0.009 | -0.006 | +0.05 |
| Too deep | +0.000 | +0.007 | +0.000 | +0.01 |
| Biased success (not a guard) | +0.200 | +0.228 | +0.048 | |

## What this says
1. **Touch can teach the wrong thing badly.** When the wrong link often hits first, the baseline is no better than never learning (0.515 against 0.525),
   and success with an eye that was already right falls from 0.97 to 0.63.
2. **Filtering labels protects a good eye but starves a bad one.** With the wrong link hitting first, the veto (D) recovers 25 points on clean sessions and loses 15 on
   biased ones. D and E end 3 to 4 points above never learning there.
3. **G's gain comes only from estimates that fall short.** There, success rises from 0.13 to 0.58 (rigid) and 0.11 to 0.58 (compliant). When the estimate is
   too far it changes nothing or slightly hurts. A soft touch that goes unnoticed looks the same as empty space.
4. **G is dangerous if touch goes dead.** With no contact signal at all it walks deeper on every push, and clean success drops from 0.95 to 0.13. The
   baseline stays put.
5. **F is the safest gain.** Re-reading the push afterwards helps on soft targets (+0.054) with every guard flat or better, but its mean misses the 0.03 mark.

## Counterexample
Compliant target, discovery seed 1416116037149484, session 22. The eye is clean. On push 7 the target (196 N/m) is touched too softly to
register. The baseline learns nothing and its offset stays at 9.4 mm; G reads "it must be further" and moves to 12.9 mm. One more push leaves the baseline at 5.9 mm (4 of 4
held-out hits) and G at 9.4 mm (2 of 4).

## Predictions checked
- Correct: G has the largest gain and fails the compliant clean guard. B, C and H lose to the baseline overall. The baseline harms clean sessions in the wrong-link regime.
- Partly wrong: A and F also gained slightly on the rigid handle, F gained slightly in wrong link, H gained 0.020 in wrong link (interval touches 0), and E broke even on rigid instead of losing.
- The G predictions were informed by scratch runs, as the preregistration says. Discovery confirms them on new seeds but is not a blind test of theory.

## Sensitivity (4 scratch blocks per cell, difference from baseline)

| Change | G rigid / compliant / wrong | F | D | A |
|---|---|---|---|---|
| As run | +.108 / +.080 / +.037 | +.007 / +.047 / +.007 | -.012 / -.011 / +.073 | +.007 / +.041 / -.013 |
| Overtravel 5 cm | **+.017** / +.055 / **+.003** | +.016 / +.088 / +.009 | -.017 / -.015 / +.070 | -.001 / +.077 / -.026 |
| Wrong-link rate 0.3 | same / same / +.061 | same / same / +.005 | same / same / -.011 | same / same / -.008 |
| Sensor noise x2 | +.084 / +.079 / +.034 | +.032 / +.030 / +.031 | -.013 / -.008 / +.070 | -.099 / -.048 / -.109 |

G's score does not move with 5 cm overtravel. I checked this: its labels do change, but its step is already at the limit either way. So "learn from a miss" and "push further"
are near substitutes here, and pushing further gives a real touch instead of an inference. A's gain depends on clean position sensing. D stops paying when wrong-link hits are less frequent.

## What a reviewer should attack
1. **G may be a reach-limit artefact.** I set the 3 cm overtravel, and biases go up to 4.5 cm. This is my biggest doubt.
2. **Conservative steps.** The baseline's 3.5 mm limit was the best compromise over the three regimes on scratch seeds. In rigid alone, larger steps scored higher.
3. **Clean and biased sessions are split 50/50.** Every headline mean depends on that mix. More clean sessions would favour D and never learning.
4. **Wrong-link geometry.** The edge distance is fixed per session, a consistent liar, which handicaps H. H's prior of 10 against 8 labels also makes it slow by design.
5. **The gap look (E)** has invented noise (12 mm plus a 10 mm session offset). E's 5 cm gate was not its best scratch setting; the best one accepted almost every label.
6. **Force-based stand-ins.** Contact is a one-dimensional spring, arm postures are random and not solved for the target, and task-outcome labels are not simulated for F.

I would change my mind about G if it still beat a baseline allowed to reach the full bias range, with a check that touch is alive before any miss is counted.

**Next experiment, if one is wanted:** F's re-read plus G gated on proof that contact sensing works, against a 5 cm baseline. This needs a new preregistration.

## Record
- 288 of 288 pairs, no exclusions, no repair used. 36 environments x 64 sessions x 4 aims = 9,216 held-out aims per method.
- Four-shard run and merge: byte-identical. Discovery sha256 `7206f7503bf3555499cdd2dc5fe54013418f9f7c7d8b9c74e779fa76bf1805a2`.
- Python 3.13.18, Linux, 4 cores. Single run 133 s wall, 120 s CPU. Shards about 48 s wall each, 153 s CPU together. Tests: 12 of 12, plus the kit's own.
- Preregistration and code were saved with checksums at 10:36 UTC, before the official run. The kit files match the calibration checksums.
- **Departures from PROTOCOL.md:** the single run and four shards ran side by side instead of one at a time, and scratch tuning, controls and sensitivity used four processes. The controls were
  preregistered but run on the discovery environments after discovery. The logs in `analysis/` from `tune_base`, `tune_arms`, `tune2` and `tune3` come from earlier drafts of the module and won't reproduce with the final one.
- Not frozen, not confirmed, nothing published.

```sh
python3 -I -B tests/test_L05.py
python3 -I -B campaign.py run L05 out/L05/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L05 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L05 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L05/discovery.json
python3 -I -B campaign.py score L05 out/L05/discovery.json
python3 -I -B analysis/an.py; python3 -I -B analysis/cex.py; python3 -I -B analysis/extra.py
python3 -I -B analysis/controls.py official; python3 -I -B analysis/controls.py sens
```
