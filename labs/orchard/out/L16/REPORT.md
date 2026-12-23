# L16: when does combining two improvements make a worse body?

**Combining two separately trained controllers rarely hurts on average here, but it can fail badly in single
cases, and "the patches touch different settings" does not protect you.** When sensor noise was high,
6 of 10 such clean merges ended up worse than simply keeping the better parent. With low noise it was
0 of 25. The best policy (D) kept the merge as one option, tested it against both parents, and won all
36 seed blocks by +0.038. Two controls limit what that proves: most of D's gain comes from testing the
merge, not from reading the situation, and one generalist trained with the same effort scored higher
than D in two of three regimes, at the price of more dropped loads.

This is a toy: a one-dimensional hand with six settings. It says nothing direct about a robot.

## Result by regime

Score = share of scored time on target with the load held, averaged over fast, heavy, and fast-and-heavy
tests. Each regime has 12 paired blocks of 8 bodies; brackets are 95% bootstrap intervals over blocks.

| Arm | Compatible | Hidden dependency | Shifting | Mean | Win / loss / tie |
|---|---|---|---|---|---|
| D learned selector | +0.049 [.039, .059] | +0.030 [.022, .039] | +0.033 [.025, .041] | +0.038 | 36 / 0 / 0 |
| F contextual fallback | +0.044 [.034, .054] | +0.023 [.013, .033] | +0.033 [.026, .040] | +0.033 | 34 / 2 / 0 |
| E residual distillation | +0.043 [.024, .058] | +0.028 [.019, .037] | +0.022 [.008, .035] | +0.031 | 31 / 5 / 0 |
| H negative-transfer veto | +0.039 [.029, .051] | +0.023 [.013, .033] | +0.023 [.017, .028] | +0.028 | 34 / 2 / 0 |
| A unconditional merge | +0.038 [.022, .053] | +0.019 [.007, .033] | +0.016 [.007, .027] | +0.024 | 30 / 6 / 0 |
| G consistency checks | +0.032 [.020, .045] | +0.020 [.010, .028] | +0.016 [.007, .025] | +0.023 | 32 / 3 / 1 |
| B dependency-aware merge | +0.004 [-.002, .012] | -0.002 [-.010, .005] | -0.003 [-.006, .002] | -0.000 | 13 / 15 / 8 |
| C gated specialist | -0.017 [-.026, -.008] | -0.003 [-.011, .003] | -0.009 [-.015, -.003] | -0.010 | 11 / 25 / 0 |

Base scores 0.524, 0.426 and 0.459. The most base could reach by always picking the right parent in
hindsight is 0.529, 0.432 and 0.463, so its selection is nearly perfect and the gains are not from a
badly chosen parent.

The eight arms share the same 36 environments, so these are not eight independent findings.

## Guards (arm minus base; drops in percentage points of episodes)

| Arm | Worst specialty: comp. / hidden / shift. | Drops: comp. / hidden / shift. | Heavy specialty: comp. / hidden / shift. |
|---|---|---|---|
| D | +.086 / +.056 / +.063 | -1.3 / -2.5 / -0.2 | +.021 / +.008 / +.007 |
| F | +.080 / +.050 / +.060 | -1.6 / -4.8 / -1.7 | +.013 / -.017 / +.007 |
| E | +.070 / +.055 / +.060 | -0.6 / -1.9 / **+2.5** | +.007 / -.009 / -.025 |
| H | +.057 / +.029 / +.028 | -1.2 / -2.5 / -1.0 | +.018 / +.008 / +.005 |
| A | +.058 / +.047 / +.038 | -0.1 / -4.0 / +0.8 | -.024 / -.043 / -.045 |
| G | +.047 / +.026 / +.030 | -0.9 / -1.9 / +0.6 | +.008 / +.002 / -.013 |
| B | -.004 / **-.011** / -.007 | -1.4 / -3.1 / -1.5 | +.002 / -.002 / -.007 |
| C | +.012 / +.034 / +.024 | **+4.6 / +2.4 / +5.0** | -.025 / -.027 / -.028 |

Bold breaks a registered limit. A's average hides a trade: it gains on fast and combined tests and
loses on heavy ones in every regime. D is the nominee and meets all four registered marks.

## When merging backfires

Body-level audit of A on the same 288 bodies; "backfire" means more than 0.01 below base.

| Settings both parents changed | Compatible | Hidden dependency | Shifting |
|---|---|---|---|
| none (clean merge) | 0 of 25 | **6 of 10** | 4 of 19 |
| one | 8 of 56 | 10 of 71 | 14 of 67 |
| two (merge equals better parent) | 0 of 15 | 0 of 15 | 0 of 10 |

- The clean-merge pattern repeated on separate scratch bodies: 4 of 66 in compatible, 18 of 35 in
  hidden dependency.
- **Noise is the main cause in hidden dependency.** Replaying the 16 failures there without noise
  removed the average loss (-0.079 to -0.001). Removing the grip-lag path did not (-0.125). My
  written design had named grip-lag as the culprit, and that was wrong.
- In the shifting regime, removing noise also removed the average loss of its 18 failures. In
  compatible, none of the factors I removed explained the 8 failures.
- A likely pattern, found after the fact and on few bodies: the parents cure the same problem, slipping,
  in different ways. One grips harder, the other limits force. The merge pays for both. In hidden
  dependency, 5 of 7 such clean merges backfired.
- Reading the code (B) does not help. It mostly refuses good merges and so falls back to base.

## Counterexample

Hidden dependency, seed 3067235630291583, body 4. Parent 1 grips 3.4 times harder and damps more.
Parent 2 limits force to 6.3 instead of 25. No setting in common. Each cures slipping alone. Together
the hand never drops anything, but is too weak to follow: the fast score falls from 0.412 to 0.122 and
the total from 0.545 to 0.314. First fast test (`analysis/trace.log`):

| Time | Target | Hand, better parent | Hand, merge | Force, better parent | Force, merge |
|---|---|---|---|---|---|
| 1.0 s | -0.01 | +0.06 | +0.36 | +10.9 | -6.0 |
| 1.4 s | -0.37 | -0.32 | +0.07 | -1.6 | -3.5 |
| 2.0 s | +0.49 | +0.52 | -0.27 | -17.7 | +6.3 |

D and H both rejected this merge. They can be fooled: on scratch body 910071 the merge passes practice
and wins without drift (0.550 against 0.506), then loses once the environment drifts (0.380 against
0.493). H loses with it, and D falls to 0.418.

## Controls outside the ledger (same bodies, minus base)

| Control | Compatible | Hidden | Shifting | Mean |
|---|---|---|---|---|
| Practise the better parent further, best of three schedules | +0.026 | +0.012 | +0.023 | +0.020 |
| E with the borrowed changes moved to wrong settings | +0.013 | +0.007 | +0.016 | +0.012 |
| A with the borrowed changes moved to wrong settings | -0.105 | -0.106 | -0.082 | -0.098 |
| D without the merge on its menu | +0.007 | +0.010 | +0.008 | +0.008 |
| Test both parents and the merge, keep the best, ignore the situation | +0.043 | +0.029 | +0.023 | +0.032 |
| One generalist, both parents' training effort, up to 2 settings | -0.007 | -0.011 | +0.002 | -0.005 |
| **One generalist, same effort, up to 4 settings** | **+0.076** | +0.023 | **+0.069** | **+0.056** |

The four-setting generalist drops 2.3 to 4.7 points more loads than base, so it would fail the drop guard.

Against the registered disproofs:
1. *Further practice or misplaced changes match E:* no, with the correction below (E is +0.031).
2. *B matches G and H:* no.
3. *A loses nowhere, clean merges included:* half true. A loses in no regime on average, but clean
   merges lose in hidden dependency.
4. *A generalist beats every arm:* **yes on the mean, and in compatible and shifting.** If you can still
   choose how to train, training one body on both tasks beat combining two specialists here.

**Correction to my own control.** My first "practise further" script gave every body the same random
list of changes. One list lost 0.016 on average. The other gained 0.035, about as much as D, because it
happened to contain stronger gain, damping and grip. The table uses separate random changes per body, averaged
over four repeats. Still, a hand-picked rule such as "grip 40% harder" might rival D, and I have not
tested it as a registered arm.

## Sensitivity (300 fresh scratch bodies per setting, D minus base)

| Change | Compatible | Hidden | Shifting | A in hidden |
|---|---|---|---|---|
| As registered | +0.051 | +0.029 | +0.034 | +0.012 |
| Parents may change 3 settings | +0.056 | +0.032 | +0.046 | -0.015 |
| Parents may change 4 settings | +0.033 | +0.047 | +0.041 | -0.009 |
| Tolerance 0.07 | +0.042 | +0.017 | +0.028 | +0.000 |
| Tolerance 0.14 | +0.042 | +0.041 | +0.033 | +0.003 |
| Friction 20% lower | +0.034 | +0.030 | +0.030 | +0.011 |

D stays positive throughout. A's gain in hidden dependency does not survive most of these changes, so
"merging is safe on average" should not be relied on there. Standard errors are 0.003 to 0.011.

## What a reviewer should attack

1. **The noise ranges define the regimes.** That more noise makes merging riskier is partly built in.
   The clean-merge result is less so, but rests on 10 discovery bodies plus 35 scratch bodies.
2. **D may be only "test the merge".** Its edge over the context-free version is +0.006 [.003, .009].
3. **A better-designed neutral learner** (see the correction above) or the generalist may close the gap.
4. The two-setting patch limit is my choice. It makes clean merges common enough to study.
5. E is distillation by practice results, not imitation. F, G and H thresholds were not tuned.
6. The combined task stays hard: base 0.11 to 0.18, D 0.14 to 0.22. On scratch bodies in an earlier
   version of the world, a learner trained on it directly reached 0.31 to 0.50, so there is room.

I would change my mind about D if it lost its lead over context-free testing on confirmation seeds, and
about clean merges if a larger sample in hidden dependency backfired no more often than overlapping ones.

## Accounting

- 288 of 288 pairs, none excluded, no repair used. 36 environments x 1,200 test episodes per arm.
- Practice: 96 episodes per body for every arm. Inherited: about 2,750 per body for both parents together
  (generalist about 2,600).
- Discovery sha256 `9720b8947b2b278faa65fec3cb3bc710b60914f414413775a353eb7c35596f8c`. The four-shard
  run merged to an identical file.
- Python 3.13.18, Linux, standard library. Discovery took 110 s wall and 109 s CPU. One campaign runner
  at a time; my own analysis scripts used 3 or 4 processes, partly alongside it.
- Preregistered 11:26:47 UTC on 2026-12-23, before the first ledger run. All tuning used seeds 900000 to
  910199. Every section after "Guards" is exploratory except the registered disproofs.
- Not frozen, not confirmed, not independently reviewed.

## Commands

From a copy of the kit with this archive unpacked over it:

```sh
python3 -I -B tests/test_L16.py
python3 -I -B campaign.py run L16 out/L16/discovery.json
python3 -I -B campaign.py score L16 out/L16/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L16 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L16 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L16/discovery.json
cd analysis   # exploratory; these start 3 or 4 processes
python3 -B controls.py controls.json
python3 -B audit.py controls.json ../out/L16/discovery.json
python3 -B controls2.py controls.json
python3 -B sens.py
python3 -B trace.py
python3 -B pool.py
```
