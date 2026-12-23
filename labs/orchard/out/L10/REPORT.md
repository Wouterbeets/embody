# L10 report: remembering a new failure without forgetting old expertise

**Negative by the preregistered pass mark.** No arm gained the required +0.010 over the tuned recency breaker. The best,
G (a small learned forecast), gained +0.0056 (95% interval +0.0051 to +0.0061) and won all 36 seed blocks. That is about
14% of the gap between the baseline and a policy that knows the truth. The gain is consistent but small, and it depends
on a reliable context cue.

Synthetic decision problem only. It says nothing about contact, perception or the physical robot.

## What was tested
After 30 practice successes and misses in context A, a policy gets 240 opportunities to attempt a skill (+1 kept, -1
missed) or withhold it (-0.2, and it learns nothing). It sees a cue that names the current context correctly 90% of the
time. All arms share the same breaker with one probe; they differ in what they remember (H: in when they probe; G may
also withhold before a miss). Each regime has 12 seed blocks of 60 episodes: 720 episodes and 172,800 opportunities.

## Effect by regime (paired difference in score, scale 0 to 1)
| Arm | Clean | Reversal | Alternating | Mean [95% interval] | W/L/T | Fails |
|---|---|---|---|---|---|---|
| G learned forecast | +0.0029 | +0.0032 | +0.0106 | **+0.0056** [+0.0051, +0.0061] | 36/0/0 | size |
| H keyed, probe on re-entry | -0.0019 | -0.0031 | **+0.0170** | +0.0040 [+0.0032, +0.0047] | 15/21/0 | size, withheld_good |
| E one memory per cue | +0.0001 | -0.0011 | +0.0099 | +0.0030 [+0.0022, +0.0037] | 25/11/0 | size, withheld_good |
| D change point | +0.0016 | +0.0080 | -0.0037 | +0.0020 [+0.0015, +0.0025] | 22/14/0 | size, withheld_good |
| C fading counts | +0.0008 | +0.0072 | -0.0031 | +0.0016 [+0.0012, +0.0020] | 23/13/0 | size, withheld_good |
| F misses in a row | -0.0037 | **+0.0085** | -0.0071 | -0.0008 [-0.0015, -0.0000] | 13/23/0 | size, interval, withheld_good |
| B sliding window | -0.0053 | +0.0005 | +0.0003 | -0.0015 [-0.0018, -0.0011] | 17/19/0 | size, interval, withheld_good |
| A lifetime ledger (control) | -0.0022 | -0.0354 | -0.0387 | -0.0254 [-0.0267, -0.0242] | 4/32/0 | all |

Intervals resample whole seed blocks. All arms share the same 36 environments, so these are not independent findings.

| Regime | Baseline | Baseline tuned for that regime alone* | Best possible (knows the truth) |
|---|---|---|---|
| Clean | 0.7967 | +0.0035 | 0.8009 |
| Reversal | 0.5916 | +0.0068 | 0.6350 |
| Alternating | 0.5397 | +0.0011 | 0.6093 |

*Difference from the registered baseline on 400 separate development episodes, setting chosen with hindsight. In reversal,
a baseline tuned only for that regime recovers most of what D and F gain there.

## Guards (change from baseline, in share of opportunities)
withheld_good is expertise wrongly withheld (limit +0.03). attempted_bad is failure repeated (limit +0.05).

| Arm | withheld_good: clean / reversal / alternating | attempted_bad: reversal / alternating |
|---|---|---|
| Baseline level | 0.013 / 0.026 / 0.079 | 0.389 / 0.471 |
| G | -0.009 / +0.012 / -0.031 | -0.054 / -0.030 |
| H | +0.006 / **+0.037** / -0.024 | -0.053 / -0.096 |
| E | 0.000 / **+0.058** / **+0.037** | -0.118 / -0.151 |
| D | -0.006 / +0.004 / **+0.035** | -0.088 / -0.023 |
| C | -0.002 / +0.009 / **+0.043** | -0.087 / -0.048 |
| F | +0.012 / **+0.032** / **+0.108** | -0.152 / -0.126 |
| B | +0.017 / +0.023 / **+0.034** | -0.056 / -0.057 |
| A | +0.009 / **+0.134** / **+0.208** | **+0.096** / +0.010 |

Bold breaks a limit. G is the only arm that breaks none.

## What it means
- **Lifetime counts are the thing to avoid.** This is how the public Loop scores. Old successes outvote new misses, and
  later the old misses outvote recovery. This loss is more than four times the size of the best gain.
- **There is a trade, not a free lunch.** Arms with fading or short memory and no cue (C, D, F) win after a reversal and lose when contexts
  alternate. Keyed memories (E, H) do the opposite, because they learn a global failure once per cue.
- **The keyed-trust claim survived its disproof test**: E gained 0.0099 in alternating contexts and lost 0.0011 in reversal.
- **Timing the probe by context (H) beat timing it by the clock (E)** in alternating contexts, and was worse elsewhere.

## Why G leads (after the fact, development episodes, 300 per regime, x1000; standard errors 0.4 to 1.0)
| Variant, refitted and retuned | Clean | Reversal | Alternating | Mean |
|---|---|---|---|---|
| G as registered | +2.9 | +3.5 | +8.0 | +4.8 |
| may not withhold before a miss | +1.9 | +8.0 | -8.2 | +0.6 |
| no cue features | -1.0 | +5.1 | -5.0 | -0.3 |
| only this cue's success rate | +2.9 | -12.1 | +12.1 | +1.0 |

G wins by combining keyed and global evidence and by acting on the cue before a miss. Learning alone gives nothing.

## Cue and nuisance checks (development episodes, settings not retuned, mean over regimes x1000)
| Condition | C | D | E | F | G | H |
|---|---|---|---|---|---|---|
| As registered (cue 90% right) | +1.1 | +1.4 | +2.5 | -2.7 | +4.9 | +3.1 |
| Cue 50% right (no signal) | +1.1 | +1.4 | -18.3 | -2.7 | -3.7 | -16.1 |
| Cue 75% right | +1.1 | +1.4 | -11.1 | -2.7 | -0.9 | -8.9 |
| Cue always right | +1.1 | +1.4 | +13.5 | -2.7 | +10.5 | +8.8 |
| Contexts last 5 to 15 | -3.1 | -0.2 | +15.8 | -9.1 | +13.3 | +14.3 |
| Contexts last 30 to 80 | +4.2 | +4.7 | -0.9 | +2.9 | +3.4 | +0.1 |
| Withholding free | +3.8 | +3.6 | +8.4 | +4.6 | +5.7 | +6.1 |
| Withholding costs 0.4 | -1.7 | -0.9 | -3.4 | -10.0 | +4.2 | +0.2 |

The ranking depends on the world I chose. With a perfect cue, E and G would clear +0.010. With a cue right 75% of the
time, every cue-using arm is worse than the baseline.

## Counterexamples
1. **G, real losing episode** (alternating, development, score 0.054 below baseline). `+` kept, `x` missed, `.` withheld.
   Context returned to A, but two unlucky misses met a trust still low from B. G then withheld a working skill for most of
   13 opportunities. The baseline's probe came sooner and it reopened.
```
true BBBBBBBBAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABBBBBB
cue  BBBABBBBBAAAAAAAAAABAAAAAAAAAAAAAABAAAAAAABBBBBB
base ..x...+++x+++++x++++++++x++++x++x++x+++x++x+x+xxxx
G    ..xx.....x.....x.....+++x++++x++x++x+++x++x+x+xxx.
```
2. **H, fixture in the tests.** The skill fails for 40 steps and recovers, with no context change. H never tries it again.
3. **E, fixture in the tests.** A global failure with an irrelevant cue costs E exactly twice the baseline's misses.

## What a reviewer should attack
- **The pass mark.** +0.010 was fixed before any code. G's effect is real in this world, so "too small" is a judgement.
- **G's advantages.** It has a 7-weight fit on the tuning episodes and may open before a miss. Both were disclosed before
  scoring, but only E, H and G can act on the cue at all; the baseline cannot.
- **The world's 90% cue and 10 to 40 step contexts** decide which arm looks good. I set them before seeing scores and did
  not change them.
- **G was trained on the same three regimes it is scored on.** A fourth kind of change is untested.
- **Tuning noise.** The baseline's two finalists differed by 0.001 on fresh episodes, against effects of 0.002 to 0.006.

I would change my mind if G held at least +0.010 in a world with cue quality drawn at random per episode, with every
arm retuned there.

## Record
- Preregistration, study, tests and analysis script were hashed at 10:53 UTC, before the first scored run
  (`PREREG-SHA256SUMS.txt`). The design was hashed at 10:45, before any code (`DESIGN-SHA256.txt`).
- Discovery was run once: 288 of 288 pairs, nothing excluded, no repair used. Not frozen, not confirmed.
- Four shards merged are byte-identical to the single run. 13 of 13 tests pass. Kit files are unchanged.
- Python 3.13.18, Linux x86_64, 4 cores. Discovery 12.9 s wall, 12.6 s CPU. Shards and merge 12.8 s wall.
- Tuning and side checks used up to 4 processes. The campaign runner was always run one at a time.
- Discovery sha256 `ad42705f135d66082564a203f0b3b45678d33ef277f90eae96eae180e68c3ede`.

```sh
python3 -I -B tests/test_L10.py
python3 -I -B campaign.py run L10 out/L10/discovery.json --limit 2
python3 -I -B campaign.py run L10 out/L10/discovery.json
python3 -I -B campaign.py score L10 out/L10/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L10 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L10 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L10/discovery.json
python3 -B an.py studies out/L10/discovery.json
```
