# L09: can we tell a failed catch from an interrupted reach?

**Yes in this synthetic world, but the lab's nomination is negative.** The top-scoring rule, F (weigh competing causes), wins 36 of 36 pairs
but breaks the false-blame limit set beforehand: it blames the skill for more unrelated pushes. Only two smaller changes stay inside
every limit: **A (check for a visible failure before voiding)** and C (let the attempt survive the handoff). The runner can only freeze the
top score, F, so L09 should not be frozen as it stands.

These are synthetic results about bookkeeping. They say nothing about the physical G1.

## Discovery: 288 pairs, 36 environments, none excluded
Score is balanced ledger accuracy: how often a catch, failure or non-event gets the right credit, each class weighted equally.
Differences are from the baseline, with 12 seed blocks of 160 attempts per regime.

| Arm | Unrelated preemption | Physical defeat | Late or missing receipt | Mean | W/L/T | Pass mark |
|---|---|---|---|---|---|---|
| *Baseline score* | *.825* | *.553* | *.606* | *.661* | | |
| F competing causes | +.093 | +.397 | +.244 | +.245 | 36/0/0 | **Fails**: false blame |
| H hierarchical settlement | +.078 | +.359 | +.147 | +.195 | 34/2/0 | **Fails**: false blame |
| B explicit physical outcome | +.054 | +.321 | +.187 | +.187 | 35/1/0 | **Fails**: utility |
| E applied-only credit | +.035 | +.146 | +.044 | +.075 | 32/4/0 | **Fails**: utility |
| A fail-before-void | +.029 | +.131 | +.054 | +.071 | 34/1/1 | Meets all limits |
| C parent survives handoff | +.029 | +.115 | +.057 | +.067 | 34/1/1 | Meets all limits |
| D postcondition dwell | -.012 | -.003 | -.077 | -.031 | 9/27/0 | **Fails**: score, utility |
| G conservative unknown | -.208 | +.041 | -.174 | -.113 | 9/27/0 | **Fails**: score, utility |

The arms share the same 36 environments and baseline, so these are not independent findings.

## Guards
Difference from baseline, in regime order unrelated / physical defeat / late receipt. Limits: utility no lower than -.03 in any regime and
-.01 on average; false blame no more than +.03 in any regime.

| Arm | Follow-up utility | False blame | Settles later by (ticks) |
|---|---|---|---|
| *Baseline level* | *.661 / .549 / .576* | *.119 / .484 / .670* | *8.7 / 8.8 / 11.4 (absolute)* |
| A | -.011 / +.092 / +.024 | -.004 / -.006 / -.015 | 0.5 / 0.2 / 1.2 |
| B | **-.050** / +.094 / **-.048** | -.098 / -.472 / -.640 | 4.3 / 4.4 / 4.2 |
| C | -.016 / +.070 / +.031 | -.004 / -.006 / -.015 | 2.0 / 2.1 / 2.2 |
| D | **-.033** / -.014 / **-.073** | -.004 / -.006 / -.015 | 2.1 / 2.3 / 2.1 |
| E | -.030 / -.018 / **-.146** | -.119 / -.484 / -.670 | 0.2 / 0.4 / 2.9 |
| F | +.004 / +.132 / +.010 | **+.070** / -.378 / -.603 | 5.2 / 5.3 / 4.7 |
| G | **-.146** / -.018 / **-.153** | -.119 / -.484 / -.670 | -1.2 / -1.0 / -2.5 |
| H | +.016 / +.151 / +.001 | **+.122** / -.271 / -.375 | 4.7 / 5.0 / 3.4 |

## What explains it
- **Voiding hides failures that cause their own interruption.** In physical defeat the baseline excused 85% of real failures. A excused 46%, F 4%.
  When failures never trigger a reflex, A's advantage nearly vanishes (.815 against .810 on scratch seeds).
- **A works by order alone.** With the baseline's own settings it scores .853/.723/.652 against .816/.602/.596 on scratch seeds.
  It cannot see a strike in which the hand never closed.
- **F and H cannot tell a push from a strike when the push touches the hand.** Removing touch from the wire slightly improves both in unrelated preemption
  (F .903 to .922, H .906 to .962), but hurts F with late receipts (.864 to .805).
- **B is only as good as the camera.** Its lead over the baseline in physical defeat disappears at about 50% wrong reports.
- **Accuracy and usefulness differ.** B and E credit more accurately, but waiting or resuming blindly costs more than it saves in some regimes.

## Baseline ceiling
| | Unrelated | Physical defeat | Late receipt |
|---|---|---|---|
| Best possible if every attempt preempted by the resolution tick must be voided, all else perfect | .987 | .905 | .963 |
| Best baseline setting chosen in hindsight on these seeds | .858 | .592 | .607 |
| Baseline as run | .825 | .553 | .606 |

No arm or regime sits at 0 or 1. **A's +.029 in unrelated preemption disappears against the hindsight baseline (.854 against .858).**

## Controls and sensitivity (separate scratch seeds, 8 blocks per regime)
- **No-signal control** (touch, camera and receipt from an unrelated slot, owner label scrambled): F falls from .903/.933/.864 to .701/.672/.611;
  the baseline stays at .821/.608/.599. F keeps +.064 in physical defeat, which must come from closure, load, timing and watching past the interruption.
  The placebo removes most of F's gain, not all, so the preregistered disproof is not fully excluded.
- Doubling sensor error leaves F, H, A and E ahead of the baseline in every regime; B falls level in unrelated preemption (.798 against .801).
- The more often unrelated pushes are labelled "reflex", the worse F and H get: at 100%, false blame is .381 for F and .547 for H, against .135.

## Counterexample
Scratch seed 4418465824781159, slot 14, unrelated preemption. The arm is travelling and its receipt has arrived. At tick 6 an unrelated push takes
control and brushes the hand (`owner=reflex, touch=true, closed=false`). No physical catch took place.
- Baseline voids at tick 6 and resumes: utility 1.0 before the time charge.
- F waits until tick 12 and records a **miss**: utility .75, and the skill is wrongly marked down.

The wire here is identical to a real strike, so no rule using these fields can get both right.
A also has a blind spot: when load arrives more than 5 ticks after closure it records a real catch as missed (3.9% of catches with late receipts,
against 2.0% for the baseline).

## What a reviewer should attack
1. **The same author wrote the world and rules F and H.** Their evidence model resembles the generator. Trust the size of their lead least.
2. **Balanced accuracy magnifies rare non-events.** They are 10% of attempts in physical defeat. In plain accuracy, E's +.146 there is only +.024; A's gain is +.164.
3. **The utility payoffs are assumptions**, and they decide whether B and E pass.
4. **F and H were tuned to the edge of the grid** (g=6), so they may not be at their best. The baseline was not at an edge.
5. **Baseline choice**: one setting is used across all regimes; per-regime tuning would help it in unrelated preemption.
6. Selecting A or C now would be a second look at discovery. It needs a new preregistration, not this lab's confirmation draw.

I would change my mind about A if real failures rarely trigger a reflex, or if void and closed-without-load rarely appear in the same observation.

## Deviations and implementation notes
- `Loop.observe` always tests void before a miss, and the kernel is unmodified. Arm A is a wrapper outside Loop that withholds the void flag.
- The tuning grid was widened equally for every policy before discovery, because the baseline sat at its edge. See section 9 of the notes.
- Scratch results had already shown the likely guard failures of F and H; the limits were left as set.
- Scratch tuning used three processes. The official runner was always run one at a time.
- No repair was used. Nothing was frozen or confirmed.

## Reproduce (Python 3.13.18, Linux, from the kit root)
```sh
python3 -I -B tests/test_L09.py            # 17 passed
python3 -I -B test_runner.py               # 7 passed
python3 -I -B campaign.py run L09 out/L09/discovery.json      # 288/288, 5.4 s wall, 5.1 s CPU
python3 -I -B campaign.py score L09 out/L09/discovery.json
for i in 0 1 2 3; do python3 -I -B campaign.py run L09 parts/p$i.json --shard $i 4; done
python3 -I -B campaign.py merge L09 parts/combined.json parts/p{0,1,2,3}.json
cmp parts/combined.json out/L09/discovery.json                # byte-identical
```
Discovery sha256: `f80d012690f6264c32c8bcf8feb7c79d0d7d351ad63dcc3fabbc81b1d68b60df`. Kit files match the calibration checksums.
The scripts and logs behind the ceiling, controls and tuning are in `analysis/` beside this report.
