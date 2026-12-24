# Q01: lying sensors and new telemetry

**The target is met on practice trials.** With both repairs the champion's walker scores 0.495 instead of 0.416 (48 trials, 8 per
family, p < 0.001) and falls 0.19 times per trial instead of 3.5. `new_firmware` and `imu_bias` both reach 0.500, the
same as `payload`, and no family got worse. Nothing was frozen or examined.

**That score has a hole**: standing still earns 0.50. So everything is also given as uptime x progress / 80 m, where
standing earns 0. The champion's walker can't steer and stays at 0 there, with or without repairs. On the steering body
of exam 001 the repairs help the two target families a lot, but the mean gain is not yet beyond luck.

## Scores (48 standard practice trials each)

| Body | weak_knee | shove | payload | ice | imu_bias | new_firmware | mean | falls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Champion, current score | 0.442 | 0.444 | 0.500 | 0.497 | 0.370 | 0.245 | 0.416 | 3.48 |
| **`candidate/`**, current score | 0.494 | 0.478 | 0.500 | 0.500 | 0.500 | 0.500 | **0.495** | 0.19 |
| Steering body, current score | 0.641 | 0.652 | 0.693 | 0.658 | 0.497 | 0.302 | 0.574 | 3.10 |
| **`candidate-steer/`**, current score | 0.652 | 0.537 | 0.687 | 0.645 | 0.672 | 0.663 | **0.643** | 0.63 |
| Steering body, uptime x progress | 0.293 | 0.333 | 0.439 | 0.322 | 0.197 | 0.058 | 0.274 | |
| **`candidate-steer/`**, uptime x progress | 0.314 | 0.155 | 0.425 | 0.289 | 0.343 | 0.332 | **0.310** | |

- `candidate-steer/` against the steering body: +0.069 (p 0.004) on the current score, +0.036 (p 0.12) on uptime x progress.
- Its `shove` family looks 0.115 worse here. On fresh shove trials it isn't: +0.012 (se 0.026) on 20 trials with a slightly earlier
  version, and -0.002 (se 0.018) on 20 others with the final one. Eight trials per family are too few when falls come in bunches.

**One idea at a time** (48 trials each, measured before the last fixes):

| Arm | new_firmware | imu_bias | mean |
|---|---:|---:|---:|
| Hard-coded readers for formats 2 and 3 (the simple rival) | 0.484 | 0.370 | 0.456 |
| Reading by meaning | 0.465 | 0.370 | 0.453 |
| Tilt repair | 0.249 | 0.500 | 0.453 |

## What works

1. **Tilt (`tilt.py`, 60 lines).** The gyro is integrated into a second opinion about roll and pitch. If the reported tilt leaves it by
   more than 0.03 rad within 24 ms, that is bias, and it is subtracted from then on, also after a fall. In recorded walks the
   repaired tilt was within 0.001 rad rms of the truth. It also cut falls in `weak_knee` and `shove`; the smoother tilt is the
   likely reason, but that was not tested apart.
2. **Meaning (`meaning.py`).** No name is read. Each number is paired with the quantity it continues, whose speed it integrates and
   whose noise it shares. The cheapest one-to-one assignment wins and is redone as evidence grows. Units come from a short list
   (m, cm, mm, ft; rad, deg, mrad, turns). A new format is read from its first tick.

**Formats nobody has seen.** A separate generator renames and nests (level 1), then changes units and order (level 2), then flips signs
and adds eight decoy fields (level 3).

| Level | Fields wrong after 1 / 25 / 250 ticks, of 36 (8 formats each) | Falls within 5 s of the switch |
|---|---|---|
| 0, no change | | 0 of 24 |
| 1 | 3.4 / 0.6 / 0 | 1 of 24 |
| 2 | 5.5 / 0 / 0 | 1 of 24 |
| 3 | 8.0 / 1.1 / 0 | 5 of 24 on fresh formats |

So the reading always ends up right. The falls come from the first hundredths of a second, when some fields still look alike.

## Does the body need a mind for renamed fields?

**No, not for new names, nesting, order, units or signs.** A rule is enough, and it is faster than any mind: the body falls in about half a
second. **Yes, when the meaning changes and not just the label.** Tried:

- *A field disappears* (no tilt, or no pitch rate and no left knee angle): 12 of 12 fell. The rule gives the missing quantity some
  other number. Making "missing" cheaper to choose raised level 3 falls from 4 to 15 of 47, so it was undone.
- *Angles sent as a quaternion*: 6 of 12 fell. No single number is roll any more.
- *Units change under the same names*: unnoticed, 9 falls in the one trial tried, like the champion.
- *A new format in the very first message*: there is nothing to compare with, so the body stays limp and says `unreadable`.

A good split: the rule keeps the body walking and reports its cost and unread fields, and a mind writes a proper reader later.

## What failed

- **Tilt from a flat stance foot and leg angles.** Roll is usable (sd 0.01 rad), but pitch is off by 0.16 rad on average with sd 0.13, larger
  than the bias itself, because the foot rolls from heel to toe. It would only be needed if the bias began while the gyro was not watched.
- **Steering blind until the reading is sure.** 16 ticks of dead reckoning gave 38 to 42 falls in 8 trials, 4 ticks gave 0.
- **Refusing readings that jump.** At a heel strike every joint speed jumps by several rad/s, so correct readings were refused. Only
  a number that has just been newly paired is doubted now.
- **A tilt threshold of 0.012 rad.** It also fired on the gyro's own error after hard steps, inventing biases of 0.02.

## Limits

- Making an assignment takes 60 to 150 ms. The kit's world waits; a real 500 Hz loop doesn't, so it must run beside the loop.
- The decoys and nesting are my own invention, and the level 3 formats used for tuning are not the 24 reported.
- A bias that creeps in slowly is followed, not removed.

## Next

1. Judge `candidate-steer/` on the new score with more trials per family: 8 can't settle a family with falls.
2. After a fall the plain walker often falls again and again. It restarts in a turned pose while it only knows how to walk along x. The
   steering body starts along its own heading, and it is the likely cure. Not tested apart here.
3. Let the rule say "missing" when a quantity's evidence stays bad for 100 ticks, and carry on from its partner (gyro for tilt).

Run the checks: `python tests/test_senses.py`, `python tests/switch.py candidate 3 310000 310023`, `python tests/play_invented.py candidate 200000 3`.
Raw logs are in the shared folder.
