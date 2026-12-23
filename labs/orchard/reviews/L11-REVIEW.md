# L11 review: when to wake

**Verdict: valid but a negative result, no freeze.** I agree with the outcome, but the narrow guard failure is the weaker reason for it. That failure was bad luck. The stronger reason is that H meets the lab's own disproof condition: its gain becomes a loss when its assumed fault rate is 4x too high.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`a7fbf7ee...`). 11 of 11 lab tests pass. |
| Preregistration | Hashes match and frozen settings match the code. Saved within seconds of the run starting, so timestamps can't prove which came first. |
| Method names | Read only in `evaluate()` to pick the policy class and settings. |
| Leaks | None found. Policies get receipts, pooled progress, their own mail, the healthy record and constants. |
| Luck | Drawn before the first call, indexed by tick or by station and visit number. |
| Effort | Base 564 settings, arms 128. H is also handed exact repair and diagnosis accuracies and near-true fault rates. |
| Mechanism ran | Yes. H cuts false wakes by 0.22 to 0.70 per episode. |

## The failed guard on fresh seeds (100 blocks per regime)

| | Rare | Unfixable | Two faults | Mean |
|---|---|---|---|---|
| H's gain | +0.0010 | +0.0066 | +0.0021 | +0.0032 (se 0.0001) |
| Jobs lost to fixable faults, ratio to base (limit 1.10) | 1.055 | 1.036 | 1.011 | |

H's true ratio is inside the limit. The 1.109 in discovery was chance, and H would meet every mark in about 84% of confirmations.

## Adversarial tests

**Wrong assumptions.** Mean gain over base, 14 to 16 blocks per regime:

| H assumes | Mean gain | Highest missed-jobs ratio |
|---|---|---|
| As frozen | +0.0033 | 1.07 |
| Faults 2x as common | +0.0024 | 0.94 |
| Faults half as common | +0.0026 | 1.18 |
| 60% fixable instead of 80% | +0.0017 | 1.32 |
| Faults 4x as common | **-0.0020** | 0.83 |
| 40% fixable | **-0.0025** | 1.65 |

The gain survives 2x errors in the fault rate, although assuming faults are rarer than they are breaks the missed-jobs limit. It does not survive 4x, which I reproduced independently.

**An honest visitor.** The lab feared that a truthful report ("fixed", "can't be fixed", "tried and failed") would erase H's lead. It does not:

| | Mean gain over base |
|---|---|
| H | +0.0032 |
| Base with honest reports | +0.0020 |
| H with honest reports | +0.0053 |

Honest reports give the plain alarm about 60% of H's gain with no assumptions about fault rates, and without leaving more faults unrepaired. This is the cheapest practical lead from this lab.

**Episode length.** The change from 240 to 600 ticks matters, but not only in H's favour. H gains +0.0001 (se 0.0002) at 240, +0.0025 at 400, +0.0030 at 600 and +0.0024 at 900. Base was tuned at 600 and not retuned. At 240 visits are barely worth buying, so there is little to improve.

## Why not freeze anyway
The preregistration says discovery "only nominates", so freezing H could be defended, and it would probably pass. I advise against it:
1. H missed a preregistered mark. Waiving that because my extra blocks look better would be choosing the evidence after the fact.
2. Confirmation uses the same generator. It cannot test the real doubt, which is whether H works without being given the fault rates.
3. The effect is about 2 jobs in 600.

The useful next study is a new lab with its own preregistration: H learning its rates from experience, against a base that hears honest reports.

## Pass mark (from the preregistration, unchanged, for the record)
1. Mean paired difference at least +0.0015.
2. No regime mean below -0.0010.
3. At least 24 wins in 36.
4. False wakes at most base + 0.05 in every regime.
5. Missed jobs at most 1.10 x base in every regime. H: 1.109 in rare, **not met**.

Scripts: `scripts/adv_L11.py`, `scripts/rates4_L11.py`. Output: `logs/l11_*`.
