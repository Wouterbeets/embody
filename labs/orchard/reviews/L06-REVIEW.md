# L06 review: changed body

**Verdict: valid but a negative result. Do not freeze.** I agree with the lab. G failed two checks set in advance, and a very simple rival gets most of its gain. F's gain is real but probably too small to pass.

## G: separate slow and fast drift
Fresh scratch blocks, 60 per regime:

| | Mean gain over baseline |
|---|---|
| G | +0.061 [+0.052, +0.069] |
| Baseline ignoring its first 3 observations | +0.051 [+0.044, +0.058] |
| Baseline ignoring its first 6 (lab's rival) | +0.037 [+0.028, +0.046] |

- **The mechanism check fails against a better rival.** The lab required G to beat "drop the first 6" by +0.02. On my blocks it just does (+0.023), but dropping 3 is the better rival, and G beats that by only **+0.010**. I picked 3 on separate blocks. The supported claim is still "old observations mislead a pooled fit".
- **The recognition failure was partly bad luck.** Under noise, G lost 0.92 correct calls of 12 in discovery (limit 0.5). On my blocks the change was -0.13 [-0.53, +0.25]. This does not rescue G: the mark was missed on the one official run, and the mechanism check stands separately.

## F: does ignoring old observations explain its gain too?
**No.** F chooses where to look and keeps the baseline's solver. I crossed probe choice with solver on 24 fresh blocks per regime:

| F's probes minus random probes | Mean |
|---|---|
| Both use all observations | +0.024 [+0.013, +0.035] |
| Both drop the first 3 | +0.028 [+0.016, +0.040] |
| Both drop the first 6 | +0.021 [+0.011, +0.032] |

- F's advantage stays the same when old observations are dropped, so the two effects are separate and add up. F's probes with the first 3 dropped gained **+0.101**, more than G.
- The choosing matters: a random pick from F's own candidates gains nothing (0.000).
- **But a fixed rule does as well.** Holding still at random corners of the workspace matches F (F ahead by +0.003 [-0.012, +0.018]). F moves at about half the baseline's speed. Its gain looks like "wide, slow poses", which needs no active selection.
- F's gain on my blocks (+0.024) is below the +0.03 mark and below its discovery value (+0.042). It would meet the numeric marks in about 23% of redrawn 12-block confirmations.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Full discovery rerun, byte-identical (`a8e553b4...`). 13 of 13 lab tests pass. Report effects match the JSON. |
| Preregistration | Hashes match, including the first design. The lab logs its hash at 10:40:51 and the run start at 10:41:13. Folder file times are from delivery, so they add no proof of order. |
| Method names | Select a policy only. World and scoring never see them. |
| Leaks | None found. Reaches are revealed only after the last observation. |
| Baseline | Its assumed noise was tuned in its favour, but it was given no way to forget. That is its weak point. |
| Effort | Same 12 observations. F and G use 8 to 10 times the computing time. Disclosed. |
| Unidentifiable case | Present and genuine: twin worlds give identical observations for any motion. |

## Why not freeze F, or repair
The runner freezes only the top score, which is G. Choosing F now would be a second look at the same data. A repair is for a broken design, and this one is not broken. The lead worth a new preregistered study is **wide, slow poses plus dropping old observations**, against a baseline that is allowed to forget.

All changes in this world start within the first 6 observations, so dropping early ones is safe by design. A new study should vary that.

## Pass mark that confirmation would have used
All required: mean gain at least +0.03; gain at least 0 in every regime, with more wins than losses in at least two; mean error at most 0.5 mm worse and correct calls at most 0.5 of 12 worse in every regime; at least 70% of reaches attempted. G must also beat the drop-first-6 rival by at least +0.02. In discovery G failed on correct calls under noise and on the rival (+0.006).

Scripts: `scripts/adv_L06.py`, `scripts/rival_L06.py`. Output: `logs/adv_L06_factorial.txt`, `logs/rival_L06.txt`.
