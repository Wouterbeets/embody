# L06 design v0, written before any code or score exists

Question: how do we recognise a changed body rather than a changed world?

## World (one right arm, public 7-joint chain, wrist camera)
- Servo closes on the encoder: e = u + a - ka*v, true angle q = e - s + ks*v. A sensor offset s is therefore INVISIBLE in e-u; an actuator error a is visible there.
- The wrist camera returns two table marks as points in the hand frame. The table may have been translated by w. Marks' old places are known.
- Body faults: offsets on 2 of 7 joints plus sometimes lag; part jumps at an unknown early time, part ramps. Table: one jump at its own time.
- Vision noise grows with speed, with occasional gross outliers. Regime "both with noise" doubles noise.
- Episode kinds per block: nothing changed, body, world, both, and unidentifiable twins.
- Twins: only one mark visible. An offset at the first shoulder joint and the matching table shift give IDENTICAL observations for every arm motion (first-joint rotation about a fixed axis moves one point to another fixed point). No probe can resolve this.

## Downstream test (primary score)
After exactly 12 observations: 6 reaches per episode at new poses and speeds, half at places fixed to the pelvis, half at places fixed to the table. Hit = within a fixed tolerance. Score per reach: hit 1, abstain 0.25, miss 0. Blaming the wrong thing works near the probe pose and fails elsewhere.
Targets are revealed only after probing. Truth is held by the simulator; policies get probe(u, v) only.

## Baseline (serious)
12 random diverse poses at nominal speed; one robust (redescending) joint MAP fit of sensor offsets, actuator offsets, lags and table shift, assumed constant over the session.

## Arms (same 12 observations, same solver, except where named)
A one pose, still (no-signal control, not nominable). B two still poses alternated. C pairs mirrored about a centre, velocity reversed. D wrist joints only. E 4 poses at 3 speeds. F 3 random starts, then greedy expected reduction of reach variance over 16 candidates. G baseline probes, solver with jump time + ramp. H baseline probes and solver, abstains per reach when predicted hit chance is below the abstention credit.

## Predictions
A worst. D below baseline. B, C, E below or near baseline (random poses are already a good design). F small gain, largest in sensor drift. G gain where drift moves during the session. H gain only on pelvis-fixed reaches in twins, plus noise regime.
Actuator drift should be easiest because the encoder shows it.

## Disproof
If random diverse poses with a pooled robust fit do as well as F, G and H, special probing adds nothing. If H abstains as often on identifiable cases as on twins, it does not recognise ambiguity.

## How a neutral learner could win
Random poses are near-optimal for a 10-parameter fit; a mixture prior ("body OR table, not half of each") could guess twins right half the time and beat abstention.

## Guards
Mean reach error (capped), verdict accuracy on identifiable episodes, attempts, joint travel. Scores excluding twins will be derivable.
