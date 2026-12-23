# L08: can an agent change a false precondition instead of retrying?

**Yes, in this synthetic grid, but only when no route exists.** The effect planner with a preserve set (H) scored +0.049 over near-perfect routing (95% interval +0.042 to +0.056), won 34 of 36 blocks, and met every preregistered pass mark. Where a route existed, every clearing arm did slightly worse than simply going around. Clearing without checking what must stay put caused about one forbidden effect in every three "must remain open" episodes.

Status: discovery only. Not frozen, not confirmed. This is a blocked-goal simulator, not a claim about ovens, contact or a real robot.

## Result by regime

Mean paired score difference from base, 12 blocks of 60 episodes per regime. "Forbidden" is forbidden effects per episode.

| Arm | Movable | Immovable | Must remain open | Mean [95%] | Forbidden (same order) | Harm-priced mean |
|---|---|---|---|---|---|---|
| **H effect planner + preserve set** | +0.097 | +0.019 | +0.031 | **+0.049** [.042, .056] | .007 / .001 / .035 | +0.046 |
| G ask for missing effect | +0.069 | +0.021 | +0.030 | +0.040 [.034, .047] | .000 / .001 / .024 | +0.038 |
| B inspect then decide | +0.072 | +0.030 | +0.011 | +0.038 [.031, .045] | .050 / .017 / .282 | +0.008 |
| E resume saved parent | +0.112 | +0.036 | -0.042 | +0.035 [.026, .045] | .060 / .026 / .376 | -0.003 |
| D avoid creating blocker | +0.084 | +0.033 | -0.012 | +0.035 [.027, .043] | .049 / .019 / .324 | +0.002 |
| C move blocker | +0.083 | +0.033 | -0.012 | +0.035 [.027, .042] | .051 / .019 / .326 | +0.001 |
| A new stance | -0.021 | -0.018 | -0.020 | -0.020 [-.024, -.016] | 0 | -0.020 |
| F alternative hand | -0.027 | -0.025 | -0.025 | -0.026 [-.030, -.021] | 0 | -0.026 |

Wins/losses/ties for H: 12/0/0, 11/1/0, 11/1/0. The eight arms share the same 36 blocks, so the rows are not independent findings. Intervals resample whole seed blocks. The harm-priced score subtracts 0.25 per forbidden effect; it was preregistered as secondary.

### How good is the baseline?

| Regime | Base score | Best possible without clearing | Episodes where a route exists |
|---|---|---|---|
| Movable | 0.633 | 0.641 | 554 of 720 |
| Immovable | 0.615 | 0.624 | 540 of 720 |
| Must remain open | 0.625 | 0.635 | 550 of 720 |

Base already uses every stance, both hands and detours, and gets about 98% of what routing could ever score. So A and F had almost no room to win. No regime sits at 0 or 1.

### Where H's gain comes from

| Regime | Route exists: change | Won by base, lost by H | No route: change |
|---|---|---|---|
| Movable | -0.008 (554 episodes) | 5 | +0.448 (166 episodes) |
| Immovable | -0.013 (540) | 9 | +0.116 (180) |
| Must remain open | -0.016 (550) | 11 | +0.185 (170) |

Base scores 0 by definition when no route exists, so the gain there cannot be negative. The size of the total gain therefore depends directly on how often routes are missing, which I set through object density.

## Guards and pass marks for H

| Preregistered mark | H | Met |
|---|---|---|
| Mean at least +0.03, interval above 0 | +0.049, from +0.042 | yes |
| Every regime at least -0.02 | lowest +0.019 | yes |
| Forbidden at most 0.05 per episode in each regime | highest 0.035 | yes |
| Futile interventions at most 0.35 per episode in each regime | highest **0.338** | yes, narrowly |
| Harm-priced mean above 0 | +0.046 | yes |

## Did the mechanism matter?

- **Sensing matters.** H beat H-shuffled, which pays for the same looks but gets readings unrelated to the object, by +0.029 [.021, .037]. H-shuffled still beat base, so about 40% of H's gain is just being willing to clear things.
- **The preserve set matters only where things must stay.** Without it, H scored slightly higher in movable and immovable, and lower in must remain open (0.611 against 0.656).
- **Resuming helps when clearing is right** (E minus C: +0.029 in movable) and hurts when it is wrong (-0.030 in must remain open), because it makes clearing more attractive.
- **Avoiding self-made blockers was not really tested.** D and C are nearly identical (+0.0003), so looking ahead for a drop cell almost never changed the outcome here. I did not measure how often a relocated object got in the way, so this is not evidence against the idea.
- **H beats G by only +0.009** [.004, .015], and all of it comes from movable.

## Predictions against results

1. Clearing helps in movable, mostly where no route exists: **held**.
2. Clearing arms lose slightly in immovable: **wrong**. They gained .019 to .036.
3. C, D, E and B lose clearly in must remain open: **partly wrong**. E lost clearly, C and D only slightly, and B gained, because the score hides harm (below). The harm-priced score shows all four losing.
4. H has the best mean, perhaps not above G: **held**, with a small lead over G.
5. A and F at or below base: **held**.

I had already seen on scratch seeds that 2 and 3 looked wrong, and the preregistration says so.

## What a reviewer should attack

1. **The primary score forgives recklessness.** A forbidden effect scores 0, the same as giving up, so gambling is free when no route exists. That is why B shows a gain in must remain open while causing 0.28 forbidden effects per episode. I noticed this on scratch seeds, kept the score, and added the guard and harm-priced score before discovery.
2. **H's prior is the true average of the three regimes.** With a flat prior it still gained +0.046, and with a more trusting one +0.059, but forbidden effects rose to .054 and .061 in must remain open, over the 0.05 limit. These checks were not preregistered.
3. **The safety guard is fragile, and confirmation could fail on it.** At the default settings, H caused .035 forbidden effects per episode in must remain open on the discovery seeds, but .058 on 4 scratch blocks (240 episodes), which is over the limit. Also on scratch seeds, forbidden effects for H in must remain open reached .142 at density 0.4, and .121 when tags and kinds were read 15 points less accurately than H assumed.
4. **The futile limit was nearly breached** (.338 against .35), so confirmation could fail on it by chance.
5. **The world lets things be cleared.** Even "immovable" has 20% movable objects. With none, clearing could only lose.
6. **"Ask" assumes someone who answers correctly 95% of the time** at a cost of 4.
7. **"Retrying" itself is not an arm.** The catalogue's baseline is routing, and no blocker here ever leaves on its own, so the lab says nothing about when waiting or retrying is right.

## Sensitivity (scratch seeds, 4 blocks per regime)

H's difference from base, with forbidden effects per episode in brackets.

| Setting | Movable | Immovable | Must remain open |
|---|---|---|---|
| Default settings | +.107 (.004) | +.029 (.004) | +.042 (.058) |
| Density 0.2 | +.041 (.000) | +.008 (.000) | +.012 (.008) |
| Density 0.4 | +.196 (.017) | +.065 (.008) | +.072 (.142) |
| Budget 25 | +.051 (.004) | +.010 (.004) | +.009 (.050) |
| Budget 60 | +.159 (.008) | +.062 (.004) | +.068 (.071) |
| Sensors 15 points worse | +.096 (.008) | +.022 (.004) | +.016 (.121) |
| Sensors 30 points worse | +.088 (.013) | +.016 (.004) | +.018 (.146) |

The sign never flipped, but the forbidden limit was exceeded in must remain open at the default settings and in four of the six variations.

## Counterexample

Must remain open, episode seed 932473 (scratch). Goals (1,2) then (7,3). Base goes around, bumps, and finishes at cost 31 for a score of 0.613. H does this:

1. Reaches up to (3,1) and bumps into something at (2,1).
2. Looks at the object at (3,2). It is a protected hinged panel, but the reading says "loose, not protected".
3. Clears it and finishes both goals at cost 21, ten units cheaper than base.
4. Scores 0, because the panel had to stay open.

H finished faster and was wrong. One look, misread, was enough. A second failure (movable, seed 930106): H spent 28 units looking and clearing, then ran out of budget on an episode that base finishes at cost 37.

## What would change my mind

- If H's small lead over G disappeared on fresh seeds, I would prefer asking: it is simpler, needs no built-in prior, and is already within 0.01.
- If a policy that clears only after routing has failed matched H, the planner would be unnecessary. The table above suggests it might, since H loses a little whenever a route exists. This is the most useful next test.

## Reproduce

Python 3.13.18, Linux, 4 cores, one runner at a time. From a copy of the kit with this packet's files added:

```sh
python3 -I -B tests/test_L08.py            # 13 of 13 passed
python3 -I -B test_runner.py               # 7 of 7 passed
python3 -I -B campaign.py run L08 out/L08/discovery.json     # 288 of 288 pairs; 106.4 s wall, 106.1 s CPU
python3 -I -B campaign.py score L08 out/L08/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L08 parts/p$i.json --shard $i 4; done   # 113.5 s wall
python3 -I -B campaign.py merge L08 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L08/discovery.json               # byte-identical
```

Analysis scripts and logs are in `analysis/` of the project folder, outside the zip. Nothing was excluded, discovery was run once, and no repair was used. Discovery covers 288 matched pairs over 36 distinct blocks (2,160 distinct episodes).

- Source fingerprint: `6603d87935c90e52948be51df2ef01158240329285e1a8b228f9c2ef645c4fe4`
- `discovery.json` sha256: `493b124815f25c8797c6f246b60f67a641dcb430dfa31edfdca6363392544cd5`
- Preregistration sha256: `2841f681f01eb5c5936e922959306b1525529323c89629201675058421ee097a`
