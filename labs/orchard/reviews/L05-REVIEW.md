# L05 review: touch and depth

**Verdict: valid but a negative result. Do not freeze.** I agree with the lab. G breaks a guard set in advance, and its lead comes mostly from how far the baseline was allowed to push.

## Is the lab right about G?
Yes, on both counts.

- **The guard failure is real.** The limit was a fall in clean-session success of at most 0.02 in any regime. On 120 fresh scratch blocks per regime, G's fall on the compliant target was **-0.041 [-0.045, -0.037]** (discovery: -0.036). Redrawing 12-block confirmations from these blocks, G met every guard in 0 of 4,000.
- **The gain is mostly a reach limit.** Pushes stop 3 cm past the estimate, while biases reach 4.5 cm. Letting only the baseline push further removes G's lead (30 scratch blocks per regime):

| G at 3 cm, minus | Rigid | Compliant | Wrong link | Mean |
|---|---|---|---|---|
| Baseline at 3 cm (as run) | +0.101 | +0.097 | +0.041 | +0.080 |
| Baseline at 5 cm | +0.017 | +0.044 | +0.006 | +0.022 |
| Baseline at 7 cm | 0.000 | +0.010 | +0.001 | **+0.004** |

The baseline with 7 cm breaks the same clean guard (-0.035). On soft targets, the harm comes from learning faster, whichever way the hand learns. G is not uniquely dangerous there, unless touch goes dead, as the lab reports.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`7206f750...`). 12 of 12 lab tests pass. Report effects match the JSON. |
| Preregistration | Hashes match. Saved 10:36:16, results 10:38:38, which fits the stated 133 s run. File times alone cannot prove order. |
| Method names | Only select learner settings. World, push and scoring never see them. |
| Leaks | None found. The gap look is truth plus declared noise, and only E uses it. |
| Baseline | Tuned on scratch seeds. Fair at 3 cm, but weak because of the reach limit. |
| Mechanism ran | Yes. Without contact signals G walks steadily deeper (lab control). |
| Packet | The zip leaves out the `analysis/` scripts its report cites. They are in the lab folder. |

## Leads, not results
These variants were tried after seeing the data, on 30 scratch blocks. They cannot be nominated here.

| Variant, minus the 3 cm baseline | Mean | Guards |
|---|---|---|
| F's re-read of the push, 7 cm reach | +0.115 | all met |
| G plus F's re-read, 3 cm | +0.108 | all met |
| G counting only a second miss in a row | +0.054 | all met |

F's re-read with 7 cm reach still beats the 7 cm baseline by +0.039, nearly all on the compliant target (+0.092). **Re-reading the whole push is the more promising mechanism.** Counting a miss only once touch has been felt does not fix the clean guard (-0.036).

## Why not repair
A repair is for a broken design. This one ran as designed and answered its question. Testing F with a longer reach is a new study and needs its own preregistration.

## Pass mark that confirmation would have used
All required: mean gain at least +0.03 with a 95% interval above 0; gain positive in at least two regimes and none below -0.02; and in every regime clean success down by at most 0.02, wrong-label share up by at most 0.05, too-deep share up by at most 0.01. G fails the clean-success limit.

Script: `scripts/adv_L05.py`. Output: `logs/adv_L05_variants.txt`, `logs/adv_L05_power.txt`.
