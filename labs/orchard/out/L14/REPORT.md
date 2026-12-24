# L14 report: does birth order change the architecture a learner discovers?

**No, not beyond luck, by the mark set in advance.** The largest order effect on the final architecture was 0.028 on
a 0 to 1 distance scale, against a preregistered threshold of 0.05. Rerunning the baseline with different
exploration luck moved it twice as far (0.060). Order did change **performance**: backward chaining and task-first
practice were worse than interleaving. No order beat interleaving by the pass mark, so there is nothing to freeze.

Synthetic learner and synthetic skills. This says nothing directly about a physical robot.

## Score by regime
Change in the fraction of transfer cases completed, against interleaved practice. 12 blocks of 8 lives per regime.
Intervals are 95% bootstraps over blocks, not corrected for looking at eight arms.

| Arm | Stable | Late sensor | New goal | Mean [95%] | Win / loss / tie |
|---|---|---|---|---|---|
| *Baseline score* | *0.363* | *0.290* | *0.570* | | |
| A sight first | +0.008 | +0.032 | +0.026 | +0.022 [-0.010, +0.055] | 22 / 14 / 0 |
| D balance first | +0.026 | -0.003 | +0.039 | +0.021 [-0.010, +0.051] | 24 / 12 / 0 |
| C touch first | +0.016 | +0.015 | +0.010 | +0.013 [-0.014, +0.041] | 23 / 13 / 0 |
| E recovery first | -0.038 | -0.014 | +0.025 | -0.009 [-0.035, +0.016] | 13 / 23 / 0 |
| F random blocks (control) | -0.062 | -0.044 | +0.025 | -0.027 [-0.054, +0.000] | 12 / 22 / 2 |
| B task first | -0.032 | -0.073 | +0.015 | -0.030 [-0.056, -0.005] | 15 / 21 / 0 |
| G self-selected | -0.039 | -0.066 | +0.001 | -0.035 [-0.061, -0.008] | 14 / 21 / 1 |
| H backward chaining | -0.044 | -0.097 | -0.015 | -0.052 [-0.076, -0.028] | 10 / 25 / 1 |

All arms share the same 36 environments and baseline runs, so these are not eight independent findings. Two baseline
reruns (other lesson shuffle, other exploration) scored +0.001 and -0.001 against base, SD 0.08 per block.

**Room to improve:** an oracle given the true units scored 0.997, 0.917 and 1.000 on scratch worlds.

## Guards (mean change; limits were retention -0.03, worst skill -0.05)

| Arm | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|
| Retention | +0.002 | -0.004 | -0.004 | +0.003 | -0.013 | -0.025 | **-0.030** | **-0.035** |
| Worst skill | +0.007 | -0.050 | -0.002 | +0.002 | -0.042 | **-0.065** | -0.046 | **-0.083** |

Bold is past a limit before rounding (G's retention is -0.0303; B's worst skill, -0.0499, is just inside).

## Architecture
Distance = 1 minus the overlap of unit names between two final libraries from the same world. "Excess" subtracts the
distance between two interleaved lives that differ only in shuffle (0.867 by name, 0.482 by function).

| Excess distance | A | B | C | D | E | F | G | H | Exploration luck |
|---|---|---|---|---|---|---|---|---|---|
| By name (decides) | +0.012 | +0.020 | +0.007 | +0.015 | +0.014 | +0.008 | -0.021 | +0.028 | +0.060 |
| By function | +0.004 | +0.017 | +0.005 | +0.010 | +0.012 | +0.004 | -0.020 | +0.028 | +0.058 |

H's excess is above zero ([+0.018, +0.039] by name), so order leaves a real but small trace. Coarser properties moved
too: blocked and task-first lives (B, F, H) share fewer units between skills (-0.04 to -0.05 from about 0.52), and H
ends with fewer of the true sensory parts (-0.066 from 0.54). Unit count and depth barely changed.

## Predictions, checked
1. *B and H lose:* yes. **My reason was wrong.** I expected task lessons to be wasted before their parts existed. A
   check added afterwards (`forgetting.txt`) shows stages learned early in the stable world were at least as good just
   after their last lesson (B 0.720, H 0.725, base 0.685), then lost 0.04 to 0.06 by the exam while base lost 0.002.
   Later skills overwrote them. With the late sensor, B and H also learned the stages less well in the first place.
2. *A, C, D within 0.03 of base:* yes. *E and G near zero:* E yes. G no, it was worse.
3. *F and H lowest on late sensor:* half right. H was lowest, but B and G were below F.
4. *Excess distance positive for F and H only:* wrong for F. A, B, D and E were slightly above zero.

## Sensitivity (separate seeds, only 6 blocks per regime, so noisy)
| Mean change | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|
| No skill uses a sensory part | +0.038 | +0.032 | +0.014 | +0.018 | +0.013 | -0.022 | +0.028 | +0.020 |
| Every operand is a sensory part | -0.002 | -0.059 | +0.009 | -0.006 | +0.002 | -0.070 | -0.019 | -0.068 |
| Three rehearsal passes at the end | +0.014 | -0.023 | +0.045 | +0.031 | +0.003 | +0.008 | -0.016 | +0.011 |

- The penalty for B and H appears only when skills are built from shared parts.
- After brief rehearsal H's loss is gone and B's is not distinguishable from zero. This fits overwriting.
- C's +0.045 with rehearsal, interval [+0.017, +0.076], is one of 24 cells here. It is a lead, not a result.
- **No-signal ablation:** with a private library per skill, order had exactly zero effect in the arms tested
  (A, B, F, G, H; stable and new goal; one block each).

## Counterexample (`trace.txt`)
- **Order as disaster.** Seed 1347829221792548, life 1, stable. Reach = min(balance part, channel 9). In H, reach was
  practised at steps 24 to 35 and its error fell from 0.441 to 0.015 by its ninth lesson. At the exam it succeeded in
  5% of cases, against 100% for base, and the full chain went from 1.000 to 0.000.
- **Order as rescue.** Same seed, life 3. H completed 1.000 and base 0.117. Base did not end with channel 11 x channel 8,
  which balance, reach and lift all need. H found it.
- Over 96 stable lives H was worse in 55, better in 37 and equal in 4. Single lives prove nothing about order.

## What a reviewer should attack
1. **The distance is nearly saturated.** Two interleaved lives already differ by 0.867, which leaves little room for an order
   effect. The functional version (0.482) has room and agrees, but both measure this one learner.
2. **The learner is unstable.** It fills all 12 slots and overwrites about 12 units per life. A larger library or
   protected units could remove the performance effect. Capacity was not varied across arms.
3. **Overwriting is my explanation after the fact.** The test that would settle it is a fresh run with protected units.
   Base also practises every skill near the end, so it has less time to forget.
4. **Late sensor mixes two things:** blocked orders finish some skills before the sensor exists.
5. "Sight", "touch" and "balance" are interchangeable channel groups. A, C and D differ only by luck.

**I would change my mind** if a stable learner (library distance between interleaved lives below about 0.5 by name)
showed an excess of 0.05 or more, or if protecting old units left B and H still losing.

## Recommendation
Do not freeze. `board.py freeze` would nominate A, whose +0.022 misses the +0.03 mark and whose interval includes zero.

## Record
- Python 3.13.18, Linux, 4 cores. 288 of 288 pairs, 36 distinct worlds, 4,608 lives scored for pairs. No exclusions.
- Discovery was run once, in three resumed calls: 6 min 25 s wall and CPU.. The four-shard repeat
  (72 pairs each, 6 min 19 s) merged to a byte-identical file, sha256 `db090c67754f93a9...`.
- One `campaign.py` runner at a time. My own analysis scripts used up to 3 more processes beside it. Development used
  up to 4 processes on scratch seeds.
- No repair was used. Preregistration sha256 `de249ac9...`, saved before the first official run. The final difficulty was
  set on baseline and oracle scores only.
- Unit tests: 11 passed. One test had failed on a fault in the test itself and was fixed before preregistration.
- Receipts may not match byte for byte on Python older than 3.12, where `sum` rounds floats differently.

```sh
python3 -I -B tests/test_L14.py
python3 -I -B campaign.py run L14 out/L14/discovery.json --limit 145   # repeat until 288/288
python3 -I -B campaign.py score L14 out/L14/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L14 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L14 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L14/discovery.json
python3 -I -B out/L14/analyse_L14.py architecture out/L14/architecture.json 3
python3 -I -B out/L14/analyse_L14.py sensitivity out/L14/sensitivity.json 3
python3 -I -B out/L14/analyse_L14.py summary out/L14/discovery.json out/L14/architecture.json out/L14/sensitivity.json
python3 -I -B out/L14/trace_L14.py
python3 -I -B out/L14/forgetting_L14.py
```
