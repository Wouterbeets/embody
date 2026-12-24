# L07: should a saved stumble teach the route planner?

**Yes, but as a light nudge, not a ban.** The best arm, C (soft spatial risk), scored 0.021 above the baseline on a 0 to 1 scale. It won 34 of 36 paired blocks and passed every guard. Banning the spot (A) lost all 36 and scored 0.307 lower. Discovery only: not reviewed, frozen or confirmed. The world is synthetic and says nothing direct about the physical G1.

A *save* is a contact the robot recovers from. A *failure* ends the walk. The baseline learns from failures only. Every arm keeps that same failure rule and differs only in what it does with saves. Score is ideal time divided by time spent, averaged over trips, with 0 for a trip never completed.

## Effect by regime

Mean paired difference from baseline, 12 seed blocks per regime, 360 trips per block. Win / loss counts are blocks; there were no ties.

| Arm | Persistent blocker | Harmless brush | Blocker later removed | Mean (95% interval) | Win / loss |
|---|---|---|---|---|---|
| **C soft spatial risk** | +0.024 | +0.028 | +0.010 | **+0.021** (0.018 to 0.024) | 34 / 2 |
| H hierarchical risk and revisit | +0.020 | +0.028 | +0.003 | +0.017 (0.014 to 0.020) | 34 / 2 |
| F footprint evidence erasure | +0.018 | +0.026 | +0.004 | +0.016 (0.013 to 0.019) | 34 / 2 |
| D per-stance penalty | +0.013 | +0.020 | +0.003 | +0.012 (0.010 to 0.014) | 33 / 3 |
| E two-hit confirmation | +0.010 | +0.020 | +0.002 | +0.011 (0.008 to 0.013) | 33 / 3 |
| B short TTL | +0.009 | +0.017 | +0.005 | +0.010 (0.008 to 0.012) | 34 / 2 |
| G costed probe | +0.010 | -0.005 | -0.006 | -0.001 (-0.003 to 0.002) | 17 / 19 |
| A hard blacklist | -0.195 | -0.371 | -0.355 | -0.307 (-0.324 to -0.292) | 0 / 36 |

By regime (same order), C's win / loss is 12/0, 12/0, 10/2, with intervals 0.019 to 0.030, 0.023 to 0.034 and 0.005 to 0.016. H's interval includes 0 when blockers are later removed. Intervals are bootstraps over whole seed blocks and are not corrected for comparing eight arms. All arms share the same 36 environments, so they are not independent findings.

## Room to improve

| Regime | Baseline | C | Knows all objects, not the luck | Strict ceiling (knows the luck too) |
|---|---|---|---|---|
| Persistent blocker | 0.655 | 0.679 | 0.739 | 0.815 |
| Harmless brush | 0.750 | 0.778 | 0.779 | 0.828 |
| Blocker later removed | 0.806 | 0.817 | 0.861 | 0.904 |

No regime sits at 0 or 1. The third column comes from a simple planner given the true risks. It is a practical guide, not a proven limit. Both ceilings were computed on the official worlds after discovery.

## Guards (per trip, baseline to C)

| Regime | Failures | Repeat hits | Trips given up | False detour (steps) |
|---|---|---|---|---|
| Persistent blocker | 0.572 to 0.502 | 1.080 to 0.944 | 0 to 0 | 0.003 to 0.001 |
| Harmless brush | 0.022 to 0.016 | 1.141 to 0.881 | 0 to 0 | 0.079 to 0.163 |
| Blocker later removed | 0.273 to 0.248 | 0.521 to 0.465 | 0 to 0 | 0.143 to 0.144 |

The preregistered limits were: no more failures or repeat hits, at most +0.005 trips given up and +0.25 steps of false detour. C meets them all. Its false detours double under harmless brushes but stay small. A gave up on 41%, 52% and 45% of trips.

## Why it works

These checks use separate scratch seeds (`out/L07/checks.json`).

| Check | Mean gain over baseline |
|---|---|
| C | +0.021 |
| C with penalties too small to do anything but break ties between equal routes | +0.021 |
| C with each save filed under a random cell (placebo) | +0.007 |
| Baseline that breaks ties at random | +0.003 |

- **The gain comes from choosing between routes of equal length.** Stronger penalties, which can buy real detours, scored lower in tuning (0.737 to 0.751 at weight 2, against 0.750 to 0.756 at 0.5, across the three widths tried).
- **About two thirds of the gain depends on where the save happened.** The placebo keeps the other third, so some of C's gain is just varying the route.
- **It holds across the nuisances tried.** C gained 0.014 to 0.022 when failures were half or 1.5 times as likely, location noise was 0.03 or 0.30 m, saves cost a quarter as much, or failures cost double.

## Counterexample

`build("harmless brush", 60003)[7]`, a scratch world. On trip 1, C brushes a soft object at (2.06, 0.88) m, in cell 13. Location noise reports the brush at (2.10, 1.04) m, just over the border in cell 22, which is empty. On trip 4 two routes are equally long. The baseline goes through cell 22 and finishes untouched. C avoids cell 22, walks into the real object in cell 13 and fails there. That failure is also bad luck, since a soft contact fails only 2% of the time, but the extra contact came from the misplaced memory. C finishes on its second attempt. The unit tests also hold a hand-built case where a stray brush steers C into an unseen blocker.

## What a reviewer should attack

1. **Free alternatives.** On a grid, equal-length routes are common. In a tight kitchen with one way through, C's gain could vanish. I did not vary this, and it is my biggest doubt.
2. **Saves predict failures by construction.** Hard contacts often fail and soft ones rarely do. That link is assumed, although C also gains when hard failures are half as likely.
3. **Objects lie on nominal routes.** This makes memory more useful than it would be with objects placed anywhere.
4. **C, H and F are close.** The data do not firmly rank them. F and H also see clean passes, which the others do not use.
5. **G depends on assumed probe accuracy and price.** I did not vary either.
6. **"Hard blacklist" is meant literally.** It never expires and can forbid a goal cell. A softer reading would lose by less.

I would change my mind if C lost its lead over the placebo in worlds where every alternative route costs at least two extra steps.

## Method and accounting

- 288 of 288 pairs, no exclusions, no repair used. Each pair compares 360 trips per arm.
- Baseline and arms B to H had 15 or 16 tuning settings each on scratch seeds. A has none to tune. C's result on official seeds matches its scratch result (+0.021).
- The preregistration was saved, with its sha256, before the first official run. It already lists the scratch results.
- Four shards run in sequence and merged: byte-identical to the single run.
- 13 of 13 tests pass. Two test fixtures were corrected before the preregistration, because they assumed penalties large enough to buy a two-step detour. Before tuning, I also stopped H from learning from failures, which no other arm did.
- Python 3.13.18, Linux, 4 cores. Discovery took 83 s and the shards 81 s, both about the same in CPU time. `campaign.py` ran one process at a time. My tuning and check scripts used 4 processes.
- Discovery sha256: `0db857f2b22cd8a76188596525e980c4136f81924f66d727973521049f64a982`
- Study sha256: `9e456cddcb26d869c17eb283e397ea4845aa15da5c1f1d9e2a49537cff06b48e`

```sh
python3 -I -B tests/test_L07.py
python3 -I -B campaign.py run L07 out/L07/discovery.json --limit 2
python3 -I -B campaign.py run L07 out/L07/discovery.json
python3 -I -B campaign.py score L07 out/L07/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L07 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L07 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L07/discovery.json
python3 -I -B tests/aux_L07.py out/L07/checks.json   # scratch seeds, about 2 minutes on 4 cores
```
