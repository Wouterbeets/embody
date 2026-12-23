# L11: when is paying for a visiting mind actually worth it?

**No arm passes the preregistered mark on discovery.** H (expected value of information) has the best score, +0.0030, which is 1.8 more net jobs in 600. It wins 29 of 36 seed blocks, and nearly all the gain comes from not paying for visits that cannot help. It narrowly fails one guard. It also meets my own disproof condition: when its assumed fault rate is 4x too high, the gain becomes a loss. The method is a lead, and it depends on roughly knowing how often things break.

All of this is a synthetic job line with priced, delayed, simulated repairs. No model was called, and nothing here measures a real visitor or a robot.

## When a visit pays, in this world
A visit costs 8 jobs and arrives 16 ticks later. A certain, fixable fault at an average station costs about 0.13 recoverable jobs per tick, so the visit breaks even with about 60 ticks left after arrival. If you are only half sure the fault is fixable, you need about 120. Three things follow:
- **Rare fixable fault:** pay, but only after strong evidence. Base alarms on 12 misses in 16. Alarming on 5 in 7 loses 0.041.
- **Unfixable obstruction:** the alarm is worse than never calling (0.6952 against 0.6996). H reaches 0.7017, so it beats never calling by only 0.0021, or 1.3 jobs.
- **Two faults:** calling is clearly worth it. Never calling loses 0.059.

## Discovery: paired difference in score against base
Base is the tuned repeated-failure alarm. Twelve seed blocks per regime, 100 episodes per block. 0.001 is 0.6 jobs per episode.

| Arm | Rare fixable | Unfixable | Two faults | Mean | W/L/T |
|---|---|---|---|---|---|
| H expected value of information | +0.0004 | +0.0064 | +0.0023 | **+0.0030** | 29/7/0 |
| C parent progress veto | -0.0006 | +0.0025 | +0.0010 | +0.0010 | 29/6/1 |
| G cheap diagnosis first | -0.0007 | +0.0045 | -0.0021 | +0.0006 | 16/20/0 |
| A pre-trouble trust | -0.0004 | -0.0002 | +0.0012 | +0.0002 | 17/19/0 |
| B live trust | +0.0002 | +0.0004 | -0.0003 | +0.0001 | 21/15/0 |
| E deduplicated debt | -0.0006 | +0.0014 | -0.0025 | -0.0006 | 14/22/0 |
| F warm nudge | -0.0005 | -0.0014 | -0.0009 | -0.0009 | 9/27/0 |
| D decomposition change | -0.0023 | -0.0005 | -0.0084 | -0.0037 | 4/32/0 |

H's block-bootstrap 95% intervals: rare [-0.0006, +0.0013], unfixable [+0.0059, +0.0070], two faults [+0.0014, +0.0031]. In the rare regime H is not distinguishable from base. The arms share the same 36 environments and base results, so these are not independent findings.

### Best the baseline could reach (official seeds)
| | Rare | Unfixable | Two faults |
|---|---|---|---|
| Never call | 0.7314 | 0.6996 | 0.6248 |
| Base | 0.7453 | 0.6952 | 0.6835 |
| H | 0.7457 | 0.7017 | 0.6858 |
| Clairvoyant caller, visits only | 0.7558 | 0.7112 | 0.7166 |

No arm is near 0 or 1, and no block was clipped. H closes about 15% of the average gap between base and the clairvoyant caller.

## Guards
Per episode, rare / unfixable / two faults.

| | False wakes | Jobs lost to fixable faults | Lost, as ratio to base |
|---|---|---|---|
| Base | 0.31 / 0.98 / 0.60 | 6.13 / 3.05 / 22.48 | |
| H | 0.11 / 0.29 / 0.28 | 6.80 / 3.20 / 22.77 | **1.109** / 1.049 / 1.013 |
| C | 0.13 / 0.71 / 0.41 | 8.17 / 3.86 / 23.63 | 1.333 / 1.263 / 1.051 |
| G | 0.10 / 0.21 / 0.15 | 6.41 / 3.09 / 23.29 | 1.047 / 1.012 / 1.036 |

Against the preregistered marks:
- **H** passes mean, regime floor, wins and false wakes. It fails the missed-jobs limit (1.10) in the rare regime at 1.109. The standard error is 0.047, so 12 blocks cannot settle it. On 60 fresh scratch blocks it was 1.042 (0.016), and on 24 in the unfixable regime 1.083 (0.033). I have not changed the limit. Confirmation could fail this guard by chance.
- **C** fails the mean mark and leaves up to a third more fault losses. It saves money by helping less.
- **G** fails the mean mark and the regime floor.

## What drives H
From fresh scratch blocks with frozen settings (8 blocks per regime), difference from base:

| Variant of H | Rare | Unfixable | Two faults | Mean |
|---|---|---|---|---|
| As frozen | +0.0015 | +0.0069 | +0.0018 | +0.0034 |
| Cannot buy diagnosis | +0.0004 | +0.0016 | +0.0012 | +0.0011 |
| Assumes faults 4x as common | -0.0053 | -0.0015 | +0.0013 | **-0.0018** |
| Assumes faults 4x as rare | +0.0005 | +0.0074 | -0.0050 | +0.0010 |
| Assumes 40% fixable, not 80% | -0.0020 | +0.0089 | -0.0130 | **-0.0020** |
| Thinks diagnosis is 95% accurate (it is 80%) | -0.0007 | +0.0075 | -0.0027 | +0.0014 |
| Thinks the job is twice as long | -0.0063 | -0.0031 | -0.0011 | **-0.0035** |

About two thirds of the gain needs the diagnosis. Diagnosis bolted onto an alarm (G) is not enough, because G pays for it even when little time is left and loses real repairs when it is wrong.

The baseline is also sensitive: alarming on 7 of 10 loses 0.019 on average. In the unfixable regime alone, a base allowed one call per station gains 0.0035, about half of H's gain there.

### Sensitivity of the world, no retuning (mean difference from base)
| World | C | G | H | Never call |
|---|---|---|---|---|
| As designed | +0.0008 | +0.0007 | +0.0034 | -0.0221 |
| Visit costs 4 | -0.0008 | -0.0025 | 0.0000 | -0.0294 |
| Visit costs 16 | +0.0041 | +0.0070 | +0.0092 | -0.0074 |
| Arrives after 8 ticks | +0.0006 | +0.0008 | +0.0033 | -0.0227 |
| Arrives after 48 ticks | +0.0007 | +0.0002 | +0.0024 | -0.0196 |
| Half the slumps | -0.0001 | +0.0004 | +0.0029 | -0.0236 |
| Twice the slumps | +0.0022 | +0.0011 | +0.0045 | -0.0187 |
| Diagnosis 60% accurate | +0.0008 | -0.0051 | +0.0011 | -0.0221 |
| Diagnosis 95% accurate | +0.0008 | +0.0040 | +0.0052 | -0.0221 |

Price matters most. With visits at half price H's average advantage is gone, and it loses in the rare (-0.0018) and unfixable (-0.0029) regimes. In the price and accuracy rows H is told the new value while base keeps its old tuning, which favours H, most of all at price 16.

A placebo that makes about as many calls as base at random times scores 0.031 below base and 0.009 below never calling, so the alarm does carry information.

## Counterexample
Rare regime, episode seed 6100001873, the worst H loss in 3,000 scratch episodes (50 jobs).
- Station 2 (true reliability 0.62) breaks at tick 165 with a fixable fault.
- Base calls at 166. That visit fails (the 15% case). It calls again at 211 and the station is repaired at 227. Net 449.
- H calls at 202 and its visit also fails. H now believes 62% obstruction and 38% fixable. An unlucky record made it rate the station at 0.43, so it values a second visit at about 2 jobs below its price, and never above that again. The station stays broken for 370 ticks. Net 399.

One failed repair looks the same as an obstruction, and H gives up for good. The fixture `test_favourite_fails_when_diagnosis_lies` shows a second failure: a diagnosis that keeps saying "unfixable".

## Predictions, scored
1. G and H gain most under obstruction, and G may lose with two faults: **right**.
2. C loses because pooled progress hides one broken station: **wrong on score** (+0.0010), right on mechanism (up to 1.33x the missed jobs).
3. B equals base, and A beats B: **half right**. Neither differs from base.
4. E about equal to base: **roughly right**, slightly worse, and clearly worse with two faults.
5. Small overall gain: **right**.

## Limits, and what a reviewer should attack
1. **H knows more.** It is given the exact repair and diagnosis accuracy and rough generator rates, some of them tuned (hazard, fixable share). Base got 564 configurations and each arm 128, but tuning thresholds is not the same as being handed a model.
2. **The diagnosis tool is an assumption.** Its price and 80% accuracy were set by me before scoring, and H's gain depends on them.
3. **The world changed once before scoring.** At 240 ticks never calling beat the best alarm, so I lengthened episodes to 600 using only base, never-call and clairvoyant results. That choice makes visits worth buying.
4. **The visitor's "done" is worthless by design.** An honest visitor report would help base and E, and might remove much of H's lead.
5. **Unequal tuning, disclosed.** E, F and G each had 64 extra configurations on a discarded first grid.
6. Effects are small: a sixth of the possible gain, about 0.4% of the score.

I would change my mind about H if it kept most of its gain with fault rates learned from experience instead of supplied. I would drop it if a base that hears an honest visitor report matched it.

## Reproduce
```sh
python3 -I -B tests/test_L11.py          # 11 tests, all pass
python3 -I -B campaign.py run L11 out/L11/discovery.json
python3 -I -B campaign.py score L11 out/L11/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L11 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L11 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L11/discovery.json
```
- Python 3.13.18, Linux x86_64. Single run: 89 s wall, 87 s CPU. 288 of 288 pairs, 57,600 simulated episodes (28,800 pairs), nothing excluded. Discovery was run once, with no repair.
- The four-shard merge is byte-identical, sha256 `a7fbf7ee...8bb812`.
- **Protocol deviation:** the four shards ran at the same time (31 s wall), and tuning and analysis used four processes. PROTOCOL.md asks for one serial runner at a time. The official single run was serial, and the results are identical.
- Preregistration, module and tests were hashed and delivered before the first official run (`PREREG-SHA256SUMS.txt`). Kit files are unchanged. Nothing was frozen or confirmed.
- Analysis scripts and logs, including all tuning results, are in `analysis/` in the lab folder.
